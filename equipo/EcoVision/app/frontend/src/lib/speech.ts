import type {
  BatchConfirmedMessage,
  WasteCategoryId,
  WasteCategoryRule,
} from "@/types/ecovision";

const STORAGE_MUTED_KEY = "ecovision_voice_muted";
const MIN_CHIME_COOLDOWN_MS = 1800;
const LOW_CONFIDENCE_COOLDOWN_MS = 8000;
const SPEECH_WATCHDOG_MS = 9500;

/**
 * Offline Spanish Web Speech API controller (v2 — Calm Single-Phrase Engine).
 * Never calls speechSynthesis.cancel() mid-sentence during normal operation:
 * each confirmed item plays 1 soft chime + 1 complete calm sentence ending
 * with "Objeto guardado.", backed by a bounded queue of size 1 (Rule 11).
 */
export function readStoredVoiceMuted(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return window.localStorage.getItem(STORAGE_MUTED_KEY) === "true";
  } catch {
    return false;
  }
}

export class EcoSpeechController {
  private muted = false;
  private speaking = false;
  private pendingSpeech: string | null = null;
  private speakingWatchdog: ReturnType<typeof setTimeout> | null = null;
  private lastChimeAt = 0;
  private lastLowConfAt = 0;
  private audioBlocked = false;
  private selectedVoice: SpeechSynthesisVoice | null = null;
  private audioCtx: AudioContext | null = null;

  constructor() {
    if (typeof window !== "undefined") {
      try {
        this.muted = window.localStorage.getItem(STORAGE_MUTED_KEY) === "true";
      } catch {
        this.muted = false;
      }
      this.refreshVoice();
      if ("speechSynthesis" in window) {
        window.speechSynthesis.addEventListener?.(
          "voiceschanged",
          this.handleVoicesChanged
        );
      }
    }
  }

  public isSupported(): boolean {
    return typeof window !== "undefined" && "speechSynthesis" in window;
  }

  public isMuted(): boolean {
    return this.muted;
  }

  public isAudioBlocked(): boolean {
    return this.audioBlocked;
  }

  public setMuted(nextMuted: boolean): void {
    this.muted = nextMuted;
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(
          STORAGE_MUTED_KEY,
          nextMuted ? "true" : "false"
        );
      } catch {
        // Ignore storage restrictions
      }
      if (nextMuted) {
        this.pendingSpeech = null;
        this.speaking = false;
        this.clearWatchdog();
        if ("speechSynthesis" in window) {
          try {
            window.speechSynthesis.cancel();
          } catch {
            // Ignore cancel errors
          }
        }
      }
    }
  }

  public unlockFromGesture(): void {
    this.audioBlocked = false;
    this.refreshVoice();
    this.resumeAudioContext();
    if (!this.isSupported() || this.muted) return;
    try {
      window.speechSynthesis.resume();
    } catch {
      // Ignore
    }
  }

  public playConfirmationChime(): void {
    if (this.muted || typeof window === "undefined") return;
    const nowMs = Date.now();
    if (nowMs - this.lastChimeAt < MIN_CHIME_COOLDOWN_MS) return;
    this.lastChimeAt = nowMs;

    const ctx = this.getAudioContext();
    if (!ctx) return;
    try {
      if (ctx.state === "suspended") {
        void ctx.resume();
      }
      const now = ctx.currentTime;
      const notes = [
        { freq: 523.25, start: 0, dur: 0.14 }, // C5
        { freq: 783.99, start: 0.11, dur: 0.24 }, // G5
      ];
      for (const note of notes) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(note.freq, now + note.start);
        gain.gain.setValueAtTime(0.0001, now + note.start);
        gain.gain.exponentialRampToValueAtTime(0.09, now + note.start + 0.02);
        gain.gain.exponentialRampToValueAtTime(
          0.0001,
          now + note.start + note.dur
        );
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + note.start);
        osc.stop(now + note.start + note.dur + 0.02);
      }
    } catch {
      // Non-blocking: ignore autoplay/audio restrictions
    }
  }

  public playUncertaintyTone(): void {
    if (this.muted || typeof window === "undefined") return;
    const ctx = this.getAudioContext();
    if (!ctx) return;
    try {
      if (ctx.state === "suspended") {
        void ctx.resume();
      }
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(329.63, now); // E4 soft cue
      gain.gain.setValueAtTime(0.0001, now);
      gain.gain.exponentialRampToValueAtTime(0.06, now + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 0.2);
    } catch {
      // Non-blocking
    }
  }

  /**
   * Announce a confirmed/saved batch with 1 soft chime + 1 complete calm phrase
   * finishing clearly with "Objeto guardado." (never cuts mid-sentence).
   */
  public announceSavedBatch(
    batch: BatchConfirmedMessage,
    categoryMap: Partial<Record<WasteCategoryId, WasteCategoryRule>>
  ): void {
    if (this.muted || batch.items.length === 0) return;
    this.playConfirmationChime();
    if (!this.isSupported()) return;

    if (batch.items.length === 1) {
      const item = batch.items[0];
      const rule = categoryMap[item.category_id];
      const itemLabel =
        item.detected_item_es?.trim() || rule?.display_name || item.category_id;
      const phrase = rule
        ? `${itemLabel}. ${rule.bin_name}, símbolo ${rule.accessibility.shape_label_es}. Más ${batch.total_points_awarded} eco puntos. Objeto guardado.`
        : `${itemLabel}. Más ${batch.total_points_awarded} eco puntos. Objeto guardado.`;
      this.enqueueCalmSpeech(phrase);
      return;
    }

    const parts = batch.items
      .slice(0, 4)
      .map((item) => {
        const rule = categoryMap[item.category_id];
        const label =
          item.detected_item_es?.trim() ||
          rule?.display_name ||
          item.category_id;
        return rule ? `${label} al ${rule.bin_name}` : label;
      })
      .filter(Boolean);

    const combined = `Detectados ${batch.items.length} residuos: ${parts.join(", ")}. Total ${batch.total_points_awarded} eco puntos. Objetos guardados.`;
    this.enqueueCalmSpeech(combined);
  }

  /**
   * Gentle guidance spoken only after sustained low confidence (>= 1.4s) and
   * never while a saved-object phrase is playing.
   */
  public announceLowConfidenceSustained(): void {
    if (this.muted || this.speaking) return;
    const nowMs = Date.now();
    if (nowMs - this.lastLowConfAt < LOW_CONFIDENCE_COOLDOWN_MS) return;
    this.lastLowConfAt = nowMs;

    this.playUncertaintyTone();
    if (!this.isSupported()) return;
    this.enqueueCalmSpeech(
      "Objeto dudoso. Gíralo despacio frente a la cámara o elige una opción en pantalla."
    );
  }

  public dispose(): void {
    this.pendingSpeech = null;
    this.speaking = false;
    this.clearWatchdog();
    if (this.audioCtx) {
      try {
        void this.audioCtx.close();
      } catch {
        // Ignore close errors
      }
      this.audioCtx = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
        window.speechSynthesis.removeEventListener?.(
          "voiceschanged",
          this.handleVoicesChanged
        );
      } catch {
        // Ignore cleanup errors
      }
    }
  }

  private enqueueCalmSpeech(text: string): void {
    if (!this.isSupported() || this.muted || !text.trim()) return;
    if (this.speaking) {
      // Bounded queue of size 1: finish current phrase cleanly, then speak latest
      this.pendingSpeech = text;
      return;
    }
    this.speakNow(text);
  }

  private speakNow(text: string): void {
    if (!this.isSupported() || this.muted) {
      this.speaking = false;
      this.clearWatchdog();
      return;
    }
    this.speaking = true;
    this.armWatchdog();

    const finishAndDrain = () => {
      this.clearWatchdog();
      this.speaking = false;
      const next = this.pendingSpeech;
      this.pendingSpeech = null;
      if (next && !this.muted) {
        this.speakNow(next);
      }
    };

    try {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = this.selectedVoice?.lang ?? "es-MX";
      if (this.selectedVoice) {
        utterance.voice = this.selectedVoice;
      }
      utterance.rate = 0.98;
      utterance.pitch = 1.0;
      utterance.onstart = () => {
        this.audioBlocked = false;
      };
      utterance.onend = () => {
        finishAndDrain();
      };
      utterance.onerror = (ev) => {
        if (ev.error === "not-allowed") {
          this.audioBlocked = true;
        }
        finishAndDrain();
      };
      window.speechSynthesis.speak(utterance);
    } catch {
      this.audioBlocked = true;
      this.clearWatchdog();
      this.speaking = false;
      this.pendingSpeech = null;
    }
  }

  private armWatchdog(): void {
    this.clearWatchdog();
    this.speakingWatchdog = setTimeout(() => {
      this.speakingWatchdog = null;
      this.speaking = false;
      const next = this.pendingSpeech;
      this.pendingSpeech = null;
      if (next && !this.muted) {
        this.speakNow(next);
      }
    }, SPEECH_WATCHDOG_MS);
  }

  private clearWatchdog(): void {
    if (this.speakingWatchdog !== null) {
      clearTimeout(this.speakingWatchdog);
      this.speakingWatchdog = null;
    }
  }

  private getAudioContext(): AudioContext | null {
    if (typeof window === "undefined") return null;
    if (this.audioCtx) return this.audioCtx;
    const AudioCtxCtor =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext })
        .webkitAudioContext;
    if (!AudioCtxCtor) return null;
    try {
      this.audioCtx = new AudioCtxCtor();
      return this.audioCtx;
    } catch {
      return null;
    }
  }

  private resumeAudioContext(): void {
    const ctx = this.getAudioContext();
    if (ctx && ctx.state === "suspended") {
      try {
        void ctx.resume();
      } catch {
        // Ignore
      }
    }
  }

  private readonly handleVoicesChanged = (): void => {
    this.refreshVoice();
  };

  private refreshVoice(): void {
    if (!this.isSupported()) return;
    const voices = window.speechSynthesis.getVoices();
    if (!voices || voices.length === 0) return;

    const preferredLocales = ["es-mx", "es-es", "es-419", "es-us", "es"];
    for (const prefix of preferredLocales) {
      const localMatch = voices.find(
        (v) => v.localService && v.lang.toLowerCase().startsWith(prefix)
      );
      if (localMatch) {
        this.selectedVoice = localMatch;
        return;
      }
      const anyMatch = voices.find((v) =>
        v.lang.toLowerCase().startsWith(prefix)
      );
      if (anyMatch) {
        this.selectedVoice = anyMatch;
        return;
      }
    }
  }
}

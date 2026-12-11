export type SocketConnectionStatus =
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected";

export interface ReconnectingWebSocketOptions<TMessage> {
  url: string;
  onMessage: (data: TMessage) => void;
  onStatusChange?: (status: SocketConnectionStatus) => void;
  heartbeatIntervalMs?: number;
  initialBackoffMs?: number;
  maxBackoffMs?: number;
}

/**
 * Lightweight resilient WebSocket wrapper with exponential backoff reconnection
 * (1s -> 2s -> 4s -> max 8s) and periodic ping heartbeats (QA-12).
 */
export class ReconnectingWebSocket<TMessage> {
  private readonly url: string;
  private readonly onMessage: (data: TMessage) => void;
  private readonly onStatusChange?: (status: SocketConnectionStatus) => void;
  private readonly heartbeatIntervalMs: number;
  private readonly initialBackoffMs: number;
  private readonly maxBackoffMs: number;

  private socket: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private currentBackoffMs: number;
  private intentionallyClosed = false;
  private hasConnectedOnce = false;

  constructor(options: ReconnectingWebSocketOptions<TMessage>) {
    this.url = options.url;
    this.onMessage = options.onMessage;
    this.onStatusChange = options.onStatusChange;
    this.heartbeatIntervalMs = options.heartbeatIntervalMs ?? 15000;
    this.initialBackoffMs = options.initialBackoffMs ?? 1000;
    this.maxBackoffMs = options.maxBackoffMs ?? 8000;
    this.currentBackoffMs = this.initialBackoffMs;
  }

  public connect(): void {
    if (typeof window === "undefined") return;
    this.intentionallyClosed = false;
    this.openSocket();
  }

  public sendJson(payload: Record<string, unknown>): boolean {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      return false;
    }
    try {
      this.socket.send(JSON.stringify(payload));
      return true;
    } catch {
      return false;
    }
  }

  public close(): void {
    this.intentionallyClosed = true;
    this.clearTimers();
    if (this.socket) {
      try {
        this.socket.close();
      } catch {
        // Ignore close race conditions
      }
      this.socket = null;
    }
    this.onStatusChange?.("disconnected");
  }

  private openSocket(): void {
    this.clearTimers();
    this.onStatusChange?.(
      this.hasConnectedOnce ? "reconnecting" : "connecting"
    );

    let ws: WebSocket;
    try {
      ws = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket = ws;

    ws.onopen = () => {
      this.hasConnectedOnce = true;
      this.currentBackoffMs = this.initialBackoffMs;
      this.onStatusChange?.("connected");
      this.startHeartbeat();
    };

    ws.onmessage = (event: MessageEvent<unknown>) => {
      if (typeof event.data !== "string") return;
      try {
        const parsed = JSON.parse(event.data) as TMessage;
        this.onMessage(parsed);
      } catch {
        // Ignore malformed non-JSON messages
      }
    };

    ws.onerror = () => {
      // onclose handles scheduling reconnection cleanly
    };

    ws.onclose = () => {
      this.stopHeartbeat();
      if (this.intentionallyClosed) {
        this.onStatusChange?.("disconnected");
        return;
      }
      this.scheduleReconnect();
    };
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.heartbeatTimer = setInterval(() => {
      this.sendJson({ type: "ping" });
    }, this.heartbeatIntervalMs);
  }

  private stopHeartbeat(): void {
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.intentionallyClosed) return;
    this.onStatusChange?.("reconnecting");
    const delay = this.currentBackoffMs;
    this.currentBackoffMs = Math.min(
      this.maxBackoffMs,
      this.currentBackoffMs * 2
    );
    this.reconnectTimer = setTimeout(() => {
      this.openSocket();
    }, delay);
  }

  private clearTimers(): void {
    this.stopHeartbeat();
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}

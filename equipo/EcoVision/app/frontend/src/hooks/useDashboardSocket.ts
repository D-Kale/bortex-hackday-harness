"use client";

import { useEffect, useRef, useState } from "react";

import { getWsBaseUrl } from "@/lib/api";
import {
  ReconnectingWebSocket,
  type SocketConnectionStatus,
} from "@/lib/ws";
import type { DashboardWsMessage } from "@/types/ecovision";

interface UseDashboardSocketOptions {
  onLiveUpdate: (event: DashboardWsMessage) => void;
  debounceMs?: number;
}

interface UseDashboardSocketResult {
  connectionStatus: SocketConnectionStatus;
  lastEventLabel: string | null;
}

function formatEventLabel(event: DashboardWsMessage): string {
  switch (event.type) {
    case "event_recorded":
      return `Nuevo evento (${event.categories.length} ${
        event.categories.length === 1 ? "residuo" : "residuos"
      })`;
    case "bin_alert":
      return `Alerta contenedor >=80% (${event.fill_percentage.toFixed(0)}%)`;
    case "bin_emptied":
      return "Contenedor vaciado";
    case "active_learning_added":
      return "Nueva muestra en Active Learning";
    case "active_learning_updated":
      return "Calibración Active Learning actualizada";
    case "demo_state_changed":
      return `Modo Demo actualizado (${event.action})`;
    case "team_updated":
      return `Puntos actualizados: equipo ${event.team_code}`;
  }
}

export function useDashboardSocket({
  onLiveUpdate,
  debounceMs = 300,
}: UseDashboardSocketOptions): UseDashboardSocketResult {
  const [connectionStatus, setConnectionStatus] =
    useState<SocketConnectionStatus>("connecting");
  const [lastEventLabel, setLastEventLabel] = useState<string | null>(null);

  const callbackRef = useRef(onLiveUpdate);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    callbackRef.current = onLiveUpdate;
  }, [onLiveUpdate]);

  useEffect(() => {
    const wsUrl = `${getWsBaseUrl()}/ws/dashboard`;
    const client = new ReconnectingWebSocket<DashboardWsMessage>({
      url: wsUrl,
      onStatusChange: (status) => {
        setConnectionStatus(status);
      },
      onMessage: (message) => {
        if (!message || typeof message !== "object" || !("type" in message)) {
          return;
        }
        // Ignore heartbeat pong messages
        if ((message as { type: string }).type === "pong") {
          return;
        }
        setLastEventLabel(formatEventLabel(message));

        if (timerRef.current !== null) {
          clearTimeout(timerRef.current);
        }
        timerRef.current = setTimeout(() => {
          callbackRef.current(message);
          timerRef.current = null;
        }, debounceMs);
      },
    });

    client.connect();

    return () => {
      if (timerRef.current !== null) {
        clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      client.close();
    };
  }, [debounceMs]);

  return { connectionStatus, lastEventLabel };
}

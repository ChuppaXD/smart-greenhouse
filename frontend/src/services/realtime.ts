
export type RealtimeEvent = {
  type: string;
  payload: unknown;
};

export type RealtimeStatus =
  | "connected"
  | "connecting"
  | "down";

type EventHandler = (event: RealtimeEvent) => void;
type StatusHandler = (status: RealtimeStatus) => void;

const eventHandlers = new Set<EventHandler>();
const statusHandlers = new Set<StatusHandler>();

let socket: WebSocket | null = null;
let reconnectTimer: ReturnType<typeof setTimeout> | null =
  null;

let currentStatus: RealtimeStatus = "down";

function setStatus(status: RealtimeStatus) {
  currentStatus = status;

  for (const handler of statusHandlers) {
    handler(status);
  }
}

function websocketUrl(): string {
  const base =
    import.meta.env.VITE_API_BASE_URL ||
    window.location.origin;

  const url = new URL(base);

  url.protocol =
    url.protocol === "https:"
      ? "wss:"
      : "ws:";

  url.pathname = "/api/ws";
  url.search = "";
  url.hash = "";

  return url.toString();
}

function hasListeners(): boolean {
  return (
    eventHandlers.size > 0 ||
    statusHandlers.size > 0
  );
}

function scheduleReconnect() {
  if (reconnectTimer !== null || !hasListeners()) {
    return;
  }

  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connect();
  }, 2000);
}

function connect() {
  if (!hasListeners()) {
    return;
  }

  if (
    socket &&
    (socket.readyState === WebSocket.OPEN ||
      socket.readyState === WebSocket.CONNECTING)
  ) {
    return;
  }

  setStatus("connecting");

  try {
    const connection = new WebSocket(websocketUrl());
    socket = connection;

    connection.onopen = () => {
      if (socket === connection) {
        setStatus("connected");
      }
    };

    connection.onmessage = (message) => {
      try {
        const event = JSON.parse(
          message.data
        ) as RealtimeEvent;

        if (
          !event ||
          typeof event.type !== "string"
        ) {
          return;
        }

        for (const handler of eventHandlers) {
          handler(event);
        }
      } catch (error) {
        console.error(
          "Invalid WebSocket event",
          error
        );
      }
    };

    connection.onerror = () => {
      // onclose handles the connection state.
    };

    connection.onclose = () => {
      if (socket !== connection) {
        return;
      }

      socket = null;
      setStatus("down");
      scheduleReconnect();
    };
  } catch {
    socket = null;
    setStatus("down");
    scheduleReconnect();
  }
}

function disconnectIfUnused() {
  if (hasListeners()) {
    return;
  }

  if (reconnectTimer !== null) {
    clearTimeout(reconnectTimer);
    reconnectTimer = null;
  }

  const oldSocket = socket;
  socket = null;

  if (oldSocket) {
    oldSocket.close();
  }

  setStatus("down");
}

// Subscribe to events from the shared dashboard socket.
export function subscribeRealtime(
  onEvent: EventHandler,
): () => void {
  eventHandlers.add(onEvent);
  connect();

  return () => {
    eventHandlers.delete(onEvent);
    disconnectIfUnused();
  };
}

// Subscribe to the connection status.
// The same socket is reused by all components.
export function subscribeRealtimeStatus(
  onStatus: StatusHandler,
): () => void {
  statusHandlers.add(onStatus);

  onStatus(currentStatus);
  connect();

  return () => {
    statusHandlers.delete(onStatus);
    disconnectIfUnused();
  };
}

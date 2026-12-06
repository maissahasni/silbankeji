export type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

let personaId: string | null = localStorage.getItem("sb.persona");
let onUnauthorized: () => void = () => undefined;

export function setPersona(id: string | null) {
  personaId = id;
  if (id) localStorage.setItem("sb.persona", id);
  else localStorage.removeItem("sb.persona");
}
export function getPersona() {
  return personaId;
}
export function onAuthLost(handler: () => void) {
  onUnauthorized = handler;
}

export class ApiError extends Error {
  constructor(public status: number, message: string, public body?: Json) {
    super(message);
  }
}

function headers(extra?: Record<string, string>) {
  const h: Record<string, string> = { "Content-Type": "application/json", ...extra };
  if (personaId) h["X-Persona-Id"] = personaId;
  return h;
}

export async function api<T = Json>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    method: init.method ?? (init.body !== undefined ? "POST" : "GET"),
    headers: headers(),
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });
  if (response.status === 401) {
    onUnauthorized();
    throw new ApiError(401, "unauthorized");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, data.message ?? data.detail ?? "error", data);
  return data as T;
}

export type StreamHandlers = {
  onText?: (chunk: string) => void;
  onCard?: (card: Json) => void;
  onProposal?: (proposal: Json) => void;
  onReaction?: (reaction: Json) => void;
  onAvatar?: (state: string) => void;
  onDone?: (info: Json) => void;
  /** Progress while a slow local model works: {state: "thinking" | "tool", tool?, engine?}. */
  onStatus?: (status: Json) => void;
  /** The server could not answer. The text is already in Darija. */
  onError?: (error: Json) => void;
};

/** Reads the server-sent events of POST /chat/stream. */
export async function chatStream(text: string, handlers: StreamHandlers): Promise<void> {
  const response = await fetch("/api/v1/chat/stream", {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ text }),
  });
  if (response.status === 401) {
    onUnauthorized();
    throw new ApiError(401, "unauthorized");
  }
  if (!response.ok || !response.body) throw new ApiError(response.status, "stream failed");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let split = buffer.indexOf("\n\n");
    while (split !== -1) {
      const block = buffer.slice(0, split);
      buffer = buffer.slice(split + 2);
      const event = /^event: (.+)$/m.exec(block)?.[1];
      const data = /^data: (.+)$/m.exec(block)?.[1];
      if (event && data) dispatch(event, JSON.parse(data), handlers);
      split = buffer.indexOf("\n\n");
    }
  }
}

function dispatch(event: string, data: Json, h: StreamHandlers) {
  if (event === "text") h.onText?.(data.chunk);
  else if (event === "card") h.onCard?.(data);
  else if (event === "proposal") h.onProposal?.(data);
  else if (event === "reaction") h.onReaction?.(data);
  else if (event === "avatar") h.onAvatar?.(data.state);
  else if (event === "status") h.onStatus?.(data);
  else if (event === "error") h.onError?.(data);
  else if (event === "done") h.onDone?.(data);
}

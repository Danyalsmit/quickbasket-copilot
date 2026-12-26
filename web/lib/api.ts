/**
 * Thin client for the QuickBasket customer backend.
 *
 * Calls only the five existing endpoints on http://localhost:8000
 * (base URL from NEXT_PUBLIC_API_URL). No API keys or secrets are read or
 * sent. The bearer token is read from sessionStorage and attached to
 * chat, logout and tickets requests.
 */
const API_URL = (() => {
  // NEXT_PUBLIC_API_URL is inlined into the client bundle at build time.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const env = (globalThis as { process?: { env?: Record<string, string> } })
    .process?.env?.NEXT_PUBLIC_API_URL;
  if (typeof env === "string" && env.length > 0) {
    return env;
  }
  return "http://localhost:8000";
})();

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

export class AuthError extends Error {
  constructor() {
    super("unauthorized");
    this.name = "AuthError";
  }
}

export interface LoginResponse {
  token: string;
  customer_id: string;
  name: string;
}

export interface ChatRequest {
  chat_id: string;
  message: string;
}

export interface Ticket {
  ticket_id: string;
  status: string;
}

export interface ChatResponse {
  chat_id: string;
  reply: string;
  sources: string[];
  ticket: Ticket | null;
}

export interface TicketsResponse {
  tickets: Array<{
    ticket_id: string;
    status: string;
    summary: string;
    order_id: string | null;
    staff_reply: string | null;
  }>;
}

export interface LogoutResponse {
  ok: boolean;
}

export interface HealthResponse {
  status: string;
}

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem("qb_token");
}

function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    sessionStorage.setItem("qb_token", token);
  } else {
    sessionStorage.removeItem("qb_token");
  }
}

async function request<T>(
  path: string,
  opts: { method: string; body?: unknown; needsToken?: boolean }
): Promise<T> {
  const url = `${API_URL}${path}`;
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (opts.needsToken) {
    const token = getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }
  }
  let res: Response;
  try {
    res = await fetch(url, {
      method: opts.method,
      headers,
      body: opts.body ? JSON.stringify(opts.body) : undefined,
    });
  } catch {
    throw new Error("Could not reach the backend. Please try again later.");
  }

  if (!res.ok) {
    if (res.status === 401) {
      if (path === "/api/login") {
        let message = "Wrong customer ID or digits.";
        try {
          const payload = await res.json();
          if (
            payload &&
            typeof payload === "object" &&
            "detail" in payload &&
            typeof (payload as { detail: unknown }).detail === "string"
          ) {
            message = (payload as { detail: string }).detail;
          }
        } catch {
          // use default message
        }
        throw new ApiError(401, message);
      }
      setToken(null);
      throw new AuthError();
    }
    throw new Error("The backend returned an error. Please try again later.");
  }

  try {
    return (await res.json()) as T;
  } catch {
    throw new Error("The backend returned an invalid response. Please try again later.");
  }
}

export class ApiClient {
  private readonly onUnauthorized: () => void;

  constructor({ onUnauthorized }: { onUnauthorized: () => void }) {
    this.onUnauthorized = onUnauthorized;
  }

  async login(customerId: string, last4: string): Promise<LoginResponse> {
    try {
      return await request<LoginResponse>("/api/login", {
        method: "POST",
        body: { customer_id: customerId, last4 },
        needsToken: false,
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        throw err;
      }
      if (err instanceof Error) {
        throw new Error("Could not reach the backend. Please try again later.");
      }
      throw err;
    }
  }

  async chat(chatId: string, message: string): Promise<ChatResponse> {
    try {
      return await request<ChatResponse>("/api/chat", {
        method: "POST",
        body: { chat_id: chatId, message },
        needsToken: true,
      });
    } catch (err) {
      if (err instanceof AuthError) {
        setToken(null);
        this.onUnauthorized();
        throw err;
      }
      throw err;
    }
  }

  async logout(): Promise<LogoutResponse> {
    try {
      return await request<LogoutResponse>("/api/logout", {
        method: "POST",
        needsToken: true,
      });
    } catch (err) {
      if (err instanceof AuthError) {
        setToken(null);
        this.onUnauthorized();
        throw err;
      }
      throw err;
    }
  }

  async tickets(): Promise<TicketsResponse> {
    try {
      return await request<TicketsResponse>("/api/tickets", {
        method: "GET",
        needsToken: true,
      });
    } catch (err) {
      if (err instanceof AuthError) {
        setToken(null);
        this.onUnauthorized();
        throw err;
      }
      throw err;
    }
  }

  async health(): Promise<HealthResponse> {
    return await request<HealthResponse>("/api/health", {
      method: "GET",
      needsToken: false,
    });
  }

  clearToken(): void {
    setToken(null);
  }

  getToken(): string | null {
    return getToken();
  }
}

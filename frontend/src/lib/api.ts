"use client";

/* Typed API client — all backend traffic goes through Next.js rewrites
 * (/api/* → FastAPI). No AI calls ever originate from the browser. */

export class ApiError extends Error {
  code: string;
  status: number;
  details: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

const TOKEN_KEY = "amai_access";
const REFRESH_KEY = "amai_refresh";

export const tokens = {
  get access() {
    if (typeof window === "undefined") return null;
    return localStorage.getItem(TOKEN_KEY);
  },
  get refresh() {
    if (typeof window === "undefined") return null;
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh: string) {
    localStorage.setItem(TOKEN_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

async function tryRefresh(): Promise<boolean> {
  const refresh = tokens.refresh;
  if (!refresh) return false;
  try {
    const res = await fetch("/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    tokens.set(data.access_token, data.refresh_token);
    return true;
  } catch {
    return false;
  }
}

export async function api<T = unknown>(
  path: string,
  options: RequestInit & { json?: unknown } = {}
): Promise<T> {
  const doFetch = () => {
    const headers: Record<string, string> = {
      ...(options.headers as Record<string, string>),
    };
    if (options.json !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    const access = tokens.access;
    if (access) headers["Authorization"] = `Bearer ${access}`;
    return fetch(path, {
      ...options,
      headers,
      body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
    });
  };

  let res = await doFetch();
  // A cold server answers 503 while it loads the demo campus. Stay with it.
  for (let attempt = 0; res.status === 503 && attempt < 15; attempt++) {
    await new Promise((resolve) => setTimeout(resolve, 1200));
    res = await doFetch();
  }
  if (res.status === 401 && tokens.refresh) {
    if (await tryRefresh()) res = await doFetch();
  }

  if (!res.ok) {
    let code = "error";
    let message = `Request failed (${res.status})`;
    let details: unknown;
    try {
      const body = await res.json();
      if (body?.error) {
        code = body.error.code;
        message = body.error.message;
        details = body.error.details;
      } else if (body?.detail) {
        message =
          typeof body.detail === "string"
            ? body.detail
            : JSON.stringify(body.detail).slice(0, 300);
      }
    } catch {
      /* non-JSON error */
    }
    if (res.status === 401) tokens.clear();
    throw new ApiError(res.status, code, message, details);
  }
  return res.json() as Promise<T>;
}

export const get = <T>(path: string) => api<T>(path);
export const post = <T>(path: string, json?: unknown) =>
  api<T>(path, { method: "POST", json });
export const put = <T>(path: string, json?: unknown) =>
  api<T>(path, { method: "PUT", json });
export const patch = <T>(path: string, json?: unknown) =>
  api<T>(path, { method: "PATCH", json });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });

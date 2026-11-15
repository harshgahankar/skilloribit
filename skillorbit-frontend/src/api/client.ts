const rawBaseUrl = (
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "/api" : "http://localhost:3001/api")
).trim();

const BASE_URL = (
  rawBaseUrl.startsWith("/") || /^https?:\/\//i.test(rawBaseUrl)
    ? rawBaseUrl
    : `https://${rawBaseUrl}`
).replace(/\/+$/, "");

export const SESSION_KEY = "skillorbit-session";
export const SESSION_EXPIRED_EVENT = "skillorbit-session-expired";

export class ApiError extends Error {
  status: number;
  constructor(
    status: number,
    message: string
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export async function request<T>(
  endpoint: string,
  options?: RequestInit
): Promise<T> {
  const url = `${BASE_URL}${endpoint}`;
  const headers = new Headers(options?.headers ?? { "Content-Type": "application/json" });
  const token = sessionStorage.getItem(SESSION_KEY);
  const authenticating = endpoint === "/account/login" || endpoint === "/account/register";
  if (token && !authenticating && !headers.has("Authorization")) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(url, {
    ...options,
    headers,
  });

  if (!response.ok) {
    if (response.status === 401 && token && headers.get("Authorization") === `Bearer ${token}`
      && sessionStorage.getItem(SESSION_KEY) === token && endpoint !== "/account/logout") {
      sessionStorage.removeItem(SESSION_KEY);
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
    const payload = await response.json().catch(() => null);
    throw new ApiError(
      response.status,
      typeof payload?.detail === "string" ? payload.detail : `Request failed (${response.status}).`
    );
  }

  return response.json();
}

export const api = {
  get: <T>(endpoint: string) => request<T>(endpoint),
  post: <T>(endpoint: string, body: unknown) =>
    request<T>(endpoint, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  patch: <T>(endpoint: string, body: unknown) =>
    request<T>(endpoint, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
};

import { ElMessage } from "element-plus";
import type { Profile } from "./types";

let accessToken = "";
let refreshPromise: Promise<boolean> | null = null;
let onProfile: (p: Profile | null) => void = () => {};
let expiryNotified = false;
export const bindProfile = (callback: typeof onProfile) => {
  onProfile = callback;
};
export const setToken = (token: string) => {
  accessToken = token;
  if (token) expiryNotified = false;
};

async function fetchWithDeadline(
  url: string,
  options: RequestInit,
  milliseconds = import.meta.env.VITE_PUBLIC_DEMO === "true" ? 30000 : 15000,
) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), milliseconds);
  const abort = () => controller.abort();
  if (options.signal?.aborted) controller.abort();
  options.signal?.addEventListener("abort", abort, { once: true });
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", abort);
  }
}

function expireSession() {
  setToken("");
  onProfile(null);
  if (!expiryNotified) {
    expiryNotified = true;
    ElMessage.warning("登录已失效，请重新登录");
    window.dispatchEvent(new Event("session-expired"));
  }
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public requestId = "",
  ) {
    super(message);
  }
}

export async function refreshSession(): Promise<boolean> {
  if (!refreshPromise)
    refreshPromise = (async () => {
      try {
        const perform = () =>
          fetchWithDeadline("/api/auth/refresh", {
            method: "POST",
            credentials: "include",
          });
        // Serialize rotating-cookie requests across tabs, as well as this tab's single flight.
        const response = navigator.locks
          ? await navigator.locks.request("sentinel-refresh", perform)
          : await perform();
        if (!response.ok) {
          accessToken = "";
          onProfile(null);
          return false;
        }
        const data = await response.json();
        setToken(data.access_token);
        onProfile(data.user);
        return true;
      } catch {
        accessToken = "";
        onProfile(null);
        return false;
      } finally {
        refreshPromise = null;
      }
    })();
  return refreshPromise;
}

export async function api<T>(
  path: string,
  options: RequestInit = {},
  retry = true,
): Promise<T> {
  let response: Response;
  try {
    response = await fetchWithDeadline(
      "/api" + path,
      {
        ...options,
        credentials: "include",
        headers: {
          ...(options.body ? { "Content-Type": "application/json" } : {}),
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
          ...options.headers,
        },
      },
      path.startsWith("/customers/export") ||
        import.meta.env.VITE_PUBLIC_DEMO === "true"
        ? 30000
        : 15000,
    );
  } catch (cause) {
    if (options.signal?.aborted)
      throw new ApiError(0, "REQUEST_CANCELLED", "请求已取消");
    const error = new ApiError(
      0,
      cause instanceof DOMException && cause.name === "AbortError"
        ? "REQUEST_TIMEOUT"
        : "NETWORK_ERROR",
      cause instanceof DOMException && cause.name === "AbortError"
        ? "服务响应超时，请稍后重试"
        : "无法连接服务，请检查后端是否运行",
    );
    ElMessage.error(error.message);
    throw error;
  }
  const authenticationEntry = [
    "/auth/login",
    "/auth/refresh",
    "/auth/logout",
  ].some((entry) => path.split("?")[0] === entry);
  if (response.status === 401 && !authenticationEntry) {
    if (retry && (await refreshSession())) return api<T>(path, options, false);
    expireSession();
    throw new ApiError(401, "SESSION_EXPIRED", "登录已失效，请重新登录");
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.error || {};
    const field = detail.fields?.[0];
    const message = detail.message || "请求未完成，请稍后重试";
    const error = new ApiError(
      response.status,
      detail.code || "HTTP_ERROR",
      field ? `${message}：${field.field}` : message,
      detail.request_id,
    );
    ElMessage.error({
      message: `${error.message}${error.requestId ? `（请求 ${error.requestId.slice(0, 8)}）` : ""}`,
      duration: 4500,
    });
    throw error;
  }
  if (response.status === 204) return undefined as T;
  if (response.headers.get("content-type")?.includes("text/csv"))
    return (await response.blob()) as T;
  return response.json();
}

export const body = (method: string, data: unknown): RequestInit => ({
  method,
  body: JSON.stringify(data),
});
export const query = (values: Record<string, unknown>) => {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([k, v]) => {
    if (v !== "" && v != null) params.set(k, String(v));
  });
  return "?" + params.toString();
};

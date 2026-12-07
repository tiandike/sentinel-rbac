import { beforeEach, afterEach, describe, expect, it, vi } from "vitest";
vi.mock("element-plus", () => ({
  ElMessage: { error: vi.fn(), warning: vi.fn() },
}));
let client: typeof import("../api");
const response = (status: number, data: unknown = {}) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });

beforeEach(async () => {
  vi.resetModules();
  vi.stubGlobal("window", new EventTarget());
  vi.stubGlobal("navigator", {});
  vi.stubGlobal("fetch", vi.fn());
  client = await import("../api");
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
it("does not show an error toast when a superseded request is intentionally cancelled", async () => {
  const { ElMessage } = await import("element-plus");
  vi.mocked(ElMessage.error).mockClear();
  const controller = new AbortController();
  vi.mocked(fetch).mockImplementation(
    (_url, options) =>
      new Promise((_resolve, reject) =>
        options!.signal!.addEventListener("abort", () =>
          reject(new DOMException("cancelled", "AbortError")),
        ),
      ),
  );
  const pending = client.api("/authorization/check", {
    signal: controller.signal,
  });
  controller.abort();
  await expect(pending).rejects.toMatchObject({ code: "REQUEST_CANCELLED" });
  expect(ElMessage.error).not.toHaveBeenCalled();
});

describe("API session recovery", () => {
  it("renews an expired /auth/me request and retries with the new token", async () => {
    const profile = vi.fn();
    client.bindProfile(profile);
    client.setToken("old");
    vi.mocked(fetch)
      .mockResolvedValueOnce(response(401))
      .mockResolvedValueOnce(
        response(200, { access_token: "new", user: { id: 3 } }),
      )
      .mockResolvedValueOnce(response(200, { id: 3 }));
    await expect(client.api("/auth/me")).resolves.toEqual({ id: 3 });
    expect(vi.mocked(fetch).mock.calls[1]![0]).toBe("/api/auth/refresh");
    expect(vi.mocked(fetch).mock.calls[2]![1]!.headers).toMatchObject({
      Authorization: "Bearer new",
    });
    expect(profile).toHaveBeenCalledWith({ id: 3 });
  });
  it("shares a single in-flight refresh", async () => {
    let release!: (value: Response) => void;
    vi.mocked(fetch).mockImplementation(
      () =>
        new Promise((resolve) => {
          release = resolve;
        }),
    );
    const first = client.refreshSession(),
      second = client.refreshSession();
    expect(fetch).toHaveBeenCalledTimes(1);
    release(response(200, { access_token: "new", user: { id: 3 } }));
    expect(await Promise.all([first, second])).toEqual([true, true]);
  });
  it("clears a stale profile if the refresh network request fails", async () => {
    const profile = vi.fn();
    client.bindProfile(profile);
    client.setToken("expired");
    vi.mocked(fetch).mockRejectedValue(new TypeError("offline"));
    expect(await client.refreshSession()).toBe(false);
    expect(profile).toHaveBeenCalledWith(null);
  });
  it("ends the session once when the retried token is also rejected", async () => {
    const ended = vi.fn();
    window.addEventListener("session-expired", ended);
    vi.mocked(fetch)
      .mockResolvedValueOnce(response(401))
      .mockResolvedValueOnce(
        response(200, { access_token: "new", user: { id: 3 } }),
      )
      .mockResolvedValue(response(401));
    await expect(client.api("/users")).rejects.toMatchObject({
      code: "SESSION_EXPIRED",
    });
    await expect(client.api("/roles", {}, false)).rejects.toMatchObject({
      status: 401,
    });
    expect(ended).toHaveBeenCalledTimes(1);
  });
  it("does not refresh invalid login credentials", async () => {
    vi.mocked(fetch).mockResolvedValue(
      response(401, {
        error: { code: "BAD_CREDENTIALS", message: "账号或密码错误" },
      }),
    );
    await expect(
      client.api("/auth/login", { method: "POST" }),
    ).rejects.toMatchObject({ code: "BAD_CREDENTIALS" });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it("keeps 403 as an authorization error without refreshing", async () => {
    vi.mocked(fetch).mockResolvedValue(
      response(403, {
        error: {
          code: "PERMISSION_DENIED",
          message: "无操作权限",
          request_id: "abc",
        },
      }),
    );
    await expect(client.api("/roles")).rejects.toMatchObject({
      status: 403,
      requestId: "abc",
    });
    expect(fetch).toHaveBeenCalledTimes(1);
  });
  it("aborts a stalled request and reports a recoverable timeout", async () => {
    vi.useFakeTimers();
    vi.mocked(fetch).mockImplementation(
      (_url, options) =>
        new Promise((_resolve, reject) =>
          options!.signal!.addEventListener("abort", () =>
            reject(new DOMException("timeout", "AbortError")),
          ),
        ),
    );
    const assertion = expect(client.api("/users")).rejects.toMatchObject({
      code: "REQUEST_TIMEOUT",
    });
    await vi.advanceTimersByTimeAsync(15000);
    await assertion;
  });
  it("encodes search text and omits empty filters", () => {
    const params = new URLSearchParams(
      client.query({
        q: "云杉 & 合作",
        page: 2,
        status: "",
        department_id: undefined,
      }),
    );
    expect(params.get("q")).toBe("云杉 & 合作");
    expect(params.get("page")).toBe("2");
    expect(params.has("status")).toBe(false);
  });
});

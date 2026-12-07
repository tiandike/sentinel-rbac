import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { effectScope, reactive, ref, nextTick, type EffectScope } from "vue";
const state = vi.hoisted(() => ({
  route: { query: {} as Record<string, unknown> },
  replace: vi.fn(),
  api: vi.fn(),
}));
vi.mock("vue-router", () => ({
  useRoute: () => state.route,
  useRouter: () => ({ replace: state.replace }),
}));
vi.mock("../api", () => ({
  api: state.api,
  query: (values: Record<string, unknown>) =>
    "?" +
    new URLSearchParams(
      Object.entries(values).map(([k, v]) => [k, String(v)]),
    ).toString(),
}));
import { usePaged } from "../composables/usePaged";
let scope: EffectScope;
beforeEach(() => {
  state.route = reactive({ query: {} });
  state.api.mockReset();
  state.replace.mockReset();
  state.replace.mockImplementation(
    async (next: { query: Record<string, unknown> }) => {
      state.route.query = next.query;
      await nextTick();
    },
  );
  scope = effectScope();
});
afterEach(() => scope.stop());
const response = (items: string[], total = items.length) => ({
  items,
  total,
  page: 1,
  page_size: 10,
});
it("keeps the applied result separate from unsubmitted filter edits", async () => {
  const q = ref("");
  const list = scope.run(() =>
    usePaged<string>("/customers", () => ({ q: q.value })),
  )!;
  state.api.mockResolvedValueOnce(response(["all"]));
  await list.load();
  q.value = "云杉";
  expect(list.pendingFilters.value).toBe(true);
  expect(list.appliedFilters.value).toEqual({});
  state.api.mockResolvedValueOnce(response(["match"]));
  await list.load(true);
  expect(list.appliedFilters.value).toEqual({ q: "云杉" });
  expect(list.pendingFilters.value).toBe(false);
});
it("uses the same captured filters for URL and request while navigation is pending", async () => {
  const q = ref("first");
  let navigate!: () => void;
  state.replace.mockImplementation(
    () => new Promise<void>((resolve) => (navigate = resolve)),
  );
  state.api.mockResolvedValueOnce(response(["first"]));
  const list = scope.run(() =>
    usePaged<string>("/customers", () => ({ q: q.value })),
  )!;
  const pending = list.load(true);
  q.value = "second";
  navigate();
  await pending;
  expect(state.api.mock.calls[0][0]).toContain("q=first");
  expect(list.appliedFilters.value).toEqual({ q: "first" });
  expect(list.pendingFilters.value).toBe(true);
});
it("aborts the old list request and ignores its late response", async () => {
  let finish!: (value: unknown) => void;
  state.api.mockImplementationOnce(
    () => new Promise((resolve) => (finish = resolve)),
  );
  const list = scope.run(() => usePaged<string>("/customers", () => ({})))!;
  const old = list.load();
  const oldSignal = state.api.mock.calls[0][1].signal;
  state.api.mockResolvedValueOnce(response(["new"]));
  await list.load();
  expect(oldSignal.aborted).toBe(true);
  finish(response(["old"]));
  await old;
  expect(list.items.value).toEqual(["new"]);
});
it("retains the last successful count on failure and recovers on retry", async () => {
  const list = scope.run(() => usePaged<string>("/customers", () => ({})))!;
  state.api.mockResolvedValueOnce(response(["valid"], 25));
  await list.load();
  state.api.mockRejectedValueOnce(new Error("offline"));
  await list.load();
  expect(list.failed.value).toBe(true);
  expect(list.total.value).toBe(25);
  state.api.mockResolvedValueOnce(response(["recovered"], 24));
  await list.load();
  expect(list.failed.value).toBe(false);
  expect(list.total.value).toBe(24);
});
it("corrects a page emptied by deletion and reports the valid range", async () => {
  state.route.query = { page: "3" };
  const list = scope.run(() => usePaged<string>("/customers", () => ({})))!;
  state.api
    .mockResolvedValueOnce(response([], 20))
    .mockResolvedValueOnce(response(Array(10).fill("row"), 20));
  await list.load();
  expect(list.page.value).toBe(2);
  expect(list.range.value).toBe("第 11–20 条 · 共 20 条");
});
it("cancels an in-flight request when the page is disposed", async () => {
  let finish!: (value: unknown) => void;
  state.api.mockImplementationOnce(
    () => new Promise((resolve) => (finish = resolve)),
  );
  const list = scope.run(() => usePaged<string>("/customers", () => ({})))!;
  const pending = list.load();
  const signal = state.api.mock.calls[0][1].signal;
  scope.stop();
  finish(response(["late"]));
  await pending;
  expect(signal.aborted).toBe(true);
  expect(list.items.value).toEqual([]);
});

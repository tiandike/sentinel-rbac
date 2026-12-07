import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { effectScope, ref, type EffectScope } from "vue";
import { useReferenceOptions } from "../composables/useReferenceOptions";
let scope: EffectScope;
beforeEach(() => {
  scope = effectScope();
});
afterEach(() => scope.stop());
it("never requests a directory the current identity cannot read", async () => {
  const loader = vi.fn(async () => [{ id: 2, name: "unavailable" }]);
  const options = scope.run(() =>
    useReferenceOptions<{ id: number; name: string }>(
      () => false,
      "users.read",
      loader,
      () => [{ id: 1, name: "known owner" }],
    ),
  )!;
  await options.load();
  expect(loader).not.toHaveBeenCalled();
  expect(options.items.value).toEqual([{ id: 1, name: "known owner" }]);
  expect(options.ready.value).toBe(false);
  expect(options.failed.value).toBe(false);
});
it("retains the original selection and prefers fresh server values for duplicate ids", async () => {
  const options = scope.run(() =>
    useReferenceOptions(
      () => true,
      "users.read",
      async () => [{ id: 1, name: "fresh name" }],
      () => [
        { id: 1, name: "old name" },
        { id: 2, name: "known selected owner" },
      ],
    ),
  )!;
  await options.load();
  expect(options.items.value).toEqual([
    { id: 1, name: "fresh name" },
    { id: 2, name: "known selected owner" },
  ]);
  expect(options.ready.value).toBe(true);
});
it("keeps known labels on failure and permits a successful retry", async () => {
  const loader = vi
    .fn()
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce([{ id: 3, name: "recovered" }]);
  const options = scope.run(() =>
    useReferenceOptions(
      () => true,
      "departments.read",
      loader,
      () => [{ id: 2, name: "known department" }],
    ),
  )!;
  await options.load();
  expect(options.failed.value).toBe(true);
  expect(options.ready.value).toBe(false);
  expect(options.items.value[0].name).toBe("known department");
  await options.load();
  expect(options.failed.value).toBe(false);
  expect(options.ready.value).toBe(true);
});
it("cancels a pending directory read when the required permission disappears", async () => {
  const allowed = ref(true);
  let finish!: (value: { id: number; name: string }[]) => void;
  let signal!: AbortSignal;
  const options = scope.run(() =>
    useReferenceOptions<{ id: number; name: string }>(
      () => allowed.value,
      "roles.read",
      (next) => {
        signal = next;
        return new Promise((resolve) => (finish = resolve));
      },
      () => [],
    ),
  )!;
  const pending = options.load();
  allowed.value = false;
  await options.load();
  finish([{ id: 1, name: "stale role" }]);
  await pending;
  expect(signal.aborted).toBe(true);
  expect(options.items.value).toEqual([]);
  expect(options.ready.value).toBe(false);
});

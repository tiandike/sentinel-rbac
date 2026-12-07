import { afterEach, beforeEach, it, expect } from "vitest";
import { effectScope, type EffectScope } from "vue";
import { useLatestRequest } from "../composables/useLatestRequest";
let scope: EffectScope;
beforeEach(() => (scope = effectScope()));
afterEach(() => scope.stop());
it("ignores an older response even if its provider does not honor cancellation", async () => {
  const request = scope.run(() => useLatestRequest<string>())!;
  let finishOld!: (value: string) => void;
  let oldSignal!: AbortSignal;
  const old = request.execute((signal) => {
    oldSignal = signal;
    return new Promise((resolve) => (finishOld = resolve));
  });
  await request.execute(async () => "new decision");
  expect(oldSignal.aborted).toBe(true);
  expect(request.result.value).toBe("new decision");
  finishOld("old decision");
  await old;
  expect(request.result.value).toBe("new decision");
});
it("clears a result immediately when diagnostic conditions change", async () => {
  const request = scope.run(() => useLatestRequest<string>())!;
  await request.execute(async () => "previous decision");
  request.reset();
  expect(request.result.value).toBeNull();
  let finish!: (value: string) => void;
  const pending = request.execute(
    () => new Promise((resolve) => (finish = resolve)),
  );
  request.reset();
  finish("outdated");
  await pending;
  expect(request.result.value).toBeNull();
  expect(request.loading.value).toBe(false);
});
it("aborts and prevents result writes after the view is disposed", async () => {
  const request = scope.run(() => useLatestRequest<string>())!;
  let signal!: AbortSignal;
  let finish!: (value: string) => void;
  const pending = request.execute((next) => {
    signal = next;
    return new Promise((resolve) => (finish = resolve));
  });
  scope.stop();
  finish("late");
  await pending;
  expect(signal.aborted).toBe(true);
  expect(request.result.value).toBeNull();
});
it("leaves a failed diagnostic empty and ready to retry", async () => {
  const request = scope.run(() => useLatestRequest<string>())!;
  await request.execute(async () => {
    throw new Error("unavailable");
  });
  expect(request.loading.value).toBe(false);
  expect(request.result.value).toBeNull();
  expect(request.failed.value).toBe(true);
  await request.execute(async () => "recovered");
  expect(request.result.value).toBe("recovered");
  expect(request.failed.value).toBe(false);
});
it("does not let an older failure erase a newer department result", async () => {
  const request = scope.run(() => useLatestRequest<string[]>())!;
  let failOld!: (error: Error) => void;
  const old = request.execute(
    () => new Promise((_resolve, reject) => (failOld = reject)),
  );
  await request.execute(async () => ["new department member"]);
  failOld(new Error("old department unavailable"));
  await old;
  expect(request.result.value).toEqual(["new department member"]);
  expect(request.failed.value).toBe(false);
});
it("clears a failure when resetting the request context", async () => {
  const request = scope.run(() => useLatestRequest<string>())!;
  await request.execute(async () => {
    throw new Error("unavailable");
  });
  request.reset();
  expect(request.failed.value).toBe(false);
  expect(request.result.value).toBeNull();
});

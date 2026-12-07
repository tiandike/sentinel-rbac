import { onScopeDispose, ref, shallowRef } from "vue";

export function useLatestRequest<T>() {
  const result = shallowRef<T | null>(null),
    loading = ref(false),
    failed = ref(false);
  let generation = 0;
  let controller: AbortController | undefined;
  function reset() {
    generation++;
    controller?.abort();
    controller = undefined;
    result.value = null;
    loading.value = false;
    failed.value = false;
  }
  async function execute(task: (signal: AbortSignal) => Promise<T>) {
    controller?.abort();
    const current = ++generation;
    controller = new AbortController();
    loading.value = true;
    failed.value = false;
    result.value = null;
    try {
      const value = await task(controller.signal);
      if (current === generation) result.value = value;
    } catch {
      /* API owns user-visible errors. Cancelled/stale requests never replace results. */
      if (current === generation) failed.value = true;
    } finally {
      if (current === generation) loading.value = false;
    }
  }
  onScopeDispose(reset);
  return { result, loading, failed, reset, execute };
}

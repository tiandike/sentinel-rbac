import { computed } from "vue";
import { useLatestRequest } from "./useLatestRequest";

export function useReferenceOptions<T extends { id: number }>(
  can: (permission: string) => boolean,
  permission: string,
  fetchOptions: (signal: AbortSignal) => Promise<T[]>,
  fallback: () => T[],
) {
  const request = useLatestRequest<T[]>();
  const items = computed(() => [
    ...new Map(
      [...fallback(), ...(request.result.value || [])].map((item) => [
        item.id,
        item,
      ]),
    ).values(),
  ]);
  const ready = computed(() => request.result.value !== null);
  async function load() {
    if (!can(permission)) {
      request.reset();
      return;
    }
    await request.execute(fetchOptions);
  }
  return {
    items,
    ready,
    failed: request.failed,
    loading: request.loading,
    load,
  };
}

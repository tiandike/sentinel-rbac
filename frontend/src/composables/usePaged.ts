import { computed, onScopeDispose, ref, shallowRef, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api, query } from "../api";
import type { Page } from "../types";
import { normalizeFilters, filterSignature, resultRange } from "../listState";

export function usePaged<T>(
  path: string,
  filters: () => Record<string, unknown>,
) {
  const route = useRoute(),
    router = useRouter();
  const positive = (value: unknown, fallback: number) =>
    typeof value === "string" &&
    /^\d+$/.test(value) &&
    Number.isSafeInteger(Number(value)) &&
    Number(value) > 0
      ? Number(value)
      : fallback;
  const items = shallowRef<T[]>([]),
    pageData = shallowRef<Page<T> | null>(null),
    total = ref(0),
    page = ref(positive(route.query.page, 1)),
    pageSize = ref(
      [10, 20, 50].includes(positive(route.query.page_size, 10))
        ? positive(route.query.page_size, 10)
        : 10,
    ),
    loading = ref(false),
    failed = ref(false),
    hasLoaded = ref(false),
    appliedFilters = shallowRef<Record<string, unknown>>({}),
    displayedPage = ref(page.value),
    displayedSize = ref(pageSize.value);
  const pendingFilters = computed(
    () =>
      hasLoaded.value &&
      filterSignature(filters()) !== filterSignature(appliedFilters.value),
  );
  const hasFilters = computed(
    () => Object.keys(appliedFilters.value).length > 0,
  );
  const range = computed(() =>
    resultRange(
      displayedPage.value,
      displayedSize.value,
      items.value.length,
      total.value,
    ),
  );
  let sequence = 0;
  let controller: AbortController | undefined;
  let writingQuery = false;
  let active = true;
  onScopeDispose(() => {
    active = false;
    sequence++;
    controller?.abort();
  });
  watch(
    () => route.query,
    () => {
      if (writingQuery || !active) return;
      page.value = positive(route.query.page, 1);
      pageSize.value = [10, 20, 50].includes(
        positive(route.query.page_size, 10),
      )
        ? positive(route.query.page_size, 10)
        : 10;
      void load();
    },
  );
  async function load(reset = false) {
    if (!active) return;
    if (reset) page.value = 1;
    controller?.abort();
    controller = new AbortController();
    const signal = controller.signal;
    const current = ++sequence;
    const requestFilters = normalizeFilters(filters());
    const requestedPage = page.value,
      requestedSize = pageSize.value;
    loading.value = true;
    failed.value = false;
    try {
      const values: Record<string, unknown> = {
        ...requestFilters,
        page: requestedPage === 1 ? undefined : requestedPage,
        page_size: requestedSize === 10 ? undefined : requestedSize,
      };
      const nextQuery = Object.fromEntries(
        Object.entries(values)
          .filter(([, value]) => value !== "" && value != null)
          .map(([key, value]) => [key, String(value)]),
      );
      if (
        JSON.stringify(Object.entries(route.query).sort()) !==
        JSON.stringify(Object.entries(nextQuery).sort())
      ) {
        writingQuery = true;
        try {
          await router.replace({ query: nextQuery });
        } finally {
          writingQuery = false;
        }
      }
      if (!active || current !== sequence) return;
      const data = await api<Page<T>>(
        path +
          query({
            ...requestFilters,
            page: requestedPage,
            page_size: requestedSize,
          }),
        { signal },
      );
      if (current !== sequence) return;
      if (!data.items.length && page.value > 1) {
        page.value = Math.max(1, Math.ceil(data.total / pageSize.value));
        await load();
        return;
      }
      items.value = data.items;
      pageData.value = data;
      total.value = data.total;
      appliedFilters.value = requestFilters;
      displayedPage.value = requestedPage;
      displayedSize.value = requestedSize;
      hasLoaded.value = true;
    } catch {
      if (current === sequence) {
        failed.value = true;
      }
    } finally {
      if (current === sequence) loading.value = false;
    }
  }
  return {
    items,
    pageData,
    total,
    page,
    pageSize,
    loading,
    failed,
    load,
    appliedFilters,
    pendingFilters,
    hasFilters,
    hasLoaded,
    range,
  };
}

import { reactive, toRefs, watch } from "vue";
import { useRoute } from "vue-router";

type FilterValue = string | number | undefined;
export function useListFilters<T extends Record<string, FilterValue>>(
  defaults: T,
) {
  const route = useRoute();
  const state = reactive({ ...defaults }) as T;
  function read() {
    for (const key of Object.keys(defaults) as (keyof T & string)[]) {
      const raw = route.query[key];
      const value = typeof raw === "string" ? raw : undefined;
      const numeric =
        typeof defaults[key] === "number" || defaults[key] === undefined;
      state[key] = (
        numeric
          ? value && /^\d+$/.test(value) && Number(value) > 0
            ? Number(value)
            : defaults[key]
          : (value ?? defaults[key])
      ) as T[typeof key];
    }
  }
  read();
  watch(() => route.query, read, { flush: "sync" });
  return toRefs(state);
}

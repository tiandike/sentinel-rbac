import { beforeEach, afterEach, expect, it, vi } from "vitest";
import { effectScope, reactive, type EffectScope } from "vue";
const state = vi.hoisted(() => ({
  route: { query: {} as Record<string, unknown> },
}));
vi.mock("vue-router", () => ({ useRoute: () => state.route }));
import { useListFilters } from "../composables/useListFilters";
let scope: EffectScope;
beforeEach(() => {
  state.route = reactive({ query: {} as Record<string, unknown> });
  scope = effectScope();
});
afterEach(() => scope.stop());
it("restores typed filters from the URL", () => {
  state.route.query = { q: "云杉", department_id: "5", status: "active" };
  const filters = scope.run(() =>
    useListFilters({
      q: "",
      department_id: undefined as number | undefined,
      status: "",
    }),
  )!;
  expect(filters.q.value).toBe("云杉");
  expect(filters.department_id.value).toBe(5);
  expect(filters.status.value).toBe("active");
});
it("rejects invalid numeric and duplicate filter parameters", () => {
  state.route.query = { q: ["a", "b"], department_id: "-4" };
  const filters = scope.run(() =>
    useListFilters({ q: "", department_id: undefined as number | undefined }),
  )!;
  expect(filters.q.value).toBe("");
  expect(filters.department_id.value).toBeUndefined();
});
it("restores filter controls when browser history changes", () => {
  const filters = scope.run(() =>
    useListFilters({ q: "", department_id: undefined as number | undefined }),
  )!;
  state.route.query = { q: "历史筛选", department_id: "3" };
  expect(filters.q.value).toBe("历史筛选");
  expect(filters.department_id.value).toBe(3);
  state.route.query = {};
  expect(filters.q.value).toBe("");
  expect(filters.department_id.value).toBeUndefined();
});

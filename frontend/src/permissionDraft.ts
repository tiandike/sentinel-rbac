import type { Permission } from "./types";
export function permissionGroups(
  permissions: Permission[],
  query: string,
  selectedOnly: boolean,
  selected: number[],
) {
  const needle = query.trim().toLocaleLowerCase();
  const matched = permissions.filter(
    (p) =>
      (!selectedOnly || selected.includes(p.id)) &&
      (!needle ||
        `${p.name} ${p.code} ${p.path} ${p.method} ${p.group}`
          .toLocaleLowerCase()
          .includes(needle)),
  );
  return [...new Set(matched.map((p) => p.group))].map((name) => ({
    name,
    items: matched.filter((p) => p.group === name),
  }));
}
export function permissionChanges(previous: number[], next: number[]) {
  const before = new Set(previous),
    after = new Set(next);
  return {
    added: [...after].filter((id) => !before.has(id)),
    removed: [...before].filter((id) => !after.has(id)),
  };
}
export const readPermissionIds = (permissions: Permission[]) =>
  permissions
    .filter(
      (permission) =>
        permission.method === "GET" && !permission.code.endsWith(".export"),
    )
    .map((permission) => permission.id);
export function roleDraftSignature<
  T extends {
    permission_ids: number[];
    custom_dept_ids: number[];
    data_scope: string;
  },
>(draft: T) {
  const normalized = (values: number[]) =>
    [...new Set(values)].sort((a, b) => a - b);
  return JSON.stringify({
    ...draft,
    permission_ids: normalized(draft.permission_ids),
    custom_dept_ids:
      draft.data_scope === "CUSTOM" ? normalized(draft.custom_dept_ids) : [],
  });
}

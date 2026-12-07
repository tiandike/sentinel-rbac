import type { Permission, Role, User } from "./types";
export interface ReviewRow {
  label: string;
  before: string;
  after: string;
}
export const scopeNames: Record<string, string> = {
  ALL: "全部数据",
  DEPT: "本部门",
  DEPT_TREE: "部门及下级",
  SELF: "仅本人",
  CUSTOM: "自定义部门",
};
const sameIds = (a: number[], b: number[]) =>
  JSON.stringify([...new Set(a)].sort((x, y) => x - y)) ===
  JSON.stringify([...new Set(b)].sort((x, y) => x - y));
export function roleReview(
  previous: Role | null,
  next: {
    name: string;
    code: string;
    description: string;
    data_scope: string;
    permission_ids: number[];
    custom_dept_ids: number[];
  },
  catalog: Permission[],
  departmentName: (id: number) => string,
) {
  const rows: ReviewRow[] = [];
  const warnings: string[] = [];
  for (const [key, label] of [
    ["name", "角色名称"],
    ["code", "角色标识"],
    ["description", "角色说明"],
  ] as const) {
    if (!previous || previous[key] !== next[key])
      rows.push({
        label,
        before: previous?.[key] || "—",
        after: next[key] || "—",
      });
  }
  const scopeLabel = (scope: string, ids: number[]) =>
    scope === "CUSTOM"
      ? `${scopeNames.CUSTOM}：${[...new Set(ids)]
          .sort((a, b) => a - b)
          .map(departmentName)
          .join("、")}`
      : scopeNames[scope] || scope;
  if (
    !previous ||
    previous.data_scope !== next.data_scope ||
    (next.data_scope === "CUSTOM" &&
      !sameIds(previous.custom_dept_ids, next.custom_dept_ids))
  ) {
    rows.push({
      label: "数据范围",
      before: previous
        ? scopeLabel(previous.data_scope, previous.custom_dept_ids)
        : "—",
      after: scopeLabel(next.data_scope, next.custom_dept_ids),
    });
    if (next.data_scope === "ALL")
      warnings.push("数据范围将覆盖当前企业全部记录，请确认符合该岗位职责。");
  }
  const before = previous?.permission_ids || [];
  const after = new Set(next.permission_ids);
  for (const id of [...new Set([...before, ...next.permission_ids])]) {
    const had = before.includes(id),
      has = after.has(id);
    if (had === has) continue;
    const p =
      catalog.find((item) => item.id === id) ||
      previous?.permissions.find((item) => item.id === id);
    const label = p ? `${p.name} · ${p.method}` : `权限 #${id}`;
    rows.push({
      label,
      before: had ? "已授权" : "未授权",
      after: has ? "授权" : "移除授权",
    });
    if (
      has &&
      p &&
      (p.method === "DELETE" ||
        p.code.endsWith(".export") ||
        /^(users|roles)\.(create|update)$/.test(p.code))
    )
      warnings.push(`新增敏感操作：${p.name}。`);
  }
  return { rows, warnings };
}
export function userReview(
  previous: User | null,
  next: {
    name: string;
    username: string;
    department_id: number;
    role_ids: number[];
    enabled: boolean;
  },
  departmentName: (id: number) => string,
  roleName: (id: number) => string,
) {
  const rows: ReviewRow[] = [];
  const warnings: string[] = [];
  if (!previous)
    rows.push({ label: "登录账号", before: "—", after: next.username });
  if (!previous || previous.name !== next.name)
    rows.push({
      label: "成员姓名",
      before: previous?.name || "—",
      after: next.name,
    });
  if (!previous || previous.department_id !== next.department_id)
    rows.push({
      label: "所属部门",
      before: previous?.department_name || "—",
      after: departmentName(next.department_id),
    });
  if (
    !previous ||
    !sameIds(
      previous.roles.map((role) => role.id),
      next.role_ids,
    )
  )
    rows.push({
      label: "分配角色",
      before: previous?.roles.map((role) => role.name).join("、") || "—",
      after: [...new Set(next.role_ids)].map(roleName).join("、"),
    });
  if (previous && previous.enabled !== next.enabled) {
    rows.push({
      label: "账号状态",
      before: previous.enabled ? "正常" : "停用",
      after: next.enabled ? "正常" : "停用",
    });
    if (!next.enabled)
      warnings.push(
        "停用后该成员不能登录，客户归属不会自动转移，请安排业务交接。",
      );
  }
  if (previous && rows.length)
    warnings.push("保存后，该成员已有登录会话将失效，需要重新登录。");
  return { rows, warnings };
}

import { expect, it } from "vitest";
import { roleReview, userReview } from "../changeReview";
import type { Role, User, Permission } from "../types";
const catalog: Permission[] = [
  {
    id: 1,
    name: "查看客户",
    code: "customers.read",
    method: "GET",
    path: "/api/customers",
    group: "客户",
  },
  {
    id: 2,
    name: "删除客户",
    code: "customers.delete",
    method: "DELETE",
    path: "/api/customers/:id",
    group: "客户",
  },
  {
    id: 3,
    name: "导出客户",
    code: "customers.export",
    method: "GET",
    path: "/api/customers/export",
    group: "客户",
  },
];
const role: Role = {
  id: 1,
  name: "业务岗位",
  code: "business",
  description: "原说明",
  data_scope: "SELF",
  scope_label: "仅本人",
  custom_dept_ids: [],
  permission_ids: [1],
  permissions: [catalog[0]],
  built_in: false,
  revision: 1,
  member_count: 2,
  enabled_member_count: 1,
};
const member: User = {
  id: 3,
  username: "staff",
  name: "业务专员",
  department_id: 2,
  department_name: "业务部",
  enabled: true,
  revision: 1,
  created_at: "2026-12-01T00:00:00",
  roles: [
    {
      id: 1,
      name: "业务岗位",
      code: "business",
      data_scope: "SELF",
      scope_label: "仅本人",
    },
  ],
};
const dept = (id: number) => `部门${id}`,
  roleName = (id: number) => `角色${id}`;
it("lists an exact metadata change without implying permission changes", () => {
  const review = roleReview(
    role,
    { ...role, description: "新说明" },
    catalog,
    dept,
  );
  expect(review.rows).toEqual([
    { label: "角色说明", before: "原说明", after: "新说明" },
  ]);
  expect(review.warnings).toEqual([]);
});
it("flags actual additions of delete and export permissions", () => {
  const review = roleReview(
    role,
    { ...role, permission_ids: [1, 2, 3] },
    catalog,
    dept,
  );
  expect(review.rows.map((row) => row.after)).toEqual(["授权", "授权"]);
  expect(review.warnings).toHaveLength(2);
});
it("shows permission removal even if that permission is absent from the loaded catalog", () => {
  const review = roleReview(role, { ...role, permission_ids: [] }, [], dept);
  expect(review.rows[0]).toEqual({
    label: "查看客户 · GET",
    before: "已授权",
    after: "移除授权",
  });
});
it("identifies enterprise-wide scope and describes custom departments by name", () => {
  expect(
    roleReview(role, { ...role, data_scope: "ALL" }, catalog, dept).warnings,
  ).toHaveLength(1);
  const review = roleReview(
    role,
    { ...role, data_scope: "CUSTOM", custom_dept_ids: [3, 2] },
    catalog,
    dept,
  );
  expect(review.rows[0].after).toBe("自定义部门：部门2、部门3");
});
it("does not report reordered custom scopes or roles as configuration changes", () => {
  const custom = { ...role, data_scope: "CUSTOM", custom_dept_ids: [2, 3] };
  expect(
    roleReview(custom, { ...custom, custom_dept_ids: [3, 2] }, catalog, dept)
      .rows,
  ).toEqual([]);
  expect(
    userReview(member, { ...member, role_ids: [1] }, dept, roleName).rows,
  ).toEqual([]);
});
it("explains account suspension and session invalidation before submission", () => {
  const review = userReview(
    member,
    { ...member, role_ids: [1], enabled: false },
    dept,
    roleName,
  );
  expect(review.rows).toEqual([
    { label: "账号状态", before: "正常", after: "停用" },
  ]);
  expect(review.warnings).toHaveLength(2);
  expect(review.warnings[0]).toContain("客户归属不会自动转移");
});
it("never includes the initial password in a new-member review", () => {
  const input = { ...member, role_ids: [1], password: "must-not-appear" };
  expect(JSON.stringify(userReview(null, input, dept, roleName))).not.toContain(
    input.password,
  );
});

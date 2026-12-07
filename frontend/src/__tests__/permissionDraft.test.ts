import { describe, it, expect } from "vitest";
import {
  permissionChanges,
  permissionGroups,
  readPermissionIds,
  roleDraftSignature,
} from "../permissionDraft";
import type { Permission } from "../types";
const permissions: Permission[] = [
  {
    id: 1,
    code: "customers.read",
    name: "查看客户",
    group: "客户台账",
    method: "GET",
    path: "/api/customers",
  },
  {
    id: 2,
    code: "customers.update",
    name: "编辑客户",
    group: "客户台账",
    method: "PATCH",
    path: "/api/customers/:id",
  },
  {
    id: 3,
    code: "customers.export",
    name: "导出客户",
    group: "客户台账",
    method: "GET",
    path: "/api/customers/export",
  },
  {
    id: 4,
    code: "roles.read",
    name: "查看角色",
    group: "角色权限",
    method: "GET",
    path: "/api/roles",
  },
];
describe("permission draft review", () => {
  it("searches methods and paths without case sensitivity", () =>
    expect(
      permissionGroups(permissions, " PATCH ", false, [])
        .flatMap((group) => group.items)
        .map((p) => p.id),
    ).toEqual([2]));
  it("combines the selected-only view with search", () =>
    expect(
      permissionGroups(permissions, "客户", true, [1, 4])
        .flatMap((group) => group.items)
        .map((p) => p.id),
    ).toEqual([1]));
  it("does not include bulk export in the view-only preset", () =>
    expect(readPermissionIds(permissions)).toEqual([1, 4]));
  it("reviews additions and removals as sets without mutating the draft", () => {
    const previous = [1, 2, 2],
      next = [2, 3, 3];
    expect(permissionChanges(previous, next)).toEqual({
      added: [3],
      removed: [1],
    });
    expect(previous).toEqual([1, 2, 2]);
    expect(next).toEqual([2, 3, 3]);
  });
  it("treats restored permissions as unchanged even when selection order differs", () => {
    const draft = {
      name: "业务角色",
      permission_ids: [2, 1],
      custom_dept_ids: [],
      data_scope: "SELF",
    };
    expect(roleDraftSignature(draft)).toBe(
      roleDraftSignature({ ...draft, permission_ids: [1, 2] }),
    );
  });
  it("ignores inactive custom department selections for non-custom scopes", () => {
    const draft = {
      permission_ids: [1],
      custom_dept_ids: [3],
      data_scope: "SELF",
    };
    expect(roleDraftSignature(draft)).toBe(
      roleDraftSignature({ ...draft, custom_dept_ids: [] }),
    );
  });
  it("still detects a real data scope change", () => {
    const draft = {
      permission_ids: [1],
      custom_dept_ids: [3],
      data_scope: "CUSTOM",
    };
    expect(roleDraftSignature(draft)).not.toBe(
      roleDraftSignature({ ...draft, custom_dept_ids: [4] }),
    );
  });
});

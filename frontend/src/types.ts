export interface Department {
  id: number;
  name: string;
  parent_id: number | null;
  member_count: number;
}
export interface Permission {
  id: number;
  code: string;
  name: string;
  group: string;
  path: string;
  method: string;
}
export interface RoleSummary {
  id: number;
  name: string;
  code: string;
  data_scope: string;
  scope_label: string;
}
export interface Role extends RoleSummary {
  description: string;
  custom_dept_ids: number[];
  permission_ids: number[];
  permissions: Permission[];
  built_in: boolean;
  revision: number;
  member_count: number;
  enabled_member_count: number;
}
export interface User {
  id: number;
  username: string;
  name: string;
  department_id: number;
  department_name: string;
  enabled: boolean;
  revision: number;
  allowed_actions?: { update: boolean };
  roles: RoleSummary[];
  created_at: string;
}
export interface Profile extends User {
  tenant_id: number;
  tenant_name: string;
  permissions: string[];
  unrestricted_permissions?: string[];
  policy_version: number;
}
export interface Customer {
  allowed_actions?: { detail: boolean; update: boolean; delete: boolean };
  id: number;
  name: string;
  industry: string;
  contact: string;
  status: string;
  department_id: number;
  department_name: string;
  owner_id: number;
  owner_name: string;
  revision: number;
  created_at: string;
}
export interface Audit {
  id: number;
  actor_name: string;
  actor_id: number | null;
  method: string;
  path: string;
  status: number;
  request_id: string;
  ip: string;
  duration_ms: number;
  permission: string;
  created_at: string;
}
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  summary?: { all: number; enabled: number; disabled: number };
}
export interface Dashboard {
  visible_customers: number;
  active_customers: number;
  visible_users: number | null;
  role_count: number;
  permission_count: number;
  scope_labels: string[];
  departments: { name: string; count: number }[];
  recent_activity: Audit[];
  operations: {
    disabled_users: number | null;
    unassigned_roles: number | null;
    audit_scope: "tenant" | "self";
    window_hours: number;
    requests: number;
    denied: number;
    errors: number;
  };
}
export interface Decision {
  allowed: boolean;
  api_allowed: boolean;
  row_allowed: boolean | null;
  method: string;
  path: string;
  permission: string;
  grants: { role: string; scope: string }[];
  tenant_id: number;
  reason: string;
}

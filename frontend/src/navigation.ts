export const navigationGroups = [
  {
    title: "概览",
    items: [
      {
        label: "工作台",
        path: "/",
        icon: "home",
        permission: "dashboard.read",
      },
    ],
  },
  {
    title: "权限管理",
    items: [
      {
        label: "用户管理",
        path: "/users",
        icon: "user",
        permission: "users.read",
      },
      {
        label: "角色与权限",
        path: "/roles",
        icon: "key",
        permission: "roles.read",
      },
      {
        label: "组织架构",
        path: "/departments",
        icon: "org",
        permission: "departments.read",
      },
      {
        label: "接口权限",
        path: "/permissions",
        icon: "api",
        permission: "permissions.read",
      },
    ],
  },
  {
    title: "业务与安全",
    items: [
      {
        label: "客户台账",
        path: "/customers",
        icon: "folder",
        permission: "customers.read",
      },
      {
        label: "审计日志",
        path: "/audit",
        icon: "audit",
        permission: "audit.read",
      },
      { label: "鉴权验证", path: "/lab", icon: "lab", permission: "" },
    ],
  },
];

export function landingPath(permissions: readonly string[]) {
  const preferred = [
    "/",
    "/customers",
    "/users",
    "/roles",
    "/departments",
    "/permissions",
    "/audit",
  ];
  const entries = navigationGroups.flatMap((group) => group.items);
  return (
    preferred.find((path) =>
      entries.some(
        (item) => item.path === path && permissions.includes(item.permission),
      ),
    ) || "/lab"
  );
}

export function safeRedirect(value: unknown, fallback: string) {
  if (
    typeof value !== "string" ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    value.includes("\\") ||
    /[\u0000-\u0020]/.test(value) ||
    /^\/login(?:[/?#]|$)/.test(value)
  )
    return fallback;
  return value;
}

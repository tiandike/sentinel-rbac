import { createRouter, createWebHistory } from "vue-router";
import { useAuth } from "./stores/auth";
import Login from "./views/Login.vue";
import Shell from "./components/Shell.vue";
import { landingPath } from "./navigation";

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: Login, meta: { public: true } },
    {
      path: "/",
      component: Shell,
      children: [
        {
          path: "",
          name: "dashboard",
          component: () => import("./views/Dashboard.vue"),
          meta: { title: "工作台", permission: "dashboard.read" },
        },
        {
          path: "users",
          component: () => import("./views/Users.vue"),
          meta: { title: "用户管理", permission: "users.read" },
        },
        {
          path: "roles",
          component: () => import("./views/Roles.vue"),
          meta: { title: "角色与权限", permission: "roles.read" },
        },
        {
          path: "departments",
          component: () => import("./views/Departments.vue"),
          meta: { title: "组织架构", permission: "departments.read" },
        },
        {
          path: "permissions",
          component: () => import("./views/Permissions.vue"),
          meta: { title: "接口权限", permission: "permissions.read" },
        },
        {
          path: "customers",
          component: () => import("./views/Customers.vue"),
          meta: { title: "客户台账", permission: "customers.read" },
        },
        {
          path: "audit",
          component: () => import("./views/Audit.vue"),
          meta: { title: "审计日志", permission: "audit.read" },
        },
        {
          path: "lab",
          component: () => import("./views/Lab.vue"),
          meta: { title: "鉴权验证" },
        },
        {
          path: "forbidden",
          component: () => import("./views/Forbidden.vue"),
          meta: { title: "访问受限" },
        },
      ],
    },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
});

router.beforeEach(async (to) => {
  const auth = useAuth();
  await auth.init();
  if (!to.meta.public && !auth.user)
    return { path: "/login", query: { redirect: to.fullPath } };
  if (to.path === "/login" && auth.user)
    return landingPath(auth.user.permissions);
  if (to.path === "/" && auth.user && !auth.can("dashboard.read"))
    return landingPath(auth.user.permissions);
  if (to.meta.permission && !auth.can(to.meta.permission as string))
    return {
      path: "/forbidden",
      query: {
        permission: to.meta.permission as string,
        target: to.path,
        title: to.meta.title as string,
      },
    };
});
window.addEventListener("session-expired", () => {
  void router.replace({
    path: "/login",
    query: { redirect: router.currentRoute.value.fullPath },
  });
});
router.afterEach((to) => {
  document.title = `${to.meta.title || "登录"} · Sentinel 企业权限平台`;
});

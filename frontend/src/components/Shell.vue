<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  watch,
} from "vue";
import { useRoute, useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { api, body } from "../api";
import { useAuth } from "../stores/auth";
import AppIcon from "./AppIcon.vue";
import { navigationGroups } from "../navigation";
const auth = useAuth(),
  route = useRoute(),
  router = useRouter();
const mobileOpen = ref(false),
  reloadKey = ref(0),
  refreshing = ref(false);
const compactQuery = window.matchMedia("(max-width:700px)");
const isCompact = ref(compactQuery.matches);
const updateCompact = () => {
  isCompact.value = compactQuery.matches;
  if (!isCompact.value) mobileOpen.value = false;
};
compactQuery.addEventListener("change", updateCompact);
function closeMobileNav() {
  mobileOpen.value = false;
  void nextTick(() =>
    document.querySelector<HTMLButtonElement>(".mobile-menu")?.focus(),
  );
}
const closeWithEscape = (event: KeyboardEvent) => {
  if (event.key === "Escape" && mobileOpen.value) {
    mobileOpen.value = false;
    void nextTick(() =>
      document.querySelector<HTMLButtonElement>(".mobile-menu")?.focus(),
    );
  }
  if (event.key === "Tab" && mobileOpen.value && isCompact.value) {
    const targets = Array.from(
      document.querySelectorAll<HTMLElement>(
        ".sidebar a[href], .sidebar button:not([disabled])",
      ),
    ).filter((element) => element.getClientRects().length);
    const first = targets[0],
      last = targets.at(-1);
    if (!first || !last) return;
    if (
      event.shiftKey &&
      (document.activeElement === first ||
        !document.querySelector(".sidebar")?.contains(document.activeElement))
    ) {
      event.preventDefault();
      last.focus();
    } else if (
      !event.shiftKey &&
      (document.activeElement === last ||
        !document.querySelector(".sidebar")?.contains(document.activeElement))
    ) {
      event.preventDefault();
      first.focus();
    }
  }
};
window.addEventListener("keydown", closeWithEscape);
watch(mobileOpen, async (visible) => {
  if (visible) {
    await nextTick();
    document
      .querySelector<HTMLAnchorElement>(".navigation a.selected, .navigation a")
      ?.focus();
  }
});
onBeforeUnmount(() => {
  compactQuery.removeEventListener("change", updateCompact);
  window.removeEventListener("keydown", closeWithEscape);
});
const ready = ref<{
  database: string;
  session_store: string;
  environment: string;
} | null>(null);
const passwordOpen = ref(false),
  savingPassword = ref(false),
  passwordForm = ref({ old_password: "", new_password: "", confirm: "" });
const groups = navigationGroups;
const visibleGroups = computed(() =>
  groups
    .map((g) => ({
      ...g,
      items: g.items.filter((i) => !i.permission || auth.can(i.permission)),
    }))
    .filter((g) => g.items.length),
);
const isLocal = computed(() => ready.value?.environment !== "production");
const online = import.meta.env.VITE_PUBLIC_DEMO === "true";
onMounted(async () => {
  try {
    const res = await fetch("/ready");
    if (res.ok) ready.value = await res.json();
  } catch {
    /* header shows unknown */
  }
});
async function refresh() {
  refreshing.value = true;
  try {
    await auth.reload();
    reloadKey.value++;
    if (route.meta.permission && !auth.can(route.meta.permission as string))
      await router.replace({
        path: "/forbidden",
        query: {
          permission: route.meta.permission as string,
          target: route.path,
          title: route.meta.title as string,
        },
      });
    ElMessage.success("已从服务器重新获取最新授权");
  } catch {
    /* API displays the failure and retains the current page. */
  } finally {
    refreshing.value = false;
  }
}
async function logout() {
  try {
    await auth.logout();
    await router.replace("/login");
  } catch {
    /* API provides message; keep account visible if revocation failed */
  }
}
async function changePassword() {
  if (passwordForm.value.new_password.length < 10)
    return void ElMessage.warning("新密码至少 10 位");
  if (passwordForm.value.new_password !== passwordForm.value.confirm)
    return void ElMessage.warning("两次输入的新密码不一致");
  savingPassword.value = true;
  try {
    await api(
      "/auth/password",
      body("POST", {
        old_password: passwordForm.value.old_password,
        new_password: passwordForm.value.new_password,
      }),
    );
    passwordOpen.value = false;
    passwordForm.value = { old_password: "", new_password: "", confirm: "" };
    ElMessage.success("密码已更新，所有旧会话已失效，请重新登录");
    await auth.logout();
    await router.replace("/login");
  } catch {
    /* API displays validation or service errors. */
  } finally {
    savingPassword.value = false;
  }
}
</script>
<template>
  <div class="app-layout">
    <a class="skip-link" href="#main-content">跳到主要内容</a>
    <button
      v-if="mobileOpen"
      class="sidebar-scrim"
      aria-hidden="true"
      tabindex="-1"
      @click="mobileOpen = false"
    ></button>
    <aside
      class="sidebar"
      :class="{ open: mobileOpen }"
      :inert="isCompact && !mobileOpen"
    >
      <button
        class="mobile-nav-close"
        aria-label="关闭导航"
        @click="closeMobileNav"
      >
        <AppIcon name="close" />
      </button>
      <router-link to="/" class="brand" aria-label="Sentinel 工作台"
        ><span class="brand-mark"
          ><svg viewBox="0 0 32 36" aria-hidden="true">
            <path d="M16 3 28 8v11c0 7-12 14-12 14S4 26 4 19V8Z" />
            <path d="m10 17 4 4 8-9" /></svg></span
        ><span
          >sentinel<span class="brand-sub">企业权限平台</span></span
        ></router-link
      >
      <div class="workspace-switch">
        <span class="workspace-icon">{{
          auth.user?.tenant_name.slice(0, 1)
        }}</span>
        <div>
          {{ auth.user?.tenant_name }}<small>Enterprise workspace</small>
        </div>
        <span class="workspace-pill">企业</span>
      </div>
      <nav class="navigation" aria-label="主导航">
        <div
          v-for="group in visibleGroups"
          :key="group.title"
          class="nav-group"
        >
          <div class="nav-label">{{ group.title }}</div>
          <router-link
            v-for="item in group.items"
            :key="item.path"
            :to="item.path"
            :class="{ selected: route.path === item.path }"
            @click="mobileOpen = false"
            ><AppIcon :name="item.icon" /><span>{{ item.label }}</span
            ><span v-if="route.path === item.path" class="active-dot"></span
          ></router-link>
        </div>
      </nav>
      <div class="sidebar-bottom">
        <div class="security-note">
          <AppIcon name="lock" :size="16" /><span>每一份权限，都有边界</span>
        </div>
        <div class="sidebar-version">
          <span>Sentinel Console</span><span>v1.5.0</span>
        </div>
      </div>
    </aside>
    <div class="main-layout" :inert="isCompact && mobileOpen">
      <header class="topbar">
        <div class="breadcrumb">
          <el-button
            class="mobile-menu"
            text
            aria-label="打开导航"
            @click="mobileOpen = true"
            ><AppIcon name="menu" /></el-button
          ><span class="breadcrumb-home">管理控制台</span
          ><span class="slash">/</span><strong>{{ route.meta.title }}</strong>
        </div>
        <div class="topbar-right">
          <span class="environment-tag">{{
            online
              ? "在线演示环境"
              : ready
                ? isLocal
                  ? "本地开发环境"
                  : "生产环境"
                : "正在检查服务"
          }}</span><el-tooltip content="重新获取角色与接口授权"
            ><el-button
              text
              :loading="refreshing"
              aria-label="刷新授权"
              @click="refresh"
              ><AppIcon name="refresh" /></el-button
          ></el-tooltip>
          <div class="header-separator"></div>
          <el-dropdown
            trigger="click"
            @command="
              (c: string) =>
                c === 'logout'
                  ? logout()
                  : c === 'access'
                    ? router.push('/lab')
                    : (passwordOpen = true)
            "
            ><button class="account-button">
              <span class="avatar">{{ auth.user?.name.slice(-2) }}</span><span
                class="account-name"
                >{{ auth.user?.name }}</span
              ><AppIcon name="chevron" :size="12" /></button
            ><template #dropdown
              ><el-dropdown-menu
                ><el-dropdown-item disabled
                  >{{ auth.user?.username }} ·
                  {{ auth.user?.department_name }}</el-dropdown-item
                ><el-dropdown-item command="access">我的权限</el-dropdown-item
                ><el-dropdown-item command="password">修改密码</el-dropdown-item
                ><el-dropdown-item divided command="logout"
                  >退出登录 / 切换账号</el-dropdown-item
                ></el-dropdown-menu
              ></template
            ></el-dropdown
          >
        </div>
      </header>
      <main id="main-content" class="page-content" tabindex="-1">
        <router-view v-slot="{ Component }"
          ><component :is="Component" :key="route.path + reloadKey"
        /></router-view>
      </main>
      <footer class="main-footer">
        <span>Sentinel · 让授权清晰，让协作有序</span
        ><span v-if="ready"
          >{{
            ready.database === "mysql"
              ? "MySQL 8.0"
              : online
                ? "SQLite 演示数据"
                : "SQLite 开发模式"
          }}<span class="footer-dot">·</span
          >{{
            ready.session_store === "redis"
              ? "Redis 会话"
              : online
                ? "独立持久化会话"
                : "内存会话 · 单进程"
          }}</span
        >
      </footer>
    </div>
    <el-dialog
      v-model="passwordOpen"
      title="修改登录密码"
      width="440px"
      :close-on-click-modal="false"
      ><p class="muted dialog-intro">
        更新密码后，所有设备上的旧会话都会立即失效。
      </p>
      <el-form label-position="top" @submit.prevent="changePassword"
        ><el-form-item label="原密码"
          ><el-input
            v-model="passwordForm.old_password"
            type="password"
            show-password
            autocomplete="current-password" /></el-form-item
        ><el-form-item label="新密码（至少 10 位）"
          ><el-input
            v-model="passwordForm.new_password"
            type="password"
            show-password
            autocomplete="new-password" /></el-form-item
        ><el-form-item label="确认新密码"
          ><el-input
            v-model="passwordForm.confirm"
            type="password"
            show-password
            autocomplete="new-password" /></el-form-item></el-form
      ><template #footer
        ><el-button @click="passwordOpen = false">取消</el-button
        ><el-button
          type="primary"
          :loading="savingPassword"
          @click="changePassword"
          >更新密码</el-button
        ></template
      ></el-dialog
    >
  </div>
</template>

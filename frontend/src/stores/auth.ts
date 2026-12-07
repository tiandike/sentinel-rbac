import { defineStore } from "pinia";
import { computed, ref } from "vue";
import { api, bindProfile, body, refreshSession, setToken } from "../api";
import type { Profile } from "../types";

export const useAuth = defineStore("auth", () => {
  const user = ref<Profile | null>(null);
  const initialized = ref(false);
  bindProfile((p) => {
    user.value = p;
  });
  const can = (permission: string) =>
    user.value?.permissions.includes(permission) ?? false;
  const canUnrestricted = (permission: string) =>
    user.value?.unrestricted_permissions?.includes(permission) ?? false;
  const scopes = computed(() => [
    ...new Set(user.value?.roles.map((r) => r.scope_label) || []),
  ]);
  async function init() {
    if (!initialized.value) {
      await refreshSession();
      initialized.value = true;
    }
  }
  async function login(username: string, password: string) {
    const data = await api<{ access_token: string; user: Profile }>(
      "/auth/login",
      body("POST", { username, password }),
    );
    setToken(data.access_token);
    user.value = data.user;
    initialized.value = true;
  }
  async function reload() {
    user.value = await api<Profile>("/auth/me");
  }
  async function logout() {
    await api("/auth/logout", { method: "POST" });
    setToken("");
    user.value = null;
  }
  return {
    user,
    initialized,
    scopes,
    can,
    canUnrestricted,
    init,
    login,
    reload,
    logout,
  };
});

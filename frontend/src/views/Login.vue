<script setup lang="ts">
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useAuth } from "../stores/auth";
import AppIcon from "../components/AppIcon.vue";
import { landingPath, safeRedirect } from "../navigation";
const auth = useAuth(),
  router = useRouter(),
  route = useRoute();
const form = ref({ username: "", password: "" }),
  loading = ref(false),
  error = ref("");
const showDemo =
  import.meta.env.DEV || import.meta.env.VITE_SHOW_DEMO === "true";
const online = import.meta.env.VITE_PUBLIC_DEMO === "true";
const demos = [
  { name: "超级管理员", username: "admin", note: "全部接口与数据" },
  { name: "业务负责人", username: "manager", note: "本部门及下级" },
  { name: "业务专员", username: "staff", note: "仅本人客户" },
  { name: "审计观察员", username: "auditor", note: "全部数据，只读" },
];
function choose(username: string) {
  form.value = { username, password: "Sentinel@2026" };
  error.value = "";
}
async function submit() {
  if (!form.value.username || !form.value.password) {
    error.value = "请输入账号和密码";
    return;
  }
  loading.value = true;
  error.value = "";
  try {
    await auth.login(form.value.username, form.value.password);
    await router.replace(
      safeRedirect(route.query.redirect, landingPath(auth.user!.permissions)),
    );
  } catch (e) {
    error.value = e instanceof Error ? e.message : "登录失败";
  } finally {
    loading.value = false;
  }
}
</script>
<template>
  <div class="login-page">
    <section class="login-story">
      <div class="login-brand">
        <img src="/favicon.svg" alt="" width="38" height="38" /><span
          >sentinel</span
        >
      </div>
      <div class="login-story-content">
        <span class="login-kicker">BUILT ON TRUST.</span>
        <h1>协作自由，<br />权限有界。</h1>
        <p>
          将每一次访问，交给清晰的规则。<br />让团队在恰当的权限内，高效向前。
        </p>
        <div class="trust-visual" aria-hidden="true">
          <div class="orbit orbit-one"></div>
          <div class="orbit orbit-two"></div>
          <div class="trust-core">
            <svg viewBox="0 0 32 36">
              <path d="M16 3 28 8v11c0 7-12 14-12 14S4 26 4 19V8Z" />
              <path d="m10 17 4 4 8-9" />
            </svg>
          </div>
          <span class="orbit-label label-one"
            ><AppIcon name="key" />接口授权</span
          ><span class="orbit-label label-two"
            ><AppIcon name="folder" />数据边界</span
          ><span class="orbit-label label-three"
            ><AppIcon name="audit" />操作留痕</span
          >
        </div>
      </div>
      <div class="login-story-footer">
        企业权限平台<span>IDENTITY · ACCESS · CONTROL</span>
      </div>
    </section>
    <section class="login-form-side">
      <div class="login-form-wrap">
        <div class="eyebrow">WELCOME TO SENTINEL</div>
        <h2>登录管理控制台</h2>
        <p class="muted">
          {{
            online
              ? "选择下方演示身份，再点击登录，即可体验完整权限工作台。"
              : "使用你的企业账号，进入安全的工作空间。"
          }}
        </p>
        <el-form
          label-position="top"
          class="login-form"
          @submit.prevent="submit"
          ><el-form-item label="账号"
            ><el-input
              v-model="form.username"
              size="large"
              placeholder="请输入账号"
              autocomplete="username"
              name="username"
              :spellcheck="false"
              maxlength="60"
              :disabled="loading"
              ><template #prefix
                ><AppIcon name="user" /></template></el-input></el-form-item
          ><el-form-item label="密码"
            ><el-input
              v-model="form.password"
              size="large"
              type="password"
              show-password
              placeholder="请输入登录密码"
              autocomplete="current-password"
              name="password"
              :disabled="loading"
              ><template #prefix><AppIcon name="lock" /></template></el-input
          ></el-form-item>
          <div v-if="error" role="alert" class="inline-error">{{ error }}</div>
          <el-button
            native-type="submit"
            type="primary"
            size="large"
            :loading="loading"
            class="login-submit"
            >登录工作空间</el-button
          ></el-form
        >
        <div v-if="showDemo" class="demo-accounts">
          <div class="divider-label">
            {{ online ? "在线演示 · 选择体验身份" : "开发环境 · 选择演示身份" }}
          </div>
          <div class="demo-grid">
            <button
              v-for="d in demos"
              :key="d.username"
              :class="{ chosen: form.username === d.username }"
              @click="choose(d.username)"
            >
              <strong>{{ d.name }}</strong><span>{{ d.note }}</span>
            </button>
          </div>
          <p class="demo-help">
            {{
              online
                ? "演示账号已自动填入密码。数据均为虚构样例，操作只影响你的独立空间。"
                : "内置账号仅用于本地演示，数据均为虚构样例。"
            }}
          </p>
        </div>
        <div class="login-security">
          <AppIcon name="lock" :size="14" />你的每一次操作，都将被安全记录
        </div>
      </div>
      <span class="login-copyright">Sentinel Console · v1.5.0</span>
    </section>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
const online = import.meta.env.VITE_PUBLIC_DEMO === "true";
const resetting = ref(false),
  error = ref("");
async function restart() {
  if (
    !window.confirm(
      "重新开始会清空当前浏览器的演示修改，恢复样例账号和数据。是否继续？",
    )
  )
    return;
  resetting.value = true;
  error.value = "";
  try {
    const response = await fetch("/demo/reset", {
      method: "POST",
      credentials: "include",
    });
    if (!response.ok) throw new Error();
    window.location.assign("/login");
  } catch {
    error.value = "重置未成功，请稍后重试";
    resetting.value = false;
  }
}
</script>
<template>
  <aside v-if="online" class="public-demo-notice" aria-label="在线演示说明">
    <span>在线演示 · 合成数据 · 每位访客独立空间 · 数据 24 小时重置</span>
    <button type="button" :disabled="resetting" @click="restart">
      {{ resetting ? "正在重置…" : "重新开始演示" }}
    </button>
    <span v-if="error" role="alert">{{ error }}</span>
  </aside>
</template>
<style>
body:has(.public-demo-notice) {
  padding-bottom: 44px;
}
.public-demo-notice {
  position: fixed;
  inset: auto 0 0;
  z-index: 900;
  min-height: 40px;
  padding: 8px 20px;
  display: flex;
  gap: 8px 20px;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  font-size: 12px;
  color: #45556b;
  background: #eef3f9;
  border-top: 1px solid #d8e2ee;
}
.public-demo-notice button {
  cursor: pointer;
  font: inherit;
  color: #245db5;
  border: 0;
  background: transparent;
  padding: 4px;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.public-demo-notice button:focus-visible {
  outline: 2px solid #245db5;
  outline-offset: 3px;
}
@media (max-width: 700px) {
  body:has(.public-demo-notice) {
    padding-bottom: 76px;
  }
  .public-demo-notice {
    padding: 7px 12px;
    gap: 2px 12px;
  }
}
</style>

<script setup lang="ts">
import AppIcon from "../components/AppIcon.vue";
import { computed } from "vue";
import { useRoute } from "vue-router";
import { useAuth } from "../stores/auth";
import { landingPath } from "../navigation";
const auth = useAuth(),
  route = useRoute();
const requiredPermission = computed(() =>
  typeof route.query.permission === "string" ? route.query.permission : "",
);
const requestedTitle = computed(() =>
  typeof route.query.title === "string" ? route.query.title : "此页面",
);
</script>
<template>
  <div class="forbidden-state">
    <span><AppIcon name="lock" :size="36" /></span>
    <div class="eyebrow">403 · ACCESS RESTRICTED</div>
    <h1>暂时无法访问{{ requestedTitle }}</h1>
    <p>
      当前角色：{{
        auth.user?.roles.map((role) => role.name).join("、") || "未分配"
      }}。<br />可以请企业管理员检查授权，或先返回你有权访问的页面。
    </p>
    <div v-if="requiredPermission" class="required-permission">
      所需权限 <code>{{ requiredPermission }}</code>
    </div>
    <div class="forbidden-actions">
      <router-link :to="landingPath(auth.user?.permissions || [])"
        ><el-button type="primary">返回可访问页面</el-button></router-link
      >
      <router-link to="/lab"><el-button>查看我的权限</el-button></router-link>
    </div>
  </div>
</template>

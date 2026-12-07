<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../api";
import type { Permission } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
const items = ref<Permission[]>([]),
  q = ref(""),
  group = ref(""),
  loading = ref(true),
  failed = ref(false);
const groups = computed(() => [...new Set(items.value.map((p) => p.group))]);
const filtered = computed(() =>
  items.value.filter(
    (p) =>
      (!group.value || p.group === group.value) &&
      `${p.name} ${p.code} ${p.path} ${p.method}`
        .toLowerCase()
        .includes(q.value.toLowerCase()),
  ),
);
async function load() {
  loading.value = true;
  failed.value = false;
  try {
    items.value = (await api<{ items: Permission[] }>("/permissions")).items;
  } catch {
    failed.value = true;
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>
<template>
  <PageHeading
    title="接口权限"
    description="一个权限标识，对应一个明确的接口操作。所有授权从这里开始。"
    eyebrow="API PERMISSION REGISTRY"
    ><span class="registry-count"
      >{{ items.length }} 项接口权限</span
    ></PageHeading
  >
  <div class="registry-banner">
    <div class="registry-icon"><AppIcon name="api" :size="24" /></div>
    <div>
      <strong>细到接口，精确到方法</strong>
      <p>
        GET 的查看权限，不会授予 POST 的创建或 DELETE
        的删除权限。权限目录随代码维护，由角色完成分配。
      </p>
    </div>
    <span class="subtle-tag">默认拒绝</span>
  </div>
  <section class="panel table-panel">
    <div class="filter-bar">
      <el-input
        v-model="q"
        placeholder="搜索名称、标识或接口路径"
        clearable
        class="search-input wide"
        aria-label="搜索接口权限"
        ><template #prefix
          ><AppIcon name="search" :size="16" /></template></el-input
      ><el-select
        v-model="group"
        placeholder="全部模块"
        clearable
        aria-label="接口所属模块"
        ><el-option
          v-for="g in groups"
          :key="g"
          :label="g"
          :value="g" /></el-select
      ><span class="filter-result">匹配 {{ filtered.length }} 项</span>
    </div>
    <div v-if="failed" class="error-state">
      <p>权限目录加载失败</p>
      <el-button @click="load">重试</el-button>
    </div>
    <el-table
      v-else
      v-loading="loading"
      :data="filtered"
      empty-text="没有匹配的接口权限"
      ><el-table-column
        prop="name"
        label="权限名称"
        min-width="170"
      /><el-table-column prop="code" label="权限标识" min-width="200"
        ><template #default="{ row }"
          ><code class="code-chip">{{ row.code }}</code></template
        ></el-table-column
      ><el-table-column
        prop="group"
        label="所属模块"
        width="120"
      /><el-table-column prop="method" label="请求方法" width="110"
        ><template #default="{ row }"
          ><span class="method-label" :class="row.method.toLowerCase()">{{
            row.method
          }}</span></template
        ></el-table-column
      ><el-table-column prop="path" label="接口路径" min-width="230"
        ><template #default="{ row }"
          ><code>{{ row.path }}</code></template
        ></el-table-column
      ></el-table
    >
    <div class="registry-foot">
      <AppIcon name="lock" :size="14" /><span
        >前端控制可见性，服务端独立执行 Casbin
        鉴权。接口目录不支持从浏览器修改。</span
      >
    </div>
  </section>
</template>

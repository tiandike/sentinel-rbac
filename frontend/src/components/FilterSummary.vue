<script setup lang="ts">
defineProps<{
  filters: string[];
  pending: boolean;
  loading: boolean;
  failed: boolean;
}>();
defineEmits<{ apply: []; clear: [] }>();
</script>
<template>
  <div
    v-if="filters.length || pending"
    class="filter-summary"
    :class="{ pending }"
  >
    <div class="applied-filters">
      <span class="filter-summary-label">{{
        failed ? "上次查询条件" : "当前结果"
      }}</span>
      <span v-if="!filters.length" class="filter-summary-all"
        >全部可见数据</span
      >
      <span
        v-for="filter in filters"
        :key="filter"
        class="applied-filter"
        :title="filter"
        >{{ filter }}</span
      >
      <el-button
        v-if="filters.length"
        text
        :disabled="loading"
        @click="$emit('clear')"
        >清除筛选</el-button
      >
    </div>
    <div v-if="pending" class="pending-filters" role="status">
      <span>筛选已调整，查询后更新结果</span>
      <el-button link type="primary" :disabled="loading" @click="$emit('apply')"
        >应用查询</el-button
      >
    </div>
  </div>
</template>

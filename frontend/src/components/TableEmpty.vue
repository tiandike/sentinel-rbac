<script setup lang="ts">
import AppIcon from "./AppIcon.vue";
defineProps<{ filtered: boolean; loading: boolean; noun: string }>();
defineEmits<{ clear: [] }>();
</script>
<template>
  <div class="table-empty" role="status">
    <span class="table-empty-icon"
      ><AppIcon :name="filtered ? 'search' : 'folder'" :size="25"
    /></span>
    <strong>{{
      loading ? "正在加载…" : filtered ? `没有匹配的${noun}` : `暂无可见${noun}`
    }}</strong>
    <template v-if="!loading">
      <p>
        {{
          filtered
            ? "可以调整关键词或清除筛选，再查看授权范围内的数据。"
            : "当前授权范围内还没有记录，刷新后可重新检查。"
        }}
      </p>
      <el-button v-if="filtered" plain @click="$emit('clear')"
        >清除筛选</el-button
      >
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from "vue";
import type { ReviewRow } from "../changeReview";
import AppIcon from "./AppIcon.vue";
const open = defineModel<boolean>({ default: false });
const props = defineProps<{
  title: string;
  subject: string;
  rows: ReviewRow[];
  warnings: string[];
  saving: boolean;
  members?: number;
  enabledMembers?: number;
}>();
defineEmits<{ confirm: [] }>();
const acknowledged = ref(false);
watch(open, () => (acknowledged.value = false));
function beforeClose(done: () => void) {
  if (!props.saving) done();
}
</script>
<template>
  <el-dialog
    v-model="open"
    :title="title"
    width="680px"
    :close-on-click-modal="false"
    :show-close="!saving"
    :before-close="beforeClose"
    append-to-body
  >
    <div class="review-subject">
      <span class="review-subject-icon"
        ><AppIcon name="shield" :size="23"
      /></span>
      <div>
        <strong>{{ subject }}</strong>
        <p v-if="members !== undefined">
          该角色已分配给 {{ members }} 位成员，其中
          {{
            enabledMembers ?? members
          }}
          位账号正常；实际权限还会与其他角色共同计算。
        </p>
        <p v-else>请核对即将提交的配置，确认后才会写入服务器。</p>
      </div>
    </div>
    <div class="change-review-table" role="table" aria-label="配置变更明细">
      <div class="change-review-head" role="row">
        <span role="columnheader">配置项</span
        ><span role="columnheader">当前配置</span
        ><span role="columnheader">提交后</span>
      </div>
      <div
        v-for="(row, index) in rows"
        :key="`${row.label}-${index}`"
        class="change-review-row"
        role="row"
      >
        <strong role="cell">{{ row.label }}</strong
        ><span role="cell">{{ row.before }}</span
        ><span class="review-next" role="cell">{{ row.after }}</span>
      </div>
    </div>
    <div v-if="warnings.length" class="review-impact" role="status">
      <AppIcon name="lock" :size="17" />
      <div>
        <strong>变更影响</strong>
        <p v-for="warning in warnings" :key="warning">{{ warning }}</p>
      </div>
    </div>
    <el-checkbox
      v-if="warnings.length"
      v-model="acknowledged"
      :disabled="saving"
      class="review-ack"
      >我已核对以上变更及影响范围</el-checkbox
    >
    <template #footer
      ><el-button :disabled="saving" @click="open = false">返回编辑</el-button
      ><el-button
        type="primary"
        :loading="saving"
        :disabled="!rows.length || (warnings.length > 0 && !acknowledged)"
        @click="$emit('confirm')"
        >确认并保存</el-button
      ></template
    >
  </el-dialog>
</template>

<script setup lang="ts">
import { useListFilters } from "../composables/useListFilters";
import { computed, onMounted, ref } from "vue";
import { ElMessage } from "element-plus";
import { usePaged } from "../composables/usePaged";
import type { Audit } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
import FilterSummary from "../components/FilterSummary.vue";
import TableEmpty from "../components/TableEmpty.vue";
import { auditOutcome, formatApiDate } from "../listState";
const { q, result, hours } = useListFilters({
  q: "",
  result: "",
  hours: undefined as number | undefined,
});
const detail = ref<Audit | null>(null);
const {
  items,
  total,
  page,
  pageSize,
  loading,
  failed,
  load,
  appliedFilters,
  pendingFilters,
  hasFilters,
  range,
} = usePaged<Audit>("/audit-logs", () => ({
  q: q.value,
  result: result.value,
  hours: hours.value,
}));
const time = formatApiDate;
const activeFilterLabels = computed(() =>
  [
    appliedFilters.value.q ? `关键词：${appliedFilters.value.q}` : "",
    appliedFilters.value.result
      ? appliedFilters.value.result === "allowed"
        ? "结果：已通过"
        : appliedFilters.value.result === "error"
          ? "结果：服务异常"
          : "结果：受限 / 失败"
      : "",
    appliedFilters.value.hours
      ? `时间：最近 ${appliedFilters.value.hours} 小时`
      : "",
  ].filter(Boolean),
);
function reset() {
  q.value = "";
  result.value = "";
  hours.value = undefined;
  void load(true);
}
function traceRequest() {
  if (!detail.value) return;
  q.value = detail.value.request_id;
  result.value = "";
  detail.value = null;
  void load(true);
}
async function copy(value: string) {
  try {
    await navigator.clipboard.writeText(value);
    ElMessage.success("请求编号已复制");
  } catch {
    ElMessage.warning("当前环境不支持复制，请在详情中选择请求编号");
  }
}
onMounted(() => load());
</script>
<template>
  <PageHeading
    title="审计日志"
    description="每一次访问都有迹可循，让授权结果与操作责任清晰可查。"
    eyebrow="SECURITY AUDIT"
    ><el-button :loading="loading" @click="load()"
      ><AppIcon name="refresh" :size="16" />刷新记录</el-button
    ></PageHeading
  >
  <div class="scope-notice">
    <AppIcon name="audit" :size="16" /><span>仅展示当前企业的访问记录</span
    ><span class="notice-divider"></span
    ><span>敏感请求体、密码与令牌不进入日志</span>
  </div>
  <section class="panel table-panel">
    <form class="filter-bar" @submit.prevent="load(true)">
      <el-input
        v-model="q"
        class="search-input wide"
        placeholder="搜索操作人、路径或请求编号"
        aria-label="搜索审计记录"
        maxlength="100"
        autocomplete="off"
        clearable
        @clear="load(true)"
        ><template #prefix
          ><AppIcon name="search" :size="16" /></template></el-input
      ><el-select
        v-model="result"
        clearable
        placeholder="全部结果"
        aria-label="审计结果"
        @change="load(true)"
        ><el-option label="已通过" value="allowed" /><el-option
          label="已拦截 / 失败"
          value="denied" /><el-option
          label="服务异常（5xx）"
          value="error" /></el-select
      ><el-select
        v-model="hours"
        clearable
        placeholder="全部时间"
        aria-label="审计时间范围"
        @change="load(true)"
        ><el-option label="最近 24 小时" :value="24" /><el-option
          label="最近 7 天"
          :value="168" /></el-select
      ><el-button type="primary" plain native-type="submit">查询</el-button
      ><el-button text @click="reset">重置</el-button>
    </form>
    <FilterSummary
      :filters="activeFilterLabels"
      :pending="pendingFilters"
      :loading="loading"
      :failed="failed"
      @apply="load(true)"
      @clear="reset"
    />
    <div class="table-caption">
      <strong>访问记录</strong
      ><span role="status">{{
        loading ? "正在更新…" : failed ? "暂时无法更新" : `共 ${total} 条`
      }}</span
      ><span class="caption-note">按发生时间倒序排列</span>
    </div>
    <div v-if="failed" class="error-state">
      <p>审计记录加载失败</p>
      <el-button @click="load()">重试</el-button>
    </div>
    <el-table
      v-else
      v-loading="loading"
      :data="items"
      empty-text="暂无符合条件的访问记录"
      @row-click="(row: Audit) => (detail = row)"
      ><template #empty
        ><TableEmpty
          noun="访问记录"
          :filtered="hasFilters"
          :loading="loading"
          @clear="reset" /></template
      ><el-table-column
        prop="actor_name"
        label="操作人"
        width="115"
      /><el-table-column label="操作接口" min-width="280" show-overflow-tooltip
        ><template #default="{ row }"
          ><span class="method-label" :class="row.method.toLowerCase()">{{
            row.method
          }}</span
          ><code>{{ row.path }}</code></template
        ></el-table-column
      ><el-table-column label="结果" width="150"
        ><template #default="{ row }"
          ><span class="status-badge" :class="auditOutcome(row.status).tone"
            >{{ row.status }} {{ auditOutcome(row.status).label }}</span
          ></template
        ></el-table-column
      ><el-table-column label="耗时" width="85"
        ><template #default="{ row }"
          >{{ row.duration_ms }}<small class="unit">ms</small></template
        ></el-table-column
      ><el-table-column label="发生时间" min-width="190" show-overflow-tooltip
        ><template #default="{ row }">{{
          time(row.created_at)
        }}</template></el-table-column
      ><el-table-column label="操作" width="75" fixed="right"
        ><template #default="{ row }"
          ><el-button
            link
            type="primary"
            :aria-label="`查看 ${row.actor_name} 的 ${row.method} 请求详情`"
            @click.stop="detail = row as Audit"
            >详情</el-button
          ></template
        ></el-table-column
      ></el-table
    >
    <div class="pagination-bar">
      <span role="status">{{
        loading ? "正在更新列表…" : failed ? "请重试以获取最新结果" : range
      }}</span><el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="prev, pager, next, sizes"
        :disabled="loading || failed"
        @current-change="load()"
        @size-change="load(true)"
      />
    </div>
  </section>
  <el-drawer
    :model-value="!!detail"
    title="访问记录详情"
    size="510px"
    @close="detail = null"
    ><template v-if="detail"
      ><div
        class="audit-detail-status"
        :class="auditOutcome(detail.status).tone"
      >
        <AppIcon :name="auditOutcome(detail.status).icon" :size="26" />
        <div>
          <h2>{{ auditOutcome(detail.status).title }}</h2>
          <span>HTTP {{ detail.status }}</span>
        </div>
      </div>
      <div class="audit-endpoint">
        <span class="method-label" :class="detail.method.toLowerCase()">{{
          detail.method
        }}</span><code>{{ detail.path }}</code>
      </div>
      <h3 class="detail-section-heading">请求上下文</h3>
      <el-descriptions :column="1" border
        ><el-descriptions-item label="操作人">{{
          detail.actor_name
        }}</el-descriptions-item
        ><el-descriptions-item label="请求方法">{{
          detail.method
        }}</el-descriptions-item
        ><el-descriptions-item label="接口路径"
          ><code>{{ detail.path }}</code></el-descriptions-item
        ><el-descriptions-item label="权限标识">{{
          detail.permission || "认证 / 诊断接口"
        }}</el-descriptions-item
        ><el-descriptions-item label="来源地址">{{
          detail.ip
        }}</el-descriptions-item
        ><el-descriptions-item label="响应耗时"
          >{{ detail.duration_ms }} ms</el-descriptions-item
        ><el-descriptions-item label="发生时间">{{
          time(detail.created_at)
        }}</el-descriptions-item></el-descriptions
      >
      <h3 class="form-section-title">请求编号</h3>
      <div class="request-id">
        <code>{{ detail.request_id }}</code><el-button
          text
          type="primary"
          @click="copy(detail.request_id)"
          >复制</el-button
        >
      </div>
      <p class="form-help">可通过相同编号在后端结构化日志中定位本次请求。</p>
      <el-button class="trace-request" plain @click="traceRequest"
        ><AppIcon name="search" :size="15" />按此请求编号筛选</el-button
      ></template
    ></el-drawer
  >
</template>

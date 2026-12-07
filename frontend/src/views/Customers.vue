<script setup lang="ts">
import { useListFilters } from "../composables/useListFilters";
import type { FormInstance, FormRules } from "element-plus";
import { useEditorGuard } from "../composables/useEditorGuard";
import {
  nameRules,
  validateForm,
  selectionRule,
} from "../composables/formValidation";
import { computed, nextTick, onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { ApiError, api, body, query } from "../api";
import { useAuth } from "../stores/auth";
import { usePaged } from "../composables/usePaged";
import type { Customer, Department, User, Page } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
import FilterSummary from "../components/FilterSummary.vue";
import TableEmpty from "../components/TableEmpty.vue";
import { useLatestRequest } from "../composables/useLatestRequest";
import { useReferenceOptions } from "../composables/useReferenceOptions";
const {
  q,
  status,
  department_id: departmentId,
} = useListFilters({
  q: "",
  status: "",
  department_id: undefined as number | undefined,
});
const auth = useAuth();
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
  hasLoaded,
  range,
} = usePaged<Customer>("/customers", () => ({
  q: q.value,
  status: status.value,
  department_id: departmentId.value,
}));
const dialog = ref(false),
  saving = ref(false),
  exporting = ref(false),
  editing = ref<Customer | null>(null);
const departmentOptions = useReferenceOptions<Pick<Department, "id" | "name">>(
  auth.can,
  "departments.read",
  async (signal) =>
    (await api<{ items: Department[] }>("/departments", { signal })).items,
  () =>
    auth.user
      ? [
          { id: auth.user!.department_id, name: auth.user!.department_name },
          ...(editing.value
            ? [
                {
                  id: editing.value.department_id,
                  name: editing.value.department_name,
                },
              ]
            : []),
        ]
      : [],
);
const userOptions = useReferenceOptions<
  Pick<User, "id" | "name" | "department_id" | "enabled">
>(
  auth.can,
  "users.read",
  async (signal) =>
    (await api<Page<User>>("/users?page_size=100", { signal })).items,
  () =>
    auth.user
      ? [
          {
            id: auth.user!.id,
            name: auth.user!.name,
            department_id: auth.user!.department_id,
            enabled: true,
          },
          ...(editing.value
            ? [
                {
                  id: editing.value.owner_id,
                  name: editing.value.owner_name,
                  department_id: editing.value.department_id,
                  enabled: true,
                },
              ]
            : []),
        ]
      : [],
);
const { items: departments, ready: departmentsReady } = departmentOptions;
const { items: users, ready: usersReady } = userOptions;
const optionFailed = computed(
  () => departmentOptions.failed.value || userOptions.failed.value,
);
async function loadOptions() {
  await Promise.allSettled([departmentOptions.load(), userOptions.load()]);
}
const detailTarget = ref<Customer | null>(null);
const {
  result: detail,
  loading: detailLoading,
  execute: fetchDetail,
  reset: resetDetail,
} = useLatestRequest<Customer>();
const activeFilterLabels = computed(() =>
  [
    appliedFilters.value.q ? `关键词：${appliedFilters.value.q}` : "",
    appliedFilters.value.department_id
      ? `部门：${departments.value.find((d) => d.id === appliedFilters.value.department_id)?.name || appliedFilters.value.department_id}`
      : "",
    appliedFilters.value.status
      ? `状态：${statusLabels[String(appliedFilters.value.status)] || appliedFilters.value.status}`
      : "",
  ].filter(Boolean),
);
const emptyForm = () => ({
  name: "",
  industry: "",
  contact: "",
  status: "prospect",
  department_id: auth.user!.department_id,
  owner_id: auth.user!.id,
});
const form = ref(emptyForm());
const conflict = ref(false);
const ownerOptions = computed(() =>
  users.value.filter(
    (u) =>
      u.department_id === form.value.department_id &&
      (u.enabled || u.id === form.value.owner_id),
  ),
);
const statusLabels: Record<string, string> = {
  active: "合作中",
  prospect: "洽谈中",
  archived: "已归档",
};
onMounted(() => {
  void load();
  void loadOptions();
});
function open(row?: Customer) {
  conflict.value = false;
  editing.value = row || null;
  form.value = row
    ? {
        name: row.name,
        industry: row.industry,
        contact: row.contact,
        status: row.status,
        department_id: row.department_id,
        owner_id: row.owner_id,
      }
    : emptyForm();
  dialog.value = true;
}
function deptChanged() {
  if (!ownerOptions.value.some((u) => u.id === form.value.owner_id))
    form.value.owner_id = ownerOptions.value[0]?.id || 0;
}
const formRef = ref<FormInstance>();
const formRules: FormRules = {
  name: nameRules("客户名称", 100),
  industry: nameRules("所属行业", 60),
  department_id: selectionRule("所属部门"),
  owner_id: selectionRule("有效负责人"),
};
const { beforeClose, closeEditor, markClean } = useEditorGuard(
  dialog,
  form,
  saving,
);
async function reloadLatest() {
  if (!editing.value || saving.value) return;
  try {
    await ElMessageBox.confirm(
      "载入后将以服务器最新资料替换当前草稿，请先保留需要的修改。",
      "载入最新客户资料？",
      {
        confirmButtonText: "载入最新",
        cancelButtonText: "保留草稿",
        type: "warning",
      },
    );
  } catch {
    return;
  }
  saving.value = true;
  try {
    const latest = await api<Customer>(`/customers/${editing.value.id}`);
    open(latest);
    markClean();
    await load();
    await nextTick();
    formRef.value?.clearValidate();
    ElMessage.success("已载入最新资料，可以重新编辑");
  } catch {
    /* Keep the draft if the record is gone or permission changed. */
  } finally {
    saving.value = false;
  }
}
async function save() {
  if (saving.value || !(await validateForm(formRef.value))) return;
  saving.value = true;
  try {
    await api(
      editing.value ? `/customers/${editing.value.id}` : "/customers",
      body(editing.value ? "PATCH" : "POST", {
        ...form.value,
        ...(editing.value ? { revision: editing.value.revision } : {}),
      }),
    );
    dialog.value = false;
    ElMessage.success(editing.value ? "客户资料已更新" : "客户已创建");
    await load();
  } catch (error) {
    if (error instanceof ApiError && error.code === "STALE_REVISION")
      conflict.value = true;
  } finally {
    saving.value = false;
  }
}
async function showDetail(row: Customer) {
  detailTarget.value = row;
  await fetchDetail((signal) =>
    api<Customer>(`/customers/${row.id}`, { signal }),
  );
}
function closeDetail() {
  detailTarget.value = null;
  resetDetail();
}
async function remove(row: Customer) {
  try {
    await ElMessageBox.confirm(
      `删除“${row.name}”后无法恢复，是否继续？`,
      "删除客户",
      {
        type: "warning",
        confirmButtonText: "确认删除",
        cancelButtonText: "取消",
      },
    );
    await api(`/customers/${row.id}?revision=${row.revision}`, {
      method: "DELETE",
    });
    ElMessage.success("客户已删除");
    await load();
  } catch {
    /* cancellation or API error */
  }
}
async function exportRows() {
  exporting.value = true;
  try {
    const blob = await api<Blob>(
      "/customers/export" + query(appliedFilters.value),
    );
    const href = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = href;
    a.download = "客户台账.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
    ElMessage.success("已导出当前筛选与权限范围内的客户");
  } catch {
    /* API displays error */
  } finally {
    exporting.value = false;
  }
}
function reset() {
  q.value = "";
  status.value = "";
  departmentId.value = undefined;
  void load(true);
}
</script>
<template>
  <PageHeading
    title="客户台账"
    description="在授权的数据范围内，维护每一份客户关系。"
    eyebrow="BUSINESS DATA"
    ><el-button
      v-if="auth.can('customers.export')"
      :loading="exporting"
      :disabled="loading || failed || pendingFilters || !hasLoaded"
      :title="
        pendingFilters
          ? '请先查询，再导出相同筛选条件的数据'
          : '导出当前查询条件下的全部授权记录'
      "
      @click="exportRows"
      ><AppIcon name="download" />导出数据</el-button
    ><el-button
      v-if="auth.can('customers.create')"
      type="primary"
      @click="open()"
      ><AppIcon name="plus" />新建客户</el-button
    ></PageHeading
  >
  <div class="scope-notice">
    <AppIcon name="lock" :size="16" /><span
      >当前数据范围：<strong>{{ auth.scopes.join("、") }}</strong></span
    ><span class="notice-divider"></span
    ><span>筛选、详情、修改与导出均由服务端校验</span
    ><router-link to="/lab">验证我的权限</router-link>
  </div>
  <section class="panel table-panel">
    <form class="filter-bar" @submit.prevent="load(true)">
      <el-input
        v-model="q"
        placeholder="搜索客户名称"
        clearable
        aria-label="搜索客户名称"
        maxlength="100"
        autocomplete="off"
        class="search-input"
        @clear="load(true)"
        ><template #prefix
          ><AppIcon name="search" :size="16" /></template></el-input
      ><el-select
        v-model="departmentId"
        placeholder="全部部门"
        clearable
        aria-label="所属部门"
        :disabled="!departmentsReady"
        @change="load(true)"
        ><el-option
          v-for="d in departments"
          :key="d.id"
          :label="d.name"
          :value="d.id" /></el-select
      ><el-select
        v-model="status"
        placeholder="全部状态"
        clearable
        aria-label="客户状态"
        @change="load(true)"
        ><el-option
          v-for="(label, value) in statusLabels"
          :key="value"
          :label="label"
          :value="value" /></el-select
      ><el-button native-type="submit" type="primary" plain>查询</el-button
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
      <strong>客户列表</strong
      ><span role="status">{{
        loading ? "正在更新…" : failed ? "暂时无法更新" : `共 ${total} 家`
      }}</span
      ><el-button text aria-label="刷新客户列表" @click="load()"
        ><AppIcon name="refresh" :size="16"
      /></el-button>
    </div>
    <div v-if="failed" class="error-state">
      <p>客户列表加载失败</p>
      <el-button @click="load()">重试</el-button>
    </div>
    <el-table
      v-else
      v-loading="loading"
      :data="items"
      empty-text="当前权限和筛选范围内暂无客户"
      ><template #empty
        ><TableEmpty
          noun="客户"
          :filtered="hasFilters"
          :loading="loading"
          @clear="reset" /></template
      ><el-table-column label="客户名称" prop="name" min-width="210"
        ><template #default="{ row }"
          ><div class="entity-cell">
            <span class="entity-avatar">{{ row.name.slice(0, 1) }}</span>
            <div>
              <button
                v-if="row.allowed_actions?.detail"
                class="row-name"
                :title="row.name"
                @click="showDetail(row as Customer)"
              >
                {{ row.name }}</button><strong v-else :title="row.name">{{
                row.name
              }}</strong
              ><small>CUS-{{ String(row.id).padStart(4, "0") }}</small>
            </div>
          </div></template
        ></el-table-column
      ><el-table-column
        label="行业"
        prop="industry"
        show-overflow-tooltip
        min-width="110"
      /><el-table-column
        label="联系人"
        prop="contact"
        show-overflow-tooltip
        min-width="115"
      /><el-table-column
        label="所属部门"
        prop="department_name"
        show-overflow-tooltip
        min-width="140"
      /><el-table-column
        label="负责人"
        prop="owner_name"
        show-overflow-tooltip
        min-width="90"
      /><el-table-column label="状态" width="100"
        ><template #default="{ row }"
          ><span
            class="status-badge"
            :class="
              row.status === 'active'
                ? 'success'
                : row.status === 'prospect'
                  ? 'warning'
                  : 'neutral'
            "
            >{{ statusLabels[row.status] }}</span
          ></template
        ></el-table-column
      ><el-table-column
        v-if="auth.can('customers.update') || auth.can('customers.delete')"
        label="操作"
        width="130"
        fixed="right"
        ><template #default="{ row }"
          ><el-button
            v-if="row.allowed_actions?.update"
            link
            type="primary"
            @click="open(row as Customer)"
            >编辑</el-button
          ><el-button
            v-if="row.allowed_actions?.delete"
            link
            type="danger"
            @click="remove(row as Customer)"
            >删除</el-button
          >
          <span
            v-if="!row.allowed_actions?.update && !row.allowed_actions?.delete"
            class="row-readonly"
            ><AppIcon name="lock" :size="13" />只读</span
          >
        </template></el-table-column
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
  <el-dialog
    v-model="dialog"
    :before-close="beforeClose"
    destroy-on-close
    :title="editing ? '编辑客户资料' : '新建客户'"
    width="560px"
    :close-on-click-modal="false"
    ><el-form
      ref="formRef"
      :model="form"
      :rules="formRules"
      :disabled="saving"
      label-position="top"
      @submit.prevent="save"
      ><div v-if="conflict" class="conflict-notice" role="alert">
        <AppIcon name="refresh" />
        <div>
          <strong>客户资料已更新，当前草稿仍保留</strong>
          <p>请载入最新资料后重新编辑，避免覆盖其他人的修改。</p>
        </div>
        <el-button
          v-if="auth.can('customers.detail')"
          :loading="saving"
          @click="reloadLatest"
          >载入最新</el-button
        ><span v-else>请保留草稿并刷新列表</span>
      </div>
      <el-form-item label="客户名称" prop="name" required
        ><el-input
          v-model="form.name"
          maxlength="100"
          placeholder="请输入客户名称"
      /></el-form-item>
      <div class="form-grid">
        <el-form-item label="所属行业" prop="industry" required
          ><el-input
            v-model="form.industry"
            maxlength="60"
            placeholder="例如：企业服务" /></el-form-item
        ><el-form-item label="联系人"
          ><el-input v-model="form.contact" maxlength="60" /></el-form-item
        ><el-form-item label="所属部门" prop="department_id" required
          ><el-select
            v-model="form.department_id"
            :disabled="!departmentsReady || !usersReady"
            @change="deptChanged"
            ><el-option
              v-for="d in departments"
              :key="d.id"
              :label="d.name"
              :value="d.id" /></el-select></el-form-item
        ><el-form-item label="负责人" prop="owner_id" required
          ><el-select
            v-model="form.owner_id"
            :disabled="!usersReady"
            placeholder="选择负责人"
            ><el-option
              v-for="u in ownerOptions"
              :key="u.id"
              :label="u.enabled ? u.name : `${u.name}（停用）`"
              :disabled="!u.enabled"
              :value="u.id" /></el-select
        ></el-form-item>
      </div>
      <p
        v-if="
          usersReady &&
          ownerOptions.some((u) => u.id === form.owner_id && !u.enabled)
        "
        class="reference-note"
        role="status"
      >
        原负责人已停用，请选择正常状态的负责人，完成客户交接后保存。
      </p>
      <el-form-item label="客户状态"
        ><el-radio-group v-model="form.status"
          ><el-radio-button
            v-for="(label, value) in statusLabels"
            :key="value"
            :value="value"
            >{{ label }}</el-radio-button
          ></el-radio-group
        ></el-form-item
      >
      <div
        v-if="!departmentsReady || !usersReady"
        class="reference-note"
        role="status"
      >
        <span>{{
          !auth.can("departments.read") || !auth.can("users.read")
            ? "当前身份不能调整客户归属，将保留当前部门和负责人；其他资料可继续编辑。"
            : "归属选项暂未加载完成，已保留当前部门和负责人；其他资料可继续编辑。"
        }}</span>
        <el-button v-if="optionFailed" text type="primary" @click="loadOptions"
          >重新加载选项</el-button
        >
      </div>
      <p class="form-help">
        <AppIcon
          name="lock"
          :size="14"
        />保存时会校验原记录和目标归属，防止跨范围转移。
      </p></el-form
    ><template #footer
      ><el-button :disabled="saving" @click="closeEditor">取消</el-button
      ><el-button type="primary" :loading="saving" @click="save"
        >保存客户</el-button
      ></template
    ></el-dialog
  ><el-drawer
    :model-value="!!detailTarget"
    title="客户详情"
    size="440px"
    @close="closeDetail"
    ><div
      v-if="detailLoading"
      class="detail-loading"
      role="status"
      aria-busy="true"
    >
      <AppIcon name="refresh" :size="24" /><strong>正在读取客户资料…</strong>
      <p>客户 #{{ detailTarget?.id }} · 正在核对访问权限</p>
    </div>
    <div v-else-if="!detail && detailTarget" class="error-state">
      <h3>暂时无法读取客户详情</h3>
      <p>记录可能已更新或访问权限已变更，请重试。</p>
      <el-button @click="showDetail(detailTarget)">重新读取</el-button>
    </div>
    <template v-else-if="detail"
      ><div class="detail-hero">
        <span class="entity-avatar large">{{ detail.name.slice(0, 1) }}</span>
        <h2>{{ detail.name }}</h2>
        <span
          class="status-badge"
          :class="detail.status === 'active' ? 'success' : 'neutral'"
          >{{ statusLabels[detail.status] }}</span
        >
      </div>
      <el-descriptions :column="1" border
        ><el-descriptions-item label="客户编号"
          >CUS-{{ String(detail.id).padStart(4, "0") }}</el-descriptions-item
        ><el-descriptions-item label="行业">{{
          detail.industry
        }}</el-descriptions-item
        ><el-descriptions-item label="联系人">{{
          detail.contact || "未填写"
        }}</el-descriptions-item
        ><el-descriptions-item label="所属部门">{{
          detail.department_name
        }}</el-descriptions-item
        ><el-descriptions-item label="负责人">{{
          detail.owner_name
        }}</el-descriptions-item
        ><el-descriptions-item label="数据版本"
          >v{{ detail.revision }}</el-descriptions-item
        ></el-descriptions
      >
      <p class="form-help">
        此详情已通过接口授权与记录级数据范围校验。
      </p></template
    ></el-drawer
  >
</template>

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
import { ApiError, api, body } from "../api";
import { useAuth } from "../stores/auth";
import { usePaged } from "../composables/usePaged";
import type { User, Department, Role, Page } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
import FilterSummary from "../components/FilterSummary.vue";
import TableEmpty from "../components/TableEmpty.vue";
import { useReferenceOptions } from "../composables/useReferenceOptions";
import ChangeReview from "../components/ChangeReview.vue";
import { userReview, type ReviewRow } from "../changeReview";
import { formatApiDate } from "../listState";
const {
  q,
  department_id: departmentId,
  role_id: roleId,
  enabled,
} = useListFilters({
  q: "",
  department_id: undefined as number | undefined,
  role_id: undefined as number | undefined,
  enabled: "",
});
const auth = useAuth();
const {
  items,
  pageData,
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
} = usePaged<User>("/users", () => ({
  q: q.value,
  department_id: departmentId.value,
  role_id: roleId.value,
  enabled: enabled.value,
}));
const summary = computed(() => pageData.value?.summary);
const detail = ref<User | null>(null),
  conflict = ref(false),
  reviewOpen = ref(false);
const reviewRows = ref<ReviewRow[]>([]),
  reviewWarnings = ref<string[]>([]);
const reviewSnapshot = ref<{
  id?: number;
  payload: Record<string, unknown>;
  name: string;
} | null>(null);
const activeFilterLabels = computed(() =>
  [
    appliedFilters.value.q ? `关键词：${appliedFilters.value.q}` : "",
    appliedFilters.value.department_id
      ? `部门：${departments.value.find((d) => d.id === appliedFilters.value.department_id)?.name || appliedFilters.value.department_id}`
      : "",
    appliedFilters.value.role_id
      ? `角色：${roles.value.find((role) => role.id === appliedFilters.value.role_id)?.name || appliedFilters.value.role_id}`
      : "",
    appliedFilters.value.enabled
      ? `状态：${appliedFilters.value.enabled === "true" ? "正常" : "停用"}`
      : "",
  ].filter(Boolean),
);
function reset() {
  q.value = "";
  departmentId.value = undefined;
  roleId.value = undefined;
  enabled.value = "";
  void load(true);
}
const dialog = ref(false),
  saving = ref(false),
  editing = ref<User | null>(null);
const departmentOptions = useReferenceOptions<Pick<Department, "id" | "name">>(
  auth.can,
  "departments.read",
  async (signal) =>
    (await api<{ items: Department[] }>("/departments", { signal })).items,
  () =>
    auth.user
      ? [
          { id: auth.user.department_id, name: auth.user.department_name },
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
const roleOptions = useReferenceOptions<Pick<Role, "id" | "name">>(
  auth.can,
  "roles.read",
  async (signal) => (await api<{ items: Role[] }>("/roles", { signal })).items,
  () => editing.value?.roles || [],
);
const { items: departments, ready: departmentsReady } = departmentOptions;
const { items: roles, ready: rolesReady } = roleOptions;
const optionFailed = computed(
  () => departmentOptions.failed.value || roleOptions.failed.value,
);
async function loadOptions() {
  await Promise.allSettled([departmentOptions.load(), roleOptions.load()]);
}
const form = ref({
  username: "",
  name: "",
  password: "",
  department_id: auth.user!.department_id,
  role_ids: [] as number[],
  enabled: true,
});
onMounted(() => {
  void load();
  void loadOptions();
});
function open(row?: User) {
  conflict.value = false;
  editing.value = row || null;
  form.value = row
    ? {
        username: row.username,
        name: row.name,
        password: "",
        department_id: row.department_id,
        role_ids: row.roles.map((r) => r.id),
        enabled: row.enabled,
      }
    : {
        username: "",
        name: "",
        password: "",
        department_id: auth.user!.department_id,
        role_ids: [],
        enabled: true,
      };
  dialog.value = true;
}
const formRef = ref<FormInstance>();
const formRules: FormRules = {
  name: nameRules("姓名", 60),
  username: [
    {
      required: true,
      pattern: /^[a-zA-Z0-9_.-]{3,60}$/,
      message: "账号需为 3–60 位英文、数字、下划线、点或短横线",
      trigger: "blur",
    },
  ],
  password: [
    {
      validator: (
        _rule: unknown,
        value: string,
        callback: (error?: Error) => void,
      ) =>
        callback(
          editing.value || value.length >= 10
            ? undefined
            : new Error("初始密码至少 10 位"),
        ),
      trigger: "blur",
    },
  ],
  department_id: selectionRule("所属部门"),
  role_ids: [
    {
      type: "array",
      required: true,
      min: 1,
      message: "请至少选择一个角色",
      trigger: "change",
    },
  ],
};
const { beforeClose, closeEditor, markClean } = useEditorGuard(
  dialog,
  form,
  saving,
  (value) =>
    JSON.stringify({
      ...value,
      role_ids: [...new Set(value.role_ids)].sort((a, b) => a - b),
    }),
);
async function reloadLatest() {
  if (!editing.value || saving.value) return;
  try {
    await ElMessageBox.confirm(
      "载入后将用服务器最新配置替换当前草稿，请先保留需要的修改。",
      "载入最新成员配置？",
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
    const response = await api<Page<User>>(
      `/users?user_id=${editing.value.id}&page_size=1`,
    );
    const latest = response.items.find((row) => row.id === editing.value!.id);
    if (!latest) {
      ElMessage.warning("该成员已不可见，当前草稿已保留");
      return;
    }
    open(latest);
    markClean();
    await nextTick();
    formRef.value?.clearValidate();
    await load();
    ElMessage.success("已载入最新成员配置");
  } catch {
    /* Keep the current draft. */
  } finally {
    saving.value = false;
  }
}
async function prepareReview() {
  if (saving.value || !(await validateForm(formRef.value))) return;
  const details = userReview(
    editing.value,
    form.value,
    (id) => departments.value.find((d) => d.id === id)?.name || `部门 #${id}`,
    (id) => roles.value.find((role) => role.id === id)?.name || `角色 #${id}`,
  );
  if (!details.rows.length) {
    ElMessage.info("没有需要保存的变更");
    return;
  }
  const payload = editing.value
    ? {
        name: form.value.name,
        department_id: form.value.department_id,
        role_ids: [...form.value.role_ids],
        enabled: form.value.enabled,
        revision: editing.value.revision,
      }
    : {
        username: form.value.username,
        name: form.value.name,
        password: form.value.password,
        department_id: form.value.department_id,
        role_ids: [...form.value.role_ids],
      };
  reviewSnapshot.value = {
    id: editing.value?.id,
    payload,
    name: form.value.name,
  };
  reviewRows.value = details.rows;
  reviewWarnings.value = details.warnings;
  reviewOpen.value = true;
}
async function save() {
  if (saving.value || !reviewSnapshot.value) return;
  const snapshot = reviewSnapshot.value;
  saving.value = true;
  try {
    await api(
      snapshot.id ? `/users/${snapshot.id}` : "/users",
      body(snapshot.id ? "PATCH" : "POST", snapshot.payload),
    );
    dialog.value = false;
    reviewOpen.value = false;
    reviewSnapshot.value = null;
    form.value.password = "";
    ElMessage.success(
      editing.value ? "用户已更新，原有登录会话已失效" : "用户已创建",
    );
    await load();
  } catch (error) {
    reviewOpen.value = false;
    if (error instanceof ApiError && error.code === "STALE_REVISION")
      conflict.value = true;
  } finally {
    saving.value = false;
  }
}
</script>
<template>
  <PageHeading
    title="用户管理"
    description="管理团队成员，为每一个人配置恰当的职责与权限。"
    eyebrow="IDENTITY MANAGEMENT"
    ><el-button
      v-if="auth.can('users.create')"
      :disabled="!rolesReady"
      :title="!rolesReady ? '角色选项未就绪，暂不能添加成员' : '添加团队成员'"
      type="primary"
      @click="open()"
      ><AppIcon name="plus" />添加成员</el-button
    ></PageHeading
  >
  <section class="panel table-panel">
    <form class="filter-bar" @submit.prevent="load(true)">
      <el-input
        v-model="q"
        placeholder="搜索姓名或账号"
        clearable
        aria-label="搜索姓名或账号"
        maxlength="60"
        autocomplete="off"
        class="search-input"
        @clear="load(true)"
        ><template #prefix
          ><AppIcon name="search" :size="16" /></template></el-input
      ><el-select
        v-model="departmentId"
        placeholder="全部部门"
        clearable
        aria-label="按部门筛选"
        :disabled="!departmentsReady"
        @change="load(true)"
        ><el-option
          v-for="d in departments"
          :key="d.id"
          :label="d.name"
          :value="d.id" /></el-select
      ><el-select
        v-model="roleId"
        placeholder="全部角色"
        clearable
        aria-label="按角色筛选"
        :disabled="!rolesReady"
        @change="load(true)"
        ><el-option
          v-for="role in roles"
          :key="role.id"
          :label="role.name"
          :value="role.id" /></el-select
      ><el-button native-type="submit" type="primary" plain>查询</el-button
      ><el-button text @click="reset">重置</el-button>
    </form>
    <div class="account-status-bar" role="group" aria-label="账号状态筛选">
      <div>
        <button
          type="button"
          :class="{ active: enabled === '' }"
          :aria-pressed="enabled === ''"
          :disabled="loading"
          @click="
            enabled = '';
            load(true);
          "
        >
          全部成员 <b>{{ summary?.all ?? "—" }}</b></button
        ><button
          type="button"
          :class="{ active: enabled === 'true' }"
          :aria-pressed="enabled === 'true'"
          :disabled="loading"
          @click="
            enabled = 'true';
            load(true);
          "
        >
          <span class="status-point"></span>正常
          <b>{{ summary?.enabled ?? "—" }}</b></button
        ><button
          type="button"
          :class="{ active: enabled === 'false' }"
          :aria-pressed="enabled === 'false'"
          :disabled="loading"
          @click="
            enabled = 'false';
            load(true);
          "
        >
          停用 <b>{{ summary?.disabled ?? "—" }}</b>
        </button>
      </div>
      <span>按当前关键词、部门与角色统计</span>
    </div>
    <FilterSummary
      :filters="activeFilterLabels"
      :pending="pendingFilters"
      :loading="loading"
      :failed="failed"
      @apply="load(true)"
      @clear="reset"
    />
    <div class="table-caption">
      <strong>团队成员</strong
      ><span role="status">{{
        loading ? "正在更新…" : failed ? "暂时无法更新" : `共 ${total} 人`
      }}</span
      ><span class="caption-note">账号状态或角色变更后，旧会话立即失效</span>
    </div>
    <div v-if="failed" class="error-state">
      <p>成员列表加载失败</p>
      <el-button @click="load()">重试</el-button>
    </div>
    <el-table
      v-else
      v-loading="loading"
      :data="items"
      empty-text="暂无符合条件的成员"
      ><template #empty
        ><TableEmpty
          noun="成员"
          :filtered="hasFilters"
          :loading="loading"
          @clear="reset" /></template
      ><el-table-column label="成员" min-width="190"
        ><template #default="{ row }"
          ><div class="entity-cell">
            <span class="person-avatar">{{ row.name.slice(-2) }}</span>
            <div>
              <button
                class="row-name"
                :title="row.name"
                @click="detail = row as User"
              >
                {{ row.name }}</button><span
                v-if="row.id === auth.user?.id"
                class="me-label"
                >我</span
              ><small>{{ row.username }}</small>
            </div>
          </div></template
        ></el-table-column
      ><el-table-column
        label="所属部门"
        prop="department_name"
        show-overflow-tooltip
        min-width="150"
      /><el-table-column label="分配角色" min-width="210"
        ><template #default="{ row }"
          ><span v-for="r in row.roles" :key="r.id" class="role-tag">{{
            r.name
          }}</span></template
        ></el-table-column
      ><el-table-column label="数据范围" min-width="150"
        ><template #default="{ row }">{{
          [
            ...new Set(
              row.roles.map((r: { scope_label: string }) => r.scope_label),
            ),
          ].join("、")
        }}</template></el-table-column
      ><el-table-column label="账号状态" width="110"
        ><template #default="{ row }"
          ><span
            class="status-badge"
            :class="row.enabled ? 'success' : 'neutral'"
            >{{ row.enabled ? "正常" : "已停用" }}</span
          ></template
        ></el-table-column
      ><el-table-column
        v-if="auth.can('users.update')"
        label="操作"
        width="100"
        fixed="right"
        ><template #default="{ row }"
          ><el-tooltip
            v-if="
              row.id === auth.user?.id ||
              row.roles.some((r: { code: string }) => r.code === 'super_admin')
            "
            content="系统保护账号，不能在此修改"
            ><span class="muted">受保护</span></el-tooltip
          ><el-button
            v-else-if="row.allowed_actions?.update"
            link
            type="primary"
            @click="open(row as User)"
            >编辑</el-button
          ><span v-else class="row-readonly">仅可查看</span></template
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
  <el-dialog
    v-model="dialog"
    :before-close="beforeClose"
    destroy-on-close
    :title="editing ? '编辑团队成员' : '添加团队成员'"
    width="540px"
    :close-on-click-modal="false"
    ><el-form
      ref="formRef"
      :model="form"
      :rules="formRules"
      :disabled="saving"
      label-position="top"
      @submit.prevent="prepareReview"
      ><div v-if="conflict" class="conflict-notice" role="alert">
        <AppIcon name="refresh" />
        <div>
          <strong>成员配置已更新，当前草稿仍保留</strong>
          <p>请载入最新版本后重新编辑，避免覆盖其他管理员的修改。</p>
        </div>
        <el-button :loading="saving" @click="reloadLatest">载入最新</el-button>
      </div>
      <div class="form-grid">
        <el-form-item label="姓名" prop="name" required
          ><el-input v-model="form.name" maxlength="60" /></el-form-item
        ><el-form-item label="登录账号" prop="username" required
          ><el-input
            v-model="form.username"
            :disabled="!!editing"
            maxlength="60"
            placeholder="英文、数字或下划线"
        /></el-form-item>
      </div>
      <el-form-item v-if="!editing" label="初始密码" prop="password" required
        ><el-input
          v-model="form.password"
          type="password"
          show-password
          placeholder="至少 10 位"
          autocomplete="new-password" /></el-form-item
      ><el-form-item label="所属部门" prop="department_id" required
        ><el-select v-model="form.department_id" :disabled="!departmentsReady"
          ><el-option
            v-for="d in departments"
            :key="d.id"
            :value="d.id"
            :label="d.name" /></el-select></el-form-item
      ><el-form-item label="分配角色" prop="role_ids" required
        ><el-select
          v-model="form.role_ids"
          :disabled="!rolesReady"
          multiple
          placeholder="可选择多个角色"
          ><el-option
            v-for="r in roles"
            :key="r.id"
            :label="r.name"
            :value="r.id" /></el-select></el-form-item
      ><el-form-item v-if="editing" label="账号状态"
        ><el-switch
          v-model="form.enabled"
          active-text="正常"
          inactive-text="停用"
      /></el-form-item>
      <div
        v-if="!departmentsReady || !rolesReady"
        class="reference-note"
        role="status"
      >
        <span>{{
          !auth.can("departments.read") || !auth.can("roles.read")
            ? "当前身份缺少完整配置选项权限，已保留原部门与角色；其他资料可继续编辑。"
            : "配置选项暂未加载完成，已保留原部门与角色；其他资料可继续编辑。"
        }}</span>
        <el-button v-if="optionFailed" text type="primary" @click="loadOptions"
          >重新加载选项</el-button
        >
      </div>
      <div class="form-help">
        角色决定接口权限与数据范围。修改后，该成员需要重新登录。
      </div></el-form
    ><template #footer
      ><el-button :disabled="saving" @click="closeEditor">取消</el-button
      ><el-button type="primary" :loading="saving" @click="prepareReview"
        >复核成员变更</el-button
      ></template
    ></el-dialog
  >
  <ChangeReview
    v-model="reviewOpen"
    :title="editing ? '复核成员变更' : '复核新增成员'"
    :subject="reviewSnapshot?.name || ''"
    :rows="reviewRows"
    :warnings="reviewWarnings"
    :saving="saving"
    @confirm="save"
  />
  <el-drawer
    :model-value="!!detail"
    title="成员资料"
    size="460px"
    @close="detail = null"
    ><template v-if="detail"
      ><div class="member-profile">
        <span class="person-avatar">{{ detail.name.slice(-2) }}</span>
        <div>
          <h2>{{ detail.name }}</h2>
          <p>{{ detail.username }} · {{ detail.department_name }}</p>
        </div>
        <span
          class="status-badge"
          :class="detail.enabled ? 'success' : 'neutral'"
          >{{ detail.enabled ? "正常" : "停用" }}</span
        >
      </div>
      <el-descriptions :column="1" border
        ><el-descriptions-item label="所属部门">{{
          detail.department_name
        }}</el-descriptions-item
        ><el-descriptions-item label="创建时间">{{
          formatApiDate(detail.created_at)
        }}</el-descriptions-item
        ><el-descriptions-item label="配置版本"
          >v{{ detail.revision }}</el-descriptions-item
        ></el-descriptions
      >
      <h3 class="form-section-title">分配的角色</h3>
      <div v-for="role in detail.roles" :key="role.id" class="member-role-row">
        <strong>{{ role.name }}</strong
        ><span>{{ role.scope_label }}</span>
      </div>
      <p class="form-help">
        此页为当前列表读取时的配置快照；实际接口与数据权限在请求时重新检查。
      </p></template
    ></el-drawer
  >
</template>

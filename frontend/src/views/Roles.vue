<script setup lang="ts">
import type { FormInstance, FormRules } from "element-plus";
import { useEditorGuard } from "../composables/useEditorGuard";
import { nameRules, validateForm } from "../composables/formValidation";
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { useListFilters } from "../composables/useListFilters";
import { ElMessage, ElMessageBox } from "element-plus";
import { ApiError, api, body } from "../api";
import {
  permissionGroups,
  permissionChanges,
  readPermissionIds,
  roleDraftSignature,
} from "../permissionDraft";
import { useAuth } from "../stores/auth";
import type { Role, Permission, Department } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
import ChangeReview from "../components/ChangeReview.vue";
import { roleReview, type ReviewRow } from "../changeReview";
const auth = useAuth(),
  roles = ref<Role[]>([]),
  permissions = ref<Permission[]>([]),
  departments = ref<Department[]>([]),
  selectedId = ref<number>(),
  loading = ref(true),
  failed = ref(false);
const { q: search, assignment } = useListFilters({ q: "", assignment: "" });
const route = useRoute(),
  router = useRouter();
watch([search, assignment], () => {
  void router.replace({
    query: {
      ...route.query,
      q: search.value || undefined,
      assignment: assignment.value || undefined,
    },
  });
});
const selected = computed(() =>
    roles.value.find((r) => r.id === selectedId.value),
  ),
  filtered = computed(() =>
    roles.value.filter(
      (r) =>
        (!assignment.value ||
          (assignment.value === "unassigned"
            ? r.member_count === 0
            : r.built_in)) &&
        (r.name + r.code)
          .toLowerCase()
          .includes(search.value.trim().toLowerCase()),
    ),
  );
watch(filtered, (items) => {
  if (!items.some((role) => role.id === selectedId.value))
    selectedId.value = items[0]?.id;
});
const selectedGroups = computed(() =>
  [...new Set(selected.value?.permissions.map((p) => p.group))].map((name) => ({
    name,
    items: selected.value!.permissions.filter((p) => p.group === name),
  })),
);
const dialog = ref(false),
  saving = ref(false),
  editing = ref<Role | null>(null);
const reviewOpen = ref(false),
  reviewRows = ref<ReviewRow[]>([]),
  reviewWarnings = ref<string[]>([]);
const reviewSnapshot = ref<{
  id?: number;
  payload: ReturnType<typeof empty> & { revision?: number };
  members: number;
  enabledMembers: number;
} | null>(null);
const scopeOptions = [
  { value: "ALL", label: "全部数据", note: "企业内所有记录" },
  { value: "DEPT", label: "本部门", note: "仅所在部门的记录" },
  { value: "DEPT_TREE", label: "部门及下级", note: "包含所有下级部门" },
  { value: "SELF", label: "仅本人", note: "仅自己负责的记录" },
  { value: "CUSTOM", label: "自定义部门", note: "指定部门，不自动含下级" },
];
const empty = () => ({
  name: "",
  code: "",
  description: "",
  data_scope: "SELF",
  custom_dept_ids: [] as number[],
  permission_ids: [] as number[],
});
const form = ref(empty());
const permissionQuery = ref(""),
  selectedOnly = ref(false),
  conflict = ref(false);
const filteredGroups = computed(() =>
  permissionGroups(
    auth.can("permissions.read")
      ? permissions.value
      : editing.value?.permissions || [],
    permissionQuery.value,
    selectedOnly.value,
    form.value.permission_ids,
  ),
);
const changes = computed(() =>
  permissionChanges(
    editing.value?.permission_ids || [],
    form.value.permission_ids,
  ),
);
const scopeChanged = computed(
  () =>
    !!editing.value &&
    (editing.value.data_scope !== form.value.data_scope ||
      (form.value.data_scope === "CUSTOM" &&
        JSON.stringify([...editing.value.custom_dept_ids].sort()) !==
          JSON.stringify([...form.value.custom_dept_ids].sort()))),
);
const metadataChanged = computed(
  () =>
    !!editing.value &&
    (editing.value.name !== form.value.name ||
      editing.value.code !== form.value.code ||
      editing.value.description !== form.value.description),
);
async function load() {
  loading.value = true;
  failed.value = false;
  try {
    roles.value = (await api<{ items: Role[] }>("/roles")).items;
    if (!roles.value.some((r) => r.id === selectedId.value))
      selectedId.value = roles.value[0]?.id;
    if (auth.can("permissions.read"))
      permissions.value = (
        await api<{ items: Permission[] }>("/permissions")
      ).items;
    if (auth.can("departments.read"))
      departments.value = (
        await api<{ items: Department[] }>("/departments")
      ).items;
  } catch {
    failed.value = true;
  } finally {
    loading.value = false;
  }
}
onMounted(load);
function open(role?: Role) {
  conflict.value = false;
  permissionQuery.value = "";
  selectedOnly.value = false;
  editing.value = role || null;
  form.value = role
    ? {
        name: role.name,
        code: role.code,
        description: role.description,
        data_scope: role.data_scope,
        custom_dept_ids: [...role.custom_dept_ids],
        permission_ids: [...role.permission_ids],
      }
    : empty();
  dialog.value = true;
}
function toggleGroup(ids: number[], checked: boolean) {
  form.value.permission_ids = checked
    ? [...new Set([...form.value.permission_ids, ...ids])]
    : form.value.permission_ids.filter((id) => !ids.includes(id));
}
const formRef = ref<FormInstance>();
const formRules: FormRules = {
  name: nameRules("角色名称", 60),
  code: [
    {
      required: true,
      pattern: /^[a-z][a-z0-9_]{1,59}$/,
      message: "以小写字母开头，使用 2–60 位英文、数字或下划线",
      trigger: "blur",
    },
  ],
  custom_dept_ids: [
    {
      type: "array",
      required: true,
      min: 1,
      message: "请至少选择一个部门",
      trigger: "change",
    },
  ],
};
const { beforeClose, closeEditor, markClean, dirty } = useEditorGuard(
  dialog,
  form,
  saving,
  roleDraftSignature,
);
async function reloadLatest() {
  if (!editing.value || saving.value) return;
  try {
    await ElMessageBox.confirm(
      "载入后将以服务器最新版本替换当前草稿，请先保留需要的修改。",
      "载入最新角色？",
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
    const response = await api<{ items: Role[] }>("/roles");
    const latest = response.items.find((role) => role.id === editing.value!.id);
    if (!latest) {
      ElMessage.warning("角色已不存在或访问权限已变更，当前草稿已保留");
      return;
    }
    roles.value = response.items;
    open(latest);
    markClean();
    await nextTick();
    formRef.value?.clearValidate();
    ElMessage.success("已载入最新版本，可以重新编辑");
  } catch {
    /* Keep the draft on failure. */
  } finally {
    saving.value = false;
  }
}
async function prepareReview() {
  if (saving.value || !(await validateForm(formRef.value))) return;
  const payload = JSON.parse(
    JSON.stringify({
      ...form.value,
      ...(editing.value ? { revision: editing.value.revision } : {}),
    }),
  );
  const details = roleReview(
    editing.value,
    payload,
    permissions.value,
    (id) => departments.value.find((d) => d.id === id)?.name || `部门 #${id}`,
  );
  if (!details.rows.length) {
    ElMessage.info("没有需要保存的变更");
    return;
  }
  reviewRows.value = details.rows;
  reviewWarnings.value = details.warnings;
  reviewSnapshot.value = {
    id: editing.value?.id,
    payload,
    members: editing.value?.member_count || 0,
    enabledMembers: editing.value?.enabled_member_count || 0,
  };
  reviewOpen.value = true;
}
async function save() {
  if (saving.value || !reviewSnapshot.value) return;
  const snapshot = reviewSnapshot.value;
  saving.value = true;
  try {
    const result = await api<Role>(
      snapshot.id ? `/roles/${snapshot.id}` : "/roles",
      body(snapshot.id ? "PUT" : "POST", snapshot.payload),
    );
    selectedId.value = result.id;
    dialog.value = false;
    reviewOpen.value = false;
    reviewSnapshot.value = null;
    ElMessage.success("角色授权已保存，后续请求立即使用新策略");
    await load();
  } catch (error) {
    reviewOpen.value = false;
    if (error instanceof ApiError && error.code === "STALE_REVISION")
      conflict.value = true;
  } finally {
    saving.value = false;
  }
}
async function remove(role: Role) {
  try {
    await ElMessageBox.confirm(
      `确认删除角色“${role.name}”？仍有成员的角色不能删除。`,
      "删除角色",
      {
        type: "warning",
        confirmButtonText: "确认删除",
        cancelButtonText: "取消",
      },
    );
    await api(`/roles/${role.id}`, { method: "DELETE" });
    ElMessage.success("角色已删除");
    await load();
  } catch {
    /* cancellation or API error */
  }
}
</script>
<template>
  <PageHeading
    title="角色与权限"
    description="将接口操作与数据范围组合成角色，清晰定义每一份职责。"
    eyebrow="ROLE-BASED ACCESS"
    ><el-button
      v-if="auth.can('roles.create')"
      :disabled="!auth.canUnrestricted('roles.create')"
      title="需要创建角色的全部数据范围权限"
      type="primary"
      @click="open()"
      ><AppIcon name="plus" />新建角色</el-button
    ></PageHeading
  >
  <div class="scope-notice">
    <AppIcon name="key" :size="16" /><span>授权变更即时生效</span
    ><span class="notice-divider"></span
    ><span>多角色仅合并同一操作的数据范围</span>
  </div>
  <div v-if="failed" class="error-state">
    <p>角色信息加载失败</p>
    <el-button @click="load">重试</el-button>
  </div>
  <div v-else v-loading="loading" class="roles-layout">
    <section class="panel role-list-panel">
      <div class="role-list-heading">
        <strong>全部角色</strong><span>{{ roles.length }}</span>
      </div>
      <el-input
        v-model="search"
        placeholder="搜索角色"
        clearable
        aria-label="搜索角色"
        maxlength="60"
        ><template #prefix><AppIcon name="search" :size="15" /></template
      ></el-input>
      <div class="role-filter-tabs" role="group" aria-label="角色分类">
        <button
          type="button"
          :class="{ active: assignment === '' }"
          :aria-pressed="assignment === ''"
          @click="assignment = ''"
        >
          全部 {{ roles.length }}</button
        ><button
          type="button"
          :class="{ active: assignment === 'unassigned' }"
          :aria-pressed="assignment === 'unassigned'"
          @click="assignment = 'unassigned'"
        >
          未分配 {{ roles.filter((role) => !role.member_count).length }}</button
        ><button
          type="button"
          :class="{ active: assignment === 'protected' }"
          :aria-pressed="assignment === 'protected'"
          @click="assignment = 'protected'"
        >
          系统角色
        </button>
      </div>
      <div class="role-list">
        <button
          v-for="role in filtered"
          :key="role.id"
          class="role-item"
          :class="{ active: role.id === selectedId }"
          @click="selectedId = role.id"
        >
          <span class="role-list-icon"
            ><AppIcon :name="role.built_in ? 'lock' : 'key'" /></span
          ><span
            ><strong>{{ role.name }}</strong
            ><small
              >{{ role.member_count }} 位成员 · {{ role.scope_label }}</small
            ></span
          ><AppIcon name="chevron" :size="12" /></button
        ><el-empty
          v-if="!filtered.length"
          description="未找到角色"
          :image-size="70"
        />
      </div>
    </section>
    <section v-if="selected" class="panel role-detail-panel">
      <div class="role-detail-heading">
        <div class="role-detail-icon"><AppIcon name="key" :size="24" /></div>
        <div>
          <div class="title-with-tag">
            <h2>{{ selected.name }}</h2>
            <span v-if="selected.built_in" class="subtle-tag">系统保护</span>
          </div>
          <code>{{ selected.code }}</code>
        </div>
        <div class="role-detail-actions">
          <el-button
            v-if="
              auth.can('roles.update') &&
              !selected.built_in &&
              !auth.user?.roles.some((r) => r.id === selectedId)
            "
            :disabled="!auth.canUnrestricted('roles.update')"
            title="需要修改角色的全部数据范围权限"
            @click="open(selected)"
            ><AppIcon name="edit" :size="15" />编辑授权</el-button
          ><el-button
            v-if="auth.can('roles.delete') && !selected.built_in"
            text
            type="danger"
            aria-label="删除所选角色"
            :disabled="!auth.canUnrestricted('roles.delete')"
            title="需要删除角色的全部数据范围权限"
            @click="remove(selected)"
            ><AppIcon name="delete" :size="16"
          /></el-button>
        </div>
      </div>
      <p class="role-description">
        {{ selected.description || "尚未填写角色说明" }}
      </p>
      <div class="role-summary">
        <div>
          <span>接口权限</span
          ><strong>{{ selected.permissions.length }}<small>项</small></strong>
        </div>
        <div>
          <span>数据范围</span
          ><strong class="scope-value">{{ selected.scope_label }}</strong>
        </div>
        <div>
          <span>已分配成员</span
          ><strong>{{ selected.member_count }}<small>人</small></strong>
        </div>
      </div>
      <div class="permission-section-title">
        <h3>接口操作授权</h3>
        <span>按模块查看权限清单</span>
      </div>
      <div class="permission-groups">
        <div
          v-for="group in selectedGroups"
          :key="group.name"
          class="permission-group"
        >
          <div class="permission-group-title">
            <AppIcon name="folder" :size="16" /><strong>{{ group.name }}</strong
            ><span>{{ group.items.length }} 项</span>
          </div>
          <div class="permission-items">
            <div v-for="p in group.items" :key="p.id">
              <span class="granted-check"
                ><AppIcon name="check" :size="12" /></span
              ><span>{{ p.name }}</span
              ><code>{{ p.code }}</code>
            </div>
          </div>
        </div>
      </div>
      <div v-if="selected.data_scope === 'CUSTOM'" class="custom-departments">
        <strong>已授权的部门</strong
        ><span
          v-for="id in selected.custom_dept_ids"
          :key="id"
          class="role-tag"
          >{{ departments.find((d) => d.id === id)?.name || id }}</span
        >
      </div>
      <p class="role-detail-foot">
        <AppIcon name="lock" :size="14" />权限标识映射到固定路径与 HTTP
        方法；没有显式授权的请求默认拒绝。
      </p>
    </section>
    <section v-else class="panel">
      <el-empty
        :description="
          roles.length ? '没有符合筛选条件的角色' : '先创建一个角色'
        "
        ><el-button
          v-if="roles.length"
          @click="
            search = '';
            assignment = '';
          "
          >清除筛选</el-button
        ></el-empty
      >
    </section>
  </div>
  <el-drawer
    v-model="dialog"
    :before-close="beforeClose"
    destroy-on-close
    :title="editing ? '编辑角色授权' : '新建角色'"
    size="640px"
    :close-on-click-modal="false"
    ><el-form
      ref="formRef"
      :model="form"
      :rules="formRules"
      :disabled="saving"
      label-position="top"
      ><div v-if="conflict" class="conflict-notice" role="alert">
        <AppIcon name="refresh" />
        <div>
          <strong>角色已有新版本，当前草稿仍保留</strong>
          <p>请载入最新授权后重新编辑，避免覆盖其他管理员的修改。</p>
        </div>
        <el-button :loading="saving" @click="reloadLatest">载入最新</el-button>
      </div>
      <div class="form-grid">
        <el-form-item label="角色名称" prop="name" required
          ><el-input
            v-model="form.name"
            maxlength="60"
            placeholder="例如：区域负责人" /></el-form-item
        ><el-form-item label="角色标识" prop="code" required
          ><el-input
            v-model="form.code"
            maxlength="60"
            placeholder="例如：region_manager"
        /></el-form-item>
      </div>
      <el-form-item label="角色说明"
        ><el-input
          v-model="form.description"
          type="textarea"
          :rows="2"
          maxlength="240"
          show-word-limit
      /></el-form-item>
      <h3 class="form-section-title">数据范围</h3>
      <div class="scope-options">
        <label
          v-for="s in scopeOptions"
          :key="s.value"
          :class="{ checked: form.data_scope === s.value }"
          ><input
            v-model="form.data_scope"
            type="radio"
            name="data_scope"
            :value="s.value"
            :disabled="saving"
          /><span class="scope-choice-title">{{ s.label }}</span
          ><small>{{ s.note }}</small></label
        >
      </div>
      <el-form-item
        v-if="form.data_scope === 'CUSTOM'"
        label="指定部门"
        prop="custom_dept_ids"
        required
        ><el-select
          v-model="form.custom_dept_ids"
          multiple
          placeholder="选择可访问的部门"
          ><el-option
            v-for="d in departments"
            :key="d.id"
            :label="d.name"
            :value="d.id" /></el-select
      ></el-form-item>
      <div class="form-section-heading">
        <h3>接口操作权限</h3>
        <span>已选择 {{ form.permission_ids.length }} 项</span>
      </div>
      <div class="permission-toolbar">
        <el-input
          v-model="permissionQuery"
          placeholder="搜索权限、方法或接口路径…"
          clearable
          aria-label="搜索可授权接口"
          ><template #prefix
            ><AppIcon name="search" :size="16" /></template></el-input
        ><el-checkbox v-model="selectedOnly">只看已选</el-checkbox>
        <div v-if="auth.can('permissions.read')" class="permission-presets">
          <el-tooltip content="替换为查看接口，不含导出；数据范围保持不变"
            ><el-button
              text
              type="primary"
              @click="form.permission_ids = readPermissionIds(permissions)"
              >勾选查看项</el-button
            ></el-tooltip
          ><el-button text @click="form.permission_ids = []"
            >清空选择</el-button
          >
        </div>
      </div>
      <p v-if="!auth.can('permissions.read')" class="reference-note">
        当前仅展示原有接口授权；查看完整权限目录后才能在此调整勾选。
      </p>
      <p v-if="permissionQuery || selectedOnly" class="permission-filter-note">
        筛选中可逐项调整；清除筛选后支持整组勾选。
      </p>
      <el-empty
        v-if="!filteredGroups.length"
        description="没有匹配的权限"
        :image-size="64"
        ><el-button
          @click="
            permissionQuery = '';
            selectedOnly = false;
          "
          >清除筛选</el-button
        ></el-empty
      >
      <div
        v-for="group in filteredGroups"
        :key="group.name"
        class="permission-editor-group"
      >
        <el-checkbox
          :disabled="
            !auth.can('permissions.read') || !!permissionQuery || selectedOnly
          "
          :model-value="
            group.items.every((p) => form.permission_ids.includes(p.id))
          "
          :indeterminate="
            group.items.some((p) => form.permission_ids.includes(p.id)) &&
            !group.items.every((p) => form.permission_ids.includes(p.id))
          "
          @change="
            (v: unknown) =>
              toggleGroup(
                group.items.map((p) => p.id),
                !!v,
              )
          "
          ><strong>{{ group.name }}</strong></el-checkbox
        ><el-checkbox-group
          v-model="form.permission_ids"
          :disabled="!auth.can('permissions.read')"
          ><el-checkbox v-for="p in group.items" :key="p.id" :value="p.id">{{
            p.name
          }}</el-checkbox></el-checkbox-group
        >
      </div></el-form
    ><template #footer
      ><div class="drawer-footer">
        <div class="draft-review" aria-live="polite">
          <strong>{{ editing ? "待保存变更" : "新角色草稿" }}</strong><span
            v-if="dirty || !editing"
            >新增 {{ changes.added.length }} 项 · 移除
            {{ changes.removed.length }} 项<span v-if="scopeChanged">
              · 数据范围已调整</span
            ><span v-if="metadataChanged"> · 角色信息已调整</span></span
          ><span v-else>尚未修改</span>
        </div>
        <el-button :disabled="saving" @click="closeEditor">取消</el-button
        ><el-button type="primary" :loading="saving" @click="prepareReview"
          >复核授权变更</el-button
        >
      </div></template
    ></el-drawer
  >
  <ChangeReview
    v-model="reviewOpen"
    title="复核角色授权"
    :subject="reviewSnapshot?.payload.name || ''"
    :rows="reviewRows"
    :warnings="reviewWarnings"
    :members="reviewSnapshot?.members"
    :enabled-members="reviewSnapshot?.enabledMembers"
    :saving="saving"
    @confirm="save"
  />
</template>

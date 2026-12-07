<script setup lang="ts">
import type { FormInstance, FormRules } from "element-plus";
import { useEditorGuard } from "../composables/useEditorGuard";
import { nameRules, validateForm } from "../composables/formValidation";
import { computed, onMounted, ref } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { api, body } from "../api";
import { useAuth } from "../stores/auth";
import type { Department, User, Page } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
import { useLatestRequest } from "../composables/useLatestRequest";
type Node = Department & { children: Node[] };
const auth = useAuth(),
  items = ref<Department[]>([]),
  selectedId = ref<number>(),
  loading = ref(true),
  failed = ref(false),
  dialog = ref(false),
  editing = ref<Department | null>(null),
  saving = ref(false);
const form = ref({ name: "", parent_id: null as number | null });
const {
  result: memberPage,
  loading: membersLoading,
  failed: membersFailed,
  execute: fetchMembers,
  reset: resetMembers,
} = useLatestRequest<Page<User>>();
const members = computed(() => memberPage.value?.items || []);
const selected = computed(() =>
  items.value.find((d) => d.id === selectedId.value),
);
const children = computed(() =>
  items.value.filter((d) => d.parent_id === selectedId.value),
);
const tree = computed(() => {
  const nodes = items.value.map((d) => ({ ...d, children: [] as Node[] }));
  const map = new Map(nodes.map((d) => [d.id, d]));
  const roots: Node[] = [];
  for (const d of nodes) {
    if (d.parent_id && map.has(d.parent_id))
      map.get(d.parent_id)!.children.push(d);
    else roots.push(d);
  }
  return roots;
});
async function load() {
  loading.value = true;
  failed.value = false;
  try {
    items.value = (await api<{ items: Department[] }>("/departments")).items;
    if (!items.value.some((d) => d.id === selectedId.value))
      selectedId.value = items.value[0]?.id;
    await loadMembers();
  } catch {
    failed.value = true;
  } finally {
    loading.value = false;
  }
}
async function loadMembers() {
  if (!auth.can("users.read") || !selectedId.value) {
    resetMembers();
    return;
  }
  const departmentId = selectedId.value;
  await fetchMembers((signal) =>
    api<Page<User>>(`/users?department_id=${departmentId}&page_size=100`, {
      signal,
    }),
  );
}
function select(node: Department) {
  selectedId.value = node.id;
  void loadMembers();
}
function open(dept?: Department) {
  editing.value = dept || null;
  form.value = dept
    ? { name: dept.name, parent_id: dept.parent_id }
    : { name: "", parent_id: selectedId.value || null };
  dialog.value = true;
}
const formRef = ref<FormInstance>();
const formRules: FormRules = { name: nameRules("部门名称", 80) };
const { beforeClose, closeEditor } = useEditorGuard(dialog, form, saving);
async function save() {
  if (saving.value || !(await validateForm(formRef.value))) return;
  saving.value = true;
  try {
    const d = await api<Department>(
      editing.value ? `/departments/${editing.value.id}` : "/departments",
      body(editing.value ? "PATCH" : "POST", form.value),
    );
    selectedId.value = d.id;
    dialog.value = false;
    ElMessage.success("组织架构已更新");
    await load();
  } catch {
    /* error */
  } finally {
    saving.value = false;
  }
}
async function remove(d: Department) {
  try {
    await ElMessageBox.confirm(
      `确认删除“${d.name}”？有关联数据的部门不可删除。`,
      "删除部门",
      {
        confirmButtonText: "确认删除",
        cancelButtonText: "取消",
        type: "warning",
      },
    );
    await api(`/departments/${d.id}`, { method: "DELETE" });
    ElMessage.success("部门已删除");
    await load();
  } catch {
    /* cancellation or API error */
  }
}
onMounted(load);
</script>
<template>
  <PageHeading
    title="组织架构"
    description="用清晰的组织关系，承载有边界的数据协作。"
    eyebrow="ORGANIZATION"
    ><el-button
      v-if="auth.can('departments.create')"
      :disabled="!auth.canUnrestricted('departments.create')"
      title="需要新增部门的全部数据范围权限"
      type="primary"
      @click="open()"
      ><AppIcon name="plus" />新增部门</el-button
    ></PageHeading
  >
  <div v-if="failed" class="error-state">
    <p>组织信息加载失败</p>
    <el-button @click="load">重试</el-button>
  </div>
  <div v-else v-loading="loading" class="organization-layout">
    <section class="panel org-tree-panel">
      <div class="panel-heading">
        <h2>部门结构</h2>
        <span class="subtle-tag">{{ items.length }} 个部门</span>
      </div>
      <el-tree
        :data="tree"
        node-key="id"
        default-expand-all
        highlight-current
        :current-node-key="selectedId"
        :expand-on-click-node="false"
        :props="{ label: 'name', children: 'children' }"
        @node-click="select"
        ><template #default="{ data }"
          ><span class="tree-node"
            ><AppIcon name="org" :size="16" /><span>{{ data.name }}</span
            ><small>{{ data.member_count }}</small></span
          ></template
        ></el-tree
      >
      <div class="tree-foot">选择部门，查看直属成员与下级组织。</div>
    </section>
    <section v-if="selected" class="panel org-detail-panel">
      <div class="panel-heading">
        <div>
          <div class="eyebrow">DEPARTMENT</div>
          <h2>{{ selected.name }}</h2>
          <p>
            {{
              items.find((d) => d.id === selected?.parent_id)?.name ||
              "顶级组织"
            }}
            · {{ selected.member_count }} 位直属成员
          </p>
        </div>
        <div>
          <el-button
            v-if="auth.can('departments.update')"
            :disabled="!auth.canUnrestricted('departments.update')"
            title="需要编辑部门的全部数据范围权限"
            @click="open(selected)"
            >编辑</el-button
          ><el-button
            v-if="auth.can('departments.delete')"
            :disabled="!auth.canUnrestricted('departments.delete')"
            title="需要删除部门的全部数据范围权限"
            text
            type="danger"
            @click="remove(selected)"
            >删除</el-button
          >
        </div>
      </div>
      <h3 class="subsection-title">
        下级部门 <span>{{ children.length }}</span>
      </h3>
      <div v-if="children.length" class="child-departments">
        <button v-for="d in children" :key="d.id" @click="select(d)">
          <span class="quick-icon"><AppIcon name="org" /></span>
          <div>
            <strong>{{ d.name }}</strong><small
              >{{ d.member_count }} 位直属成员</small
            >
          </div>
          <AppIcon name="chevron" :size="12" />
        </button>
      </div>
      <p v-else class="muted empty-inline">这是末级部门，暂无下级组织。</p>
      <h3 class="subsection-title">直属成员</h3>
      <div
        v-if="membersFailed && auth.can('users.read')"
        class="error-state"
        role="status"
      >
        <p>直属成员读取失败，请重新加载当前部门。</p>
        <el-button @click="loadMembers">重新加载成员</el-button>
      </div>
      <el-table
        v-else-if="auth.can('users.read')"
        v-loading="membersLoading"
        :data="members"
        empty-text="当前部门没有可见成员"
        ><el-table-column
          prop="name"
          label="姓名"
          min-width="120"
        /><el-table-column
          prop="username"
          label="账号"
          min-width="120"
        /><el-table-column label="角色" min-width="170"
          ><template #default="{ row }"
            ><span v-for="r in row.roles" :key="r.id" class="role-tag">{{
              r.name
            }}</span></template
          ></el-table-column
        ></el-table
      >
      <div v-else class="scope-notice">
        <AppIcon name="lock" :size="15" />当前身份无用户列表权限
      </div>
      <p
        v-if="memberPage && memberPage.total > members.length"
        class="form-help"
      >
        这里只展示前
        {{ members.length }} 位可见成员，可前往用户管理按部门查看完整列表。
      </p>
      <p class="form-help">
        “部门及下级”范围沿组织树递归计算；自定义范围只包含明确选择的部门。
      </p>
    </section>
  </div>
  <el-dialog
    v-model="dialog"
    :close-on-click-modal="false"
    :before-close="beforeClose"
    destroy-on-close
    :title="editing ? '编辑部门' : '新增部门'"
    width="440px"
    ><el-form
      ref="formRef"
      :model="form"
      :rules="formRules"
      :disabled="saving"
      label-position="top"
      ><el-form-item label="部门名称" prop="name" required
        ><el-input v-model="form.name" maxlength="80" /></el-form-item
      ><el-form-item label="上级部门"
        ><el-select
          v-model="form.parent_id"
          clearable
          placeholder="不选择则为顶级组织"
          ><el-option
            v-for="d in items.filter((d) => d.id !== editing?.id)"
            :key="d.id"
            :label="d.name"
            :value="d.id" /></el-select></el-form-item></el-form
    ><template #footer
      ><el-button :disabled="saving" @click="closeEditor">取消</el-button
      ><el-button type="primary" :loading="saving" @click="save"
        >保存部门</el-button
      ></template
    ></el-dialog
  >
</template>

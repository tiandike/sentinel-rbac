<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import { useLatestRequest } from "../composables/useLatestRequest";
import { api, body } from "../api";
import { useAuth } from "../stores/auth";
import type { Decision } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
const auth = useAuth(),
  permission = ref("customers.detail"),
  resourceId = ref<number>(1);
const {
  result: decision,
  loading,
  execute,
  reset,
} = useLatestRequest<Decision>();
const options = [
  {
    code: "customers.read",
    label: "查询客户列表",
    method: "GET",
    path: "/api/customers",
  },
  {
    code: "customers.detail",
    label: "查看客户详情",
    method: "GET",
    path: "/api/customers/:id",
  },
  {
    code: "customers.create",
    label: "创建客户",
    method: "POST",
    path: "/api/customers",
  },
  {
    code: "customers.update",
    label: "修改客户",
    method: "PATCH",
    path: "/api/customers/:id",
  },
  {
    code: "customers.delete",
    label: "删除客户",
    method: "DELETE",
    path: "/api/customers/:id",
  },
  {
    code: "customers.export",
    label: "导出客户",
    method: "GET",
    path: "/api/customers/export",
  },
  { code: "users.read", label: "查看用户", method: "GET", path: "/api/users" },
  {
    code: "roles.update",
    label: "修改角色授权",
    method: "PUT",
    path: "/api/roles/:id",
  },
  {
    code: "audit.read",
    label: "查看审计日志",
    method: "GET",
    path: "/api/audit-logs",
  },
];
const selected = computed(() =>
  options.find((p) => p.code === permission.value)!,
);
const hasRow = computed(() =>
  ["customers.detail", "customers.update", "customers.delete"].includes(
    permission.value,
  ),
);
watch([permission, resourceId], reset, { flush: "sync" });
async function check() {
  if (
    hasRow.value &&
    (!Number.isInteger(resourceId.value) || resourceId.value < 1)
  ) {
    ElMessage.warning("请输入有效的客户编号");
    return;
  }
  const input = {
    permission_code: permission.value,
    ...(hasRow.value ? { resource_id: resourceId.value } : {}),
  };
  await execute((signal) =>
    api<Decision>("/authorization/check", { ...body("POST", input), signal }),
  );
}
</script>
<template>
  <PageHeading
    title="鉴权验证"
    description="发起一次真实的授权检查，看看你的访问边界在哪里。"
    eyebrow="ACCESS PLAYGROUND"
  />
  <div class="lab-layout">
    <section class="panel lab-input">
      <div class="panel-heading">
        <div>
          <h2>配置验证请求</h2>
          <p>使用当前登录身份，由后端返回授权结果</p>
        </div>
        <span class="subtle-tag">只检查，不执行写操作</span>
      </div>
      <div class="lab-identity">
        <span class="person-avatar">{{ auth.user?.name.slice(-2) }}</span>
        <div>
          <strong>{{ auth.user?.name }}</strong><span>{{
            auth.user?.roles.map((r) => r.name).join("、")
          }}</span>
        </div>
        <span class="scope-pill">{{ auth.scopes.join("、") }}</span>
      </div>
      <el-form label-position="top" @submit.prevent="check"
        ><el-form-item label="要验证的操作"
          ><el-select v-model="permission" aria-label="要验证的操作"
            ><el-option
              v-for="p in options"
              :key="p.code"
              :value="p.code"
              :label="p.label"
              ><span>{{ p.label }}</span
              ><code class="option-code">{{ p.method }}</code></el-option
            ></el-select
          ></el-form-item
        ><el-form-item v-if="hasRow" label="目标客户 ID"
          ><el-input-number
            v-model="resourceId"
            :min="1"
            :max="2147483647"
            controls-position="right"
            aria-label="目标客户 ID"
          /><span class="field-help"
            >可在客户台账的 CUS
            编号中查看；范围外与不存在的记录返回相同结果。</span
          ></el-form-item
        >
        <div class="request-preview">
          <span class="method-label" :class="selected.method.toLowerCase()">{{
            selected.method
          }}</span><code>{{
            selected.path.replace(":id", String(resourceId || 1))
          }}</code>
        </div>
        <el-button
          type="primary"
          native-type="submit"
          :loading="loading"
          class="check-button"
          ><AppIcon name="lab" />验证访问权限</el-button
        ></el-form
      >
      <div class="lab-tip">
        <AppIcon name="lock" :size="17" />
        <p>
          检查仅针对你自己的登录身份。查看权限不包含修改或删除权限；修改记录还会再次校验目标数据归属。
        </p>
      </div>
    </section>
    <section class="panel lab-result" :class="{ evaluated: !!decision }">
      <template v-if="decision"
        ><div
          class="decision-heading"
          :class="decision.allowed ? 'allowed' : 'denied'"
        >
          <span class="decision-symbol"
            ><AppIcon :name="decision.allowed ? 'check' : 'lock'" :size="30"
          /></span>
          <div>
            <span class="eyebrow">{{
              decision.allowed ? "ACCESS GRANTED" : "ACCESS DENIED"
            }}</span>
            <h2>{{ decision.allowed ? "授权检查通过" : "已守住权限边界" }}</h2>
          </div>
        </div>
        <p class="decision-reason">{{ decision.reason }}</p>
        <div class="decision-steps">
          <div class="decision-step done">
            <span><AppIcon name="check" :size="13" /></span>
            <div>
              <strong>身份与企业隔离</strong>
              <p>{{ auth.user?.username }} · {{ auth.user?.tenant_name }}</p>
            </div>
            <span class="step-state">通过</span>
          </div>
          <div
            class="decision-step"
            :class="decision.api_allowed ? 'done' : 'blocked'"
          >
            <span
              ><AppIcon
                :name="decision.api_allowed ? 'check' : 'close'"
                :size="13"
            /></span>
            <div>
              <strong>接口细粒度鉴权</strong>
              <p>{{ decision.permission }} · {{ decision.method }}</p>
            </div>
            <span class="step-state">{{
              decision.api_allowed ? "通过" : "拒绝"
            }}</span>
          </div>
          <div
            class="decision-step"
            :class="
              decision.row_allowed === true
                ? 'done'
                : decision.row_allowed === false
                  ? 'blocked'
                  : 'pending'
            "
          >
            <span
              ><AppIcon
                :name="
                  decision.row_allowed === true
                    ? 'check'
                    : decision.row_allowed === false
                      ? 'close'
                      : 'folder'
                "
                :size="13"
            /></span>
            <div>
              <strong>记录级数据范围</strong>
              <p>
                {{
                  !decision.api_allowed
                    ? "接口鉴权未通过，不继续读取数据"
                    : decision.row_allowed === null
                      ? "本次未指定需要检查的客户记录"
                      : `客户 #${resourceId} · SQL 范围过滤`
                }}
              </p>
            </div>
            <span class="step-state">{{
              decision.row_allowed === true
                ? "通过"
                : decision.row_allowed === false
                  ? "不可见"
                  : "—"
            }}</span>
          </div>
        </div>
        <div v-if="decision.grants.length" class="matched-grants">
          <h3>本次操作的授权角色</h3>
          <div v-for="g in decision.grants" :key="g.role">
            <span>{{ g.role }}</span><span class="scope-pill">{{
              g.scope
            }}</span>
          </div>
        </div>
        <p class="form-help">
          诊断结果反映当前策略；实际业务请求会重新执行鉴权。
        </p></template
      >
      <div v-else class="lab-empty">
        <div class="lab-radar"><AppIcon name="lab" :size="42" /></div>
        <h2>让每一次授权都有答案</h2>
        <p>
          选择操作和目标记录，发起验证。<br />身份、接口与数据范围，将在这里逐层呈现。
        </p>
        <span>DEFAULT DENY. EXPLICIT ALLOW.</span>
      </div>
    </section>
  </div>
  <div class="lab-scenarios">
    <h3>试试这些权限边界</h3>
    <div>
      <button
        @click="
          permission = 'customers.detail';
          resourceId = 1;
        "
      >
        <span>同一个接口，不同数据</span>
        <p>切换业务专员，检查本人和其他部门的客户。</p></button
      ><button @click="permission = 'customers.delete'">
        <span>同一份数据，不同操作</span>
        <p>业务负责人可以查看客户，但没有删除权限。</p></button
      ><button @click="permission = 'roles.update'">
        <span>菜单隐藏之后，接口仍受保护</span>
        <p>非授权身份直接请求管理接口，也会被拦截。</p>
      </button>
    </div>
  </div>
</template>

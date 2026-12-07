<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useAuth } from "../stores/auth";
import { api } from "../api";
import type { Dashboard } from "../types";
import PageHeading from "../components/PageHeading.vue";
import AppIcon from "../components/AppIcon.vue";
import { formatApiDate, auditOutcome } from "../listState";
const auth = useAuth(),
  data = ref<Dashboard | null>(null),
  loading = ref(true),
  failed = ref(false);
const date = new Intl.DateTimeFormat("zh-CN", {
  month: "long",
  day: "numeric",
  weekday: "long",
}).format(new Date());
const maxCount = computed(() =>
  Math.max(...(data.value?.departments.map((d) => d.count) || [1]), 1),
);
const shortcuts = computed(() =>
  [
    {
      title: "管理团队成员",
      note: "用户与角色分配",
      path: "/users",
      icon: "user",
      permission: "users.read",
    },
    {
      title: "配置角色权限",
      note: "接口与数据范围",
      path: "/roles",
      icon: "key",
      permission: "roles.read",
    },
    {
      title: "查看客户台账",
      note: "验证数据可见范围",
      path: "/customers",
      icon: "folder",
      permission: "customers.read",
    },
    {
      title: "验证一次鉴权",
      note: "检查当前访问边界",
      path: "/lab",
      icon: "lab",
      permission: "",
    },
  ].filter((s) => !s.permission || auth.can(s.permission)),
);
async function load() {
  loading.value = true;
  failed.value = false;
  try {
    data.value = await api<Dashboard>("/dashboard");
  } catch {
    failed.value = true;
  } finally {
    loading.value = false;
  }
}
onMounted(load);
function time(value: string) {
  return formatApiDate(value, true);
}
</script>
<template>
  <div v-loading="loading">
    <PageHeading
      title="工作台"
      description="查看当前授权范围内的团队配置、业务数据与访问情况。"
      eyebrow="WORKSPACE"
      ><span class="date-label">{{ date }}</span
      ><el-button :loading="loading" @click="load"
        ><AppIcon name="refresh" :size="15" />刷新概览</el-button
      ></PageHeading
    >
    <div v-if="failed" class="error-state">
      <h3>工作台暂时无法加载</h3>
      <p>请检查服务连接后重试。</p>
      <el-button @click="load">重新加载</el-button>
    </div>
    <template v-else-if="data"
      ><div class="welcome-banner">
        <div class="banner-icon"><AppIcon name="lock" :size="23" /></div>
        <div>
          <strong>{{ auth.user?.tenant_name }} · {{ auth.user?.name }}</strong>
          <p>
            当前以
            <b>{{ auth.user?.roles.map((r) => r.name).join("、") }}</b>
            身份访问，数据范围为 {{ data.scope_labels.join("、") }}。
          </p>
        </div>
        <router-link to="/lab"
          >检查我的权限<AppIcon name="chevron" :size="14"
        /></router-link>
      </div>
      <div class="stat-grid">
        <div class="stat-card">
          <div class="stat-top">
            <span>可见客户</span
            ><span class="stat-icon mint"><AppIcon name="folder" /></span>
          </div>
          <div class="stat-number">
            {{ data.visible_customers }}<span>家</span>
          </div>
          <div class="stat-foot">
            <span class="tiny-dot"></span
            >{{ data.active_customers }} 家合作中<span class="stat-muted"
              >当前授权范围</span
            >
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-top">
            <span>团队成员</span
            ><span class="stat-icon blue"><AppIcon name="user" /></span>
          </div>
          <div class="stat-number">
            {{ data.visible_users ?? "—"
            }}<span v-if="data.visible_users !== null">人</span>
          </div>
          <div class="stat-foot">
            {{
              data.visible_users === null
                ? "当前身份无用户列表权限"
                : "在可见组织范围内"
            }}
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-top">
            <span>{{
              auth.can("roles.read") ? "企业角色" : "我的角色"
            }}</span><span class="stat-icon sand"><AppIcon name="key" /></span>
          </div>
          <div class="stat-number">{{ data.role_count }}<span>个</span></div>
          <div class="stat-foot">
            {{
              auth.can("roles.read")
                ? "按职责划分授权边界"
                : "多角色按操作合并范围"
            }}
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-top">
            <span>已授接口权限</span
            ><span class="stat-icon lilac"><AppIcon name="api" /></span>
          </div>
          <div class="stat-number">
            {{ data.permission_count }}<span>项</span>
          </div>
          <div class="stat-foot">
            <span class="permission-label">RBAC</span>每个请求独立校验
          </div>
        </div>
      </div>
      <div class="dashboard-main-grid">
        <section class="panel chart-panel">
          <div class="panel-heading">
            <div>
              <h2>客户的组织分布</h2>
              <p>仅统计你有权查看的数据</p>
            </div>
            <span class="subtle-tag">{{ data.visible_customers }} 家客户</span>
          </div>
          <div v-if="!data.departments.length" class="empty-chart">
            当前范围还没有客户资料
          </div>
          <div
            v-for="(d, index) in data.departments"
            :key="d.name"
            class="bar-row"
          >
            <div class="bar-label">
              <span>{{ d.name }}</span><strong
                >{{ d.count }}<small>家</small></strong
              >
            </div>
            <div class="bar-track">
              <div
                :style="{
                  width: `${(d.count / maxCount) * 100}%`,
                  opacity: 1 - index * 0.09,
                }"
              ></div>
            </div>
          </div>
          <div class="chart-foot">
            <AppIcon name="lock" :size="14" />统计与列表使用相同的服务端数据权限
          </div>
        </section>
        <section class="panel operations-panel" v-if="data.operations">
          <div class="panel-heading">
            <div>
              <h2>访问与配置关注</h2>
              <p>
                {{
                  data.operations.audit_scope === "tenant"
                    ? "本企业"
                    : "当前账号"
                }}
                · 最近 24 小时
              </p>
            </div>
            <AppIcon name="shield" :size="20" />
          </div>
          <div class="operation-metrics">
            <div>
              <strong>{{ data.operations.requests }}</strong
              ><span>访问请求</span>
            </div>
            <div>
              <strong :class="{ 'text-warning': data.operations.denied > 0 }">{{
                data.operations.denied
              }}</strong
              ><span>受限 / 失败</span>
            </div>
            <div>
              <strong :class="{ 'text-danger': data.operations.errors > 0 }">{{
                data.operations.errors
              }}</strong
              ><span>服务异常</span>
            </div>
          </div>
          <div class="operation-actions">
            <router-link
              v-if="data.operations.disabled_users !== null"
              to="/users?enabled=false"
              ><span><AppIcon name="user" :size="16" />停用账号</span
              ><b
                >{{ data.operations.disabled_users
                }}<AppIcon name="chevron" :size="13" /></b></router-link
            ><router-link
              v-if="data.operations.unassigned_roles !== null"
              to="/roles?assignment=unassigned"
              ><span><AppIcon name="key" :size="16" />未分配成员的角色</span
              ><b
                >{{ data.operations.unassigned_roles
                }}<AppIcon name="chevron" :size="13" /></b></router-link
            ><router-link
              v-if="auth.can('audit.read')"
              to="/audit?hours=24&result=denied"
              ><span><AppIcon name="audit" :size="16" />排查近期失败请求</span
              ><AppIcon name="chevron" :size="13" /></router-link
            ><router-link to="/lab"
              ><span><AppIcon name="lab" :size="16" />检查当前访问权限</span
              ><AppIcon name="chevron" :size="13"
            /></router-link>
          </div>
          <p class="operation-foot">
            统计来自实际访问审计；未授权读取的配置指标不展示。
          </p>
        </section>
      </div>
      <section class="quick-section">
        <h2>管理入口</h2>
        <div class="quick-grid">
          <router-link
            v-for="s in shortcuts"
            :key="s.path"
            :to="s.path"
            class="quick-card"
            ><span class="quick-icon"
              ><AppIcon :name="s.icon" :size="21"
            /></span>
            <div>
              <strong>{{ s.title }}</strong>
              <p>{{ s.note }}</p>
            </div>
            <AppIcon name="chevron" :size="13"
          /></router-link>
        </div>
      </section>
      <section class="panel activity-panel">
        <div class="panel-heading">
          <div>
            <h2>最近的访问活动</h2>
            <p>
              {{
                auth.can("audit.read")
                  ? "企业范围内最近发生的操作"
                  : "当前账号最近发生的操作"
              }}
            </p>
          </div>
          <router-link
            v-if="auth.can('audit.read')"
            to="/audit"
            class="text-link"
            >查看审计日志<AppIcon name="chevron" :size="13"
          /></router-link>
        </div>
        <el-table :data="data.recent_activity" empty-text="暂无访问记录"
          ><el-table-column
            label="操作人"
            prop="actor_name"
            width="120"
          /><el-table-column label="操作接口" min-width="230"
            ><template #default="{ row }"
              ><span class="method-label" :class="row.method.toLowerCase()">{{
                row.method
              }}</span
              ><code>{{ row.path }}</code></template
            ></el-table-column
          ><el-table-column label="结果" width="110"
            ><template #default="{ row }"
              ><span
                class="status-badge"
                :class="auditOutcome(row.status).tone"
                >{{ auditOutcome(row.status).label }}</span
              ></template
            ></el-table-column
          ><el-table-column label="时间" width="100"
            ><template #default="{ row }">{{
              time(row.created_at)
            }}</template></el-table-column
          ></el-table
        >
      </section></template
    >
  </div>
</template>

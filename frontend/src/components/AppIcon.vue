<script setup lang="ts">
import { computed } from "vue";
import {
  House,
  User,
  Key,
  OfficeBuilding,
  Connection,
  FolderOpened,
  Document,
  Aim,
  Lock,
  Refresh,
  Plus,
  Search,
  SwitchButton,
  ArrowRight,
  Check,
  Close,
  Download,
  Edit,
  Delete,
  Menu,
  Setting,
  View,
  MoreFilled,
} from "@element-plus/icons-vue";
const props = defineProps<{ name: string; size?: number }>();
const icons: Record<string, unknown> = {
  home: House,
  user: User,
  key: Key,
  org: OfficeBuilding,
  api: Connection,
  folder: FolderOpened,
  audit: Document,
  lab: Aim,
  lock: Lock,
  refresh: Refresh,
  plus: Plus,
  search: Search,
  logout: SwitchButton,
  chevron: ArrowRight,
  check: Check,
  close: Close,
  download: Download,
  edit: Edit,
  delete: Delete,
  menu: Menu,
  shield: Lock,
  settings: Setting,
  view: View,
  more: MoreFilled,
};
const icon = computed(() => icons[props.name] || Lock);
</script>
<template>
  <el-icon :size="size || 18" aria-hidden="true"
    ><component :is="icon"
  /></el-icon>
</template>

<script setup lang="ts">
import { ElConfigProvider } from "element-plus";
import zhCn from "element-plus/es/locale/lang/zh-cn";
import DemoNotice from "./components/DemoNotice.vue";
</script>
<template>
  <el-config-provider :locale="zhCn"
    ><router-view /><DemoNotice
  /></el-config-provider>
</template>

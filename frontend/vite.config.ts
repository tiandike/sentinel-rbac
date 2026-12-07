import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import Components from "unplugin-vue-components/vite";
import { ElementPlusResolver } from "unplugin-vue-components/resolvers";
export default defineConfig({
  optimizeDeps: {
    include: [
      "element-plus",
      "element-plus/es",
      ...[
        "base",
        "loading",
        "message",
        "message-box",
        "button",
        "icon",
        "tooltip",
        "dropdown",
        "dropdown-menu",
        "dropdown-item",
        "dialog",
        "form",
        "form-item",
        "input",
        "select",
        "option",
        "table",
        "table-column",
        "pagination",
        "radio-group",
        "radio-button",
        "radio",
        "drawer",
        "descriptions",
        "descriptions-item",
        "switch",
        "checkbox",
        "checkbox-group",
        "empty",
        "tree",
        "input-number",
        "config-provider",
      ].map((name) => `element-plus/es/components/${name}/style/css`),
    ],
  },
  plugins: [
    vue(),
    Components({
      resolvers: [ElementPlusResolver()],
      dts: "src/components.d.ts",
    }),
  ],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/ready": "http://127.0.0.1:8000",
    },
  },
});

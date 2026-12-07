import { computed, onBeforeUnmount, ref, watch, type Ref } from "vue";
import { onBeforeRouteLeave } from "vue-router";
import { ElMessageBox } from "element-plus";

export function useEditorGuard<T>(
  open: Ref<boolean>,
  value: Ref<T>,
  saving: Ref<boolean>,
  serialize: (value: T) => string = (value) => JSON.stringify(value),
) {
  const baseline = ref("");
  const markClean = () => {
    baseline.value = serialize(value.value);
  };
  watch(
    open,
    (visible) => {
      if (visible) markClean();
    },
    { flush: "sync" },
  );
  const dirty = computed(
    () => open.value && baseline.value !== serialize(value.value),
  );
  async function mayClose() {
    if (saving.value) return false;
    if (!dirty.value) return true;
    try {
      await ElMessageBox.confirm(
        "还有未保存的修改，离开后这些修改会丢失。",
        "放弃本次修改？",
        {
          confirmButtonText: "放弃修改",
          cancelButtonText: "继续编辑",
          type: "warning",
          closeOnClickModal: false,
          distinguishCancelAndClose: true,
        },
      );
      return true;
    } catch {
      return false;
    }
  }
  async function closeEditor() {
    if (await mayClose()) open.value = false;
  }
  async function beforeClose(done: () => void) {
    if (await mayClose()) done();
  }
  onBeforeRouteLeave(mayClose);
  const beforeUnload = (event: BeforeUnloadEvent) => {
    if (dirty.value) {
      event.preventDefault();
      event.returnValue = "";
    }
  };
  window.addEventListener("beforeunload", beforeUnload);
  onBeforeUnmount(() =>
    window.removeEventListener("beforeunload", beforeUnload),
  );
  return { dirty, closeEditor, beforeClose, markClean };
}

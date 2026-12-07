import { nextTick } from "vue";
import type { FormInstance } from "element-plus";

export async function validateForm(form?: FormInstance) {
  if (!form) return false;
  try {
    await form.validate();
    return true;
  } catch (fields) {
    const first = Object.keys(fields as object)[0];
    if (first) form.scrollToField(first);
    await nextTick();
    document
      .querySelector<HTMLInputElement>(
        ".el-dialog .is-error input, .el-drawer .is-error input",
      )
      ?.focus();
    return false;
  }
}

export const nameRules = (label: string, max: number) => [
  {
    required: true,
    whitespace: true,
    message: `请填写${label}`,
    trigger: "blur",
  },
  {
    min: 2,
    max,
    transform: (value: string) => value.trim(),
    message: `${label}需为 2–${max} 个字符`,
    trigger: "blur",
  },
];
export const selectionRule = (label: string) => [
  {
    type: "number" as const,
    required: true,
    min: 1,
    message: `请选择${label}`,
    trigger: "change",
  },
];

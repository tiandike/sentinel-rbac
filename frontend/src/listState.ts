export function normalizeFilters(values: Record<string, unknown>) {
  return Object.fromEntries(
    Object.entries(values)
      .map(([key, value]) => [
        key,
        typeof value === "string" ? value.trim() : value,
      ])
      .filter(([, value]) => value !== "" && value != null),
  );
}
export const filterSignature = (values: Record<string, unknown>) =>
  JSON.stringify(
    Object.entries(normalizeFilters(values)).sort(([a], [b]) =>
      a.localeCompare(b),
    ),
  );

export function resultRange(
  page: number,
  size: number,
  count: number,
  total: number,
) {
  if (!count || !total) return "暂无结果";
  const start = (page - 1) * size + 1;
  return `第 ${start}–${Math.min(start + count - 1, total)} 条 · 共 ${total} 条`;
}

export function auditOutcome(status: number) {
  if (status >= 500)
    return {
      label: "服务异常",
      title: "请求发生服务异常",
      tone: "danger",
      icon: "close",
    };
  if (status >= 400)
    return {
      label: "受限 / 失败",
      title: "请求受限或未完成",
      tone: "warning",
      icon: "lock",
    };
  return { label: "通过", title: "请求已通过", tone: "success", icon: "check" };
}

export function apiDate(value: string) {
  const normalized = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value)
    ? value
    : `${value}Z`;
  const date = new Date(normalized);
  return Number.isNaN(date.valueOf()) ? null : date;
}
export function formatApiDate(value: string, timeOnly = false) {
  const date = apiDate(value);
  if (!date) return "时间未知";
  return new Intl.DateTimeFormat(
    "zh-CN",
    timeOnly
      ? { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }
      : {
          year: "numeric",
          month: "2-digit",
          day: "2-digit",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hourCycle: "h23",
        },
  ).format(date);
}

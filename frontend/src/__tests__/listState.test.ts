import { describe, expect, it } from "vitest";
import {
  normalizeFilters,
  filterSignature,
  resultRange,
  auditOutcome,
  apiDate,
  formatApiDate,
} from "../listState";
describe("list context", () => {
  it("canonicalizes blank filters without losing zero or false values", () => {
    expect(
      normalizeFilters({
        q: " 云杉 ",
        status: " ",
        department_id: undefined,
        n: 0,
        enabled: false,
      }),
    ).toEqual({ q: "云杉", n: 0, enabled: false });
  });
  it("compares filter content independently of property order", () => {
    expect(filterSignature({ q: "x", status: "active" })).toBe(
      filterSignature({ status: "active", q: " x " }),
    );
    expect(filterSignature({ q: "x" })).not.toBe(filterSignature({ q: "y" }));
  });
  it("reports the actual last-page item range and empty results", () => {
    expect(resultRange(3, 10, 5, 25)).toBe("第 21–25 条 · 共 25 条");
    expect(resultRange(1, 10, 0, 0)).toBe("暂无结果");
  });
  it("distinguishes service failures from rejected client requests", () => {
    expect(auditOutcome(503).label).toBe("服务异常");
    expect(auditOutcome(403).label).toBe("受限 / 失败");
    expect(auditOutcome(200).label).toBe("通过");
  });
  it("interprets naive backend timestamps as UTC and preserves explicit offsets", () => {
    expect(apiDate("2026-12-05T00:00:00")?.toISOString()).toBe(
      "2026-12-05T00:00:00.000Z",
    );
    expect(apiDate("2026-12-05T08:00:00+08:00")?.valueOf()).toBe(
      apiDate("2026-12-05T00:00:00Z")?.valueOf(),
    );
    expect(apiDate("2026-12-04T19:00:00-05:00")?.valueOf()).toBe(
      apiDate("2026-12-05T00:00:00Z")?.valueOf(),
    );
    expect(formatApiDate("invalid")).toBe("时间未知");
  });
});

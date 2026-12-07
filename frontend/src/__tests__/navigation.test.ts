import { describe, it, expect } from "vitest";
import { landingPath, safeRedirect, navigationGroups } from "../navigation";
describe("permission-aware navigation", () => {
  it("prefers the dashboard when it is granted", () =>
    expect(landingPath(["customers.read", "dashboard.read"])).toBe("/"));
  it("lands on customers when dashboard access is absent", () =>
    expect(landingPath(["customers.read"])).toBe("/customers"));
  it("supports an administration-only role", () =>
    expect(landingPath(["roles.read"])).toBe("/roles"));
  it("has a usable self-check destination for a role with no menu grants", () =>
    expect(landingPath([])).toBe("/lab"));
  it("shares permission names with the actual navigation items", () => {
    for (const item of navigationGroups
      .flatMap((group) => group.items)
      .filter((item) => item.permission))
      expect(
        navigationGroups
          .flatMap((group) => group.items)
          .some((entry) => entry.path === landingPath([item.permission])),
      ).toBe(true);
  });
  it.each([
    "https://evil.example",
    "//evil.example",
    "/\\evil.example",
    "/login?redirect=/users",
    "/login",
    "/users\n",
  ])("rejects an unsafe or recursive redirect: %s", (value) =>
    expect(safeRedirect(value, "/customers")).toBe("/customers"),
  );
  it("preserves a valid internal destination with filters", () =>
    expect(safeRedirect("/customers?q=demo&page=2", "/lab")).toBe(
      "/customers?q=demo&page=2",
    ));
});

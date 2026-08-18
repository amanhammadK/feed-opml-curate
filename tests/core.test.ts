import { describe, it, expect } from "vitest";

describe("workflow", () => {
  it("module exports are accessible", async () => {
    const mod = await import("../src/core.js");
    expect(mod).toBeDefined();
  });
});

import { describe, expect, it } from "vitest";

import { health as GET } from "./health-controller";

describe("GET /api/health", () => {
  it("reports ok when the database answers", async () => {
    const response = await GET();

    expect(response.status).toBe(200);
    expect(await response.json()).toMatchObject({ status: "ok", database: "ok" });
  });
});

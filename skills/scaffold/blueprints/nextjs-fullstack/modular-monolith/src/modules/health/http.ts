import { ping } from "@/db/client";

export async function health() {
  let database: "ok" | "error" = "ok";
  try {
    await ping();
  } catch {
    database = "error";
  }
  return Response.json(
    { status: database === "ok" ? "ok" : "degraded", version: process.env.npm_package_version ?? "0.1.0", database },
    { status: database === "ok" ? 200 : 503 },
  );
}

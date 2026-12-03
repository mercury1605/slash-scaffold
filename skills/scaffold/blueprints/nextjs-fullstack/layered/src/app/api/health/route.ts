import { connection } from "next/server";

import { health } from "@/controllers/health-controller";

export async function GET() {
  await connection(); // never prerender: report the live database state
  return health();
}

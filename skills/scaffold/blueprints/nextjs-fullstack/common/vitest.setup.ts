/** Every test gets a fresh in-memory database; tests never touch dev.db or a real server. */
import { beforeEach } from "vitest";

import { resetDbForTests } from "@/db/client";

process.env.DATABASE_URL = "{{TEST_DATABASE_URL}}";

beforeEach(() => {
  resetDbForTests();
});

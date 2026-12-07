/** Every test gets a fresh in-memory database; tests never touch dev.db or a real server. */
process.env.DATABASE_URL = '{{TEST_DATABASE_URL}}';

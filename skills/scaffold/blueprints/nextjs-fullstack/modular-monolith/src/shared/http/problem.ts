/** Uniform error responses using RFC 9457 Problem Details (application/problem+json). */

export class NotFoundError extends Error {
  constructor(entity: string, id: number | string) {
    super(`${entity} ${id} not found`);
    this.name = "NotFoundError";
  }
}

export function problem(status: number, title: string, detail?: string, extra?: Record<string, unknown>) {
  return Response.json(
    { type: "about:blank", title, status, ...(detail ? { detail } : {}), ...extra },
    { status, headers: { "content-type": "application/problem+json" } },
  );
}

/** Map errors thrown by services to HTTP responses. Unknown errors become 500 without leaking details. */
export function toProblem(error: unknown): Response {
  if (error instanceof NotFoundError) return problem(404, "Not Found", error.message);
  console.error(error);
  return problem(500, "Internal Server Error");
}

/** Parse a positive integer route parameter, or return null. */
export function parseId(raw: string): number | null {
  const id = Number(raw);
  return Number.isInteger(id) && id > 0 ? id : null;
}

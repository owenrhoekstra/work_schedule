import { ApiError } from "@/composables/useApi";

// Ninja 422 body: { detail: [{ loc: ["body", "payload", "name"], msg }] }
// Returns [field, message] pairs (field = last element of loc).
export function fieldErrorsFromApi(data: unknown): Array<[string, string]> {
  const detail = (data as { detail?: unknown } | undefined)?.detail;
  if (!Array.isArray(detail)) return [];
  return detail.flatMap((d): Array<[string, string]> => {
    const loc = (d as { loc?: unknown })?.loc;
    const msg = (d as { msg?: unknown })?.msg;
    if (!Array.isArray(loc) || typeof msg !== "string") return [];
    return [[String(loc[loc.length - 1]), msg]];
  });
}

/** Human message for any failed settings action. */
export function apiMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.kind === "network" || e.kind === "timeout") {
      return "Can't reach the server. Check your connection and try again.";
    }
    if (e.isForbidden) return "You don't have permission to do that.";
    // 400/404/409 carry a deliberate server message (e.g. "Remove all members first").
    if ([400, 404, 409].includes(e.status) && e.message) return e.message;
  }
  return "Something went wrong. Please try again.";
}

// Shared helpers for the fixture backends that remain (teams, titles,
// employees, members, profile). Company is on the real API now, so its
// fixture is gone. Delete this file when the last fixture goes.
import { ApiError } from "@/composables/useApi";

export const fakeDelay = (ms = 350) => new Promise<void>((resolve) => setTimeout(resolve, ms));

// Mimics Django Ninja's 422 body so the form's error mapping is
// exercised against the real shape.
export function validationError(field: string, msg: string) {
  return new ApiError(422, "Validation error", "http", {
    detail: [{ type: "value_error", loc: ["body", "payload", field], msg }],
  });
}

// Fixture backend for the no-endpoints phase. Delete this file once the
// real endpoints exist; the SWAP comments in each query file mark the
// only lines that change.
import { ApiError } from "@/composables/useApi";
import type { Company, CompanyUpdate } from "@/types/Settings/company";

export const fakeDelay = (ms = 350) => new Promise<void>((resolve) => setTimeout(resolve, ms));

// Mimics Django Ninja's 422 body so the form's error mapping is
// exercised against the real shape.
export function validationError(field: string, msg: string) {
  return new ApiError(422, "Validation error", "http", {
    detail: [{ type: "value_error", loc: ["body", "payload", field], msg }],
  });
}

// The real server derives a slug from the name and rejects collisions.
// Stand-in so the "name already in use" path can be exercised.
const slugOf = (s: string) =>
  s
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");

const companies: Record<string, Company> = {};

export function fixtureCompany(id: string): Company {
  return (companies[id] ??= {
    id,
    name: "Demo Company",
    allow_member_view_all: true,
  });
}

export function saveFixtureCompany(id: string, patch: CompanyUpdate): Company {
  const name = patch.name.trim();
  if (!name) throw validationError("name", "Company name is required.");
  const slug = slugOf(name);
  if (!slug) throw validationError("name", "Use at least one letter or number.");
  // Try the name "taken" to see a server-side field error.
  if (slug === "taken") throw validationError("name", "That name is already in use.");
  const next: Company = { ...fixtureCompany(id), ...patch, name };
  companies[id] = next;
  return { ...next };
}

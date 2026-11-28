import { ApiError } from "@/composables/useApi";
import { validationError } from "@/queries/Settings/fixtures";
import type { Title } from "@/types/Settings/titles";

interface Rec extends Title {
  inUse: number; // employees using it; server-side fact, not sent to the client
}

const recs = new Map<string, Rec>();
let seq = 0;
const nid = () => `title-${++seq}`;
for (const [name, inUse] of [
  ["Dr.", 2],
  ["Ms.", 0],
  ["Mr.", 0],
] as const) {
  const id = nid();
  recs.set(id, { id, name, inUse });
}

const toTitle = ({ id, name }: Rec): Title => ({ id, name });
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

function checkName(raw: string, others: string[]): string {
  const name = raw.trim();
  if (!name) throw validationError("name", "Title is required.");
  if (others.some((o) => same(o, name))) {
    throw validationError("name", "A title with that name already exists.");
  }
  return name;
}

const rec = (id: string): Rec => {
  const r = recs.get(id);
  if (!r) throw new ApiError(404, "Title not found.");
  return r;
};

export const listTitles = (_companyId: string): Title[] => [...recs.values()].map(toTitle);

export function createTitle(_companyId: string, body: { name: string }): Title {
  const name = checkName(
    body.name,
    [...recs.values()].map((r) => r.name),
  );
  const r: Rec = { id: nid(), name, inUse: 0 };
  recs.set(r.id, r);
  return toTitle(r);
}

export function updateTitle(id: string, body: { name: string }): Title {
  const r = rec(id);
  r.name = checkName(
    body.name,
    [...recs.values()].filter((x) => x.id !== id).map((x) => x.name),
  );
  return toTitle(r);
}

export function deleteTitle(id: string): void {
  const r = rec(id);
  if (r.inUse > 0) {
    throw new ApiError(
      409,
      `${r.inUse} ${r.inUse === 1 ? "employee uses" : "employees use"} this title. Change theirs first.`,
    );
  }
  recs.delete(id);
}

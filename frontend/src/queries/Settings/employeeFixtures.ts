// ids emp-1..emp-8 match teamFixtures, so team assignments made on the
// Teams page show up here as Team/Role. emp-8 is on no team on purpose.

import { validationError } from "@/queries/Settings/fixtures";
import { defaultAssignment, registerEmployee } from "@/queries/Settings/teamFixtures";
import type { Employee, EmployeeCreate, EmployeeStatus } from "@/types/Settings/employee";

interface Rec {
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  title: string | null;
  start_date: string;
  last_day: string | null;
  is_active: boolean;
}

const rec = (
  n: number,
  first: string,
  last: string,
  email: string,
  title: string | null,
  start: string,
  lastDay: string | null = null,
): Rec => ({
  id: `emp-${n}`,
  first_name: first,
  last_name: last,
  email,
  title,
  start_date: start,
  last_day: lastDay,
  is_active: lastDay === null,
});

const recs: Rec[] = [
  rec(1, "Ada", "Okafor", "ada@example.com", "Dr.", "2026-01-05"),
  rec(2, "Ben", "Tremblay", "ben@example.com", "Mr.", "2025-06-16"),
  rec(3, "Chloé", "Martin", "chloe@example.com", "Ms.", "2025-09-01"),
  rec(4, "Dev", "Patel", "dev@example.com", "Mr.", "2024-11-18"),
  rec(5, "Elena", "Rossi", "elena@example.com", "Ms.", "2023-03-06"),
  rec(6, "Farid", "Haddad", "farid@example.com", null, "2025-02-10"),
  rec(7, "Grace", "Lee", "grace@example.com", null, "2024-08-26"),
  rec(8, "Hiro", "Tanaka", "hiro@example.com", null, "2026-10-19"),
  rec(9, "Ivan", "Petrov", "ivan@example.com", "Mr.", "2025-03-10", "2026-09-30"),
  rec(10, "Julia", "Santos", "julia@example.com", "Ms.", "2023-05-01", "2026-06-12"),
];

const toEmployee = (r: Rec): Employee => {
  const a = defaultAssignment(r.id);
  return {
    ...r,
    team_name: a?.team_name ?? null,
    role_name: a?.role_name ?? null,
  };
};

export const listEmployees = (status: EmployeeStatus): Employee[] =>
  recs.filter((r) => r.is_active === (status === "active")).map(toEmployee);

export function createEmployee(body: EmployeeCreate): Employee {
  const first = body.first_name.trim();
  const last = body.last_name.trim();
  const email = body.email.trim();
  if (!first) throw validationError("first_name", "First name is required.");
  if (!last) throw validationError("last_name", "Last name is required.");
  if (!email) throw validationError("email", "Email is required.");
  if (!/^\S+@\S+\.\S+$/.test(email)) throw validationError("email", "Enter a valid email address.");
  if (recs.some((r) => r.email.toLowerCase() === email.toLowerCase())) {
    throw validationError("email", "An employee with that email already exists.");
  }
  if (!body.start_date) throw validationError("start_date", "Choose a start date.");

  // Titles are on the real API now (titleFixtures is gone). This fixture
  // is about to be replaced by the real API in the Employees commit; until
  // then, pass title_id through as the display string. Employees created
  // in the interim will show their title as a raw UUID — cosmetic,
  // transient. The real API resolves title_id → Title.name server-side.
  let title: string | null = null;
  if (body.title_id) {
    title = body.title_id;
  }

  const r: Rec = {
    id: `emp-${recs.length + 1}`,
    first_name: first,
    last_name: last,
    email,
    title,
    start_date: body.start_date,
    last_day: null,
    is_active: true,
  };
  recs.push(r);
  registerEmployee({ id: r.id, name: `${first} ${last}` });
  return toEmployee(r);
}

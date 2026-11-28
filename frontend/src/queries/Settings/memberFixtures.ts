// ids usr-1..usr-5 match the team admin picker in teamFixtures; emp ids
// match employeeFixtures.
import { ApiError } from "@/composables/useApi";
import type { CompanyMember, MemberRole, MemberStatus } from "@/types/Settings/member";

const m = (
  n: number,
  name: string,
  email: string,
  status: MemberStatus,
  role: MemberRole,
  employee: number | null,
  requested: string | null = null,
): CompanyMember => ({
  user_id: `usr-${n}`,
  name,
  email,
  status,
  role,
  employee_id: employee === null ? null : `emp-${employee}`,
  requested_at: requested,
});

const recs: CompanyMember[] = [
  m(1, "Ada Okafor", "ada@example.com", "active", "admin", 1),
  m(2, "Elena Rossi", "elena@example.com", "active", "admin", 5),
  m(3, "Grace Lee", "grace@example.com", "active", "member", 7),
  m(4, "Hiro Tanaka", "hiro@example.com", "active", "member", 8),
  m(5, "Ines Costa", "ines@example.com", "active", "member", null),
  m(6, "Jonah Weiss", "jonah@example.com", "pending", "member", null, "2026-11-26"),
  m(7, "Priya Nair", "priya@example.com", "pending", "member", null, "2026-11-27"),
];

const find = (userId: string): CompanyMember => {
  const x = recs.find((r) => r.user_id === userId);
  if (!x) throw new ApiError(404, "That person wasn't found.");
  return x;
};

export const listCompanyMembers = (_companyId: string): CompanyMember[] =>
  recs.map((r) => ({ ...r }));

export function approveMember(_companyId: string, userId: string): CompanyMember {
  const x = find(userId);
  if (x.status !== "pending") throw new ApiError(409, "That request was already handled.");
  x.status = "active";
  x.role = "member";
  x.requested_at = null;
  return { ...x };
}

export function rejectMember(_companyId: string, userId: string): void {
  const x = find(userId);
  if (x.status !== "pending") throw new ApiError(409, "That request was already handled.");
  recs.splice(recs.indexOf(x), 1);
}

export function grantCompanyAdmin(_companyId: string, userId: string): CompanyMember {
  const x = find(userId);
  if (x.status !== "active") {
    throw new ApiError(409, "Approve this person before making them an admin.");
  }
  x.role = "admin";
  return { ...x };
}

export function revokeCompanyAdmin(_companyId: string, userId: string): CompanyMember {
  const x = find(userId);
  if (x.role !== "admin") throw new ApiError(409, `${x.name} isn't an admin.`);
  const admins = recs.filter((r) => r.status === "active" && r.role === "admin");
  if (admins.length <= 1) throw new ApiError(409, "A company needs at least one admin.");
  x.role = "member";
  return { ...x };
}

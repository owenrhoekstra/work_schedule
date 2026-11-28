// Fixture backend for teams. Single global dataset (company scoping is
// the real server's job), with deterministic seed ids so a hard refresh
// on /settings/teams/<id>/ still resolves. State resets on reload.
import { ApiError } from "@/composables/useApi";
import { validationError } from "@/queries/Settings/fixtures";
import type {
  AssignMember,
  EmployeeOption,
  MoveRole,
  Team,
  TeamAdmin,
  TeamCreate,
  TeamMember,
  TeamRole,
  TeamUpdate,
  UpdateMemberRole,
  UserOption,
} from "@/types/Settings/teams";

const at = <T>(arr: readonly T[], i: number): T => arr[i] as T;

const EMPLOYEES: EmployeeOption[] = [
  { id: "emp-1", name: "Ada Okafor" },
  { id: "emp-2", name: "Ben Tremblay" },
  { id: "emp-3", name: "Chloé Martin" },
  { id: "emp-4", name: "Dev Patel" },
  { id: "emp-5", name: "Elena Rossi" },
  { id: "emp-6", name: "Farid Haddad" },
  { id: "emp-7", name: "Grace Lee" },
  { id: "emp-8", name: "Hiro Tanaka" },
];

const USERS: UserOption[] = [
  { id: "usr-1", name: "Ada Okafor", email: "ada@example.com" },
  { id: "usr-2", name: "Elena Rossi", email: "elena@example.com" },
  { id: "usr-3", name: "Grace Lee", email: "grace@example.com" },
  { id: "usr-4", name: "Hiro Tanaka", email: "hiro@example.com" },
  { id: "usr-5", name: "Ines Costa", email: "ines@example.com" },
];

interface Rec {
  id: string;
  name: string;
  allow_member_view_all: boolean;
  members: TeamMember[];
  admins: TeamAdmin[];
  roles: TeamRole[];
}

const recs = new Map<string, Rec>();
let seq = 0;
const nid = (prefix: string) => `${prefix}-${++seq}`;

function seedTeam(
  id: string,
  name: string,
  allow: boolean,
  roleNames: string[],
  members: Array<[emp: number, role: number | null]>,
  admins: number[],
) {
  const roles = roleNames.map((n, i) => ({
    id: nid("role"),
    name: n,
    position: i,
  }));
  recs.set(id, {
    id,
    name,
    allow_member_view_all: allow,
    roles,
    members: members.map(([e, r]) => ({
      employee_id: at(EMPLOYEES, e).id,
      name: at(EMPLOYEES, e).name,
      is_default: true,
      role_id: r === null ? null : at(roles, r).id,
      valid_from: "2026-01-05",
    })),
    admins: admins.map((u) => ({
      user_id: at(USERS, u).id,
      name: at(USERS, u).name,
      email: at(USERS, u).email,
    })),
  });
}
seedTeam(
  "team-kitchen",
  "Kitchen",
  true,
  ["Head Chef", "Line Cook", "Dishwasher"],
  [
    [0, 0],
    [1, 1],
    [2, 1],
    [3, 2],
  ],
  [0],
);
seedTeam(
  "team-front-house",
  "Front House",
  false,
  ["Host", "Server"],
  [
    [4, 0],
    [5, 1],
    [6, 1],
  ],
  [1],
);
seedTeam("team-bar", "Bar", false, [], [], []);

// --- helpers ------------------------------------------------------------

const rec = (id: string): Rec => {
  const r = recs.get(id);
  if (!r) throw new ApiError(404, "Team not found.");
  return r;
};
const toTeam = (r: Rec): Team => ({
  id: r.id,
  name: r.name,
  allow_member_view_all: r.allow_member_view_all,
  member_count: r.members.length,
});
const byName = <T extends { name: string }>(a: T, b: T) => a.name.localeCompare(b.name);
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

function checkTeamName(raw: string, others: string[]): string {
  const name = raw.trim();
  if (!name) throw validationError("name", "Team name is required.");
  if (others.some((o) => same(o, name))) {
    throw validationError("name", "A team with that name already exists.");
  }
  return name;
}

// --- teams --------------------------------------------------------------

export const listTeams = (_companyId: string): Team[] =>
  [...recs.values()].map(toTeam).sort(byName);

export const getTeam = (id: string): Team => toTeam(rec(id));

export function createTeam(_companyId: string, body: TeamCreate): Team {
  const name = checkTeamName(
    body.name,
    [...recs.values()].map((r) => r.name),
  );
  const r: Rec = {
    id: nid("team"),
    name,
    allow_member_view_all: body.allow_member_view_all,
    members: [],
    admins: [],
    roles: [],
  };
  recs.set(r.id, r);
  return toTeam(r);
}

export function updateTeam(id: string, body: TeamUpdate): Team {
  const r = rec(id);
  r.name = checkTeamName(
    body.name,
    [...recs.values()].filter((x) => x.id !== id).map((x) => x.name),
  );
  r.allow_member_view_all = body.allow_member_view_all;
  return toTeam(r);
}

export function deleteTeam(id: string): void {
  const r = rec(id);
  if (r.members.length > 0) {
    throw new ApiError(409, "Remove all members from this team before deleting it.");
  }
  recs.delete(id);
}

// --- members (EmployeeTeam) ----------------------------------------------

export const listMembers = (id: string): TeamMember[] =>
  rec(id)
    .members.map((m) => ({ ...m }))
    .sort(byName);

export function assignMember(id: string, body: AssignMember): TeamMember {
  const r = rec(id);
  const emp = EMPLOYEES.find((e) => e.id === body.employee_id);
  if (!emp) throw validationError("employee_id", "Choose an employee.");
  if (r.members.some((m) => m.employee_id === emp.id)) {
    throw validationError("employee_id", "Already on this team.");
  }
  if (!body.valid_from) throw validationError("valid_from", "Choose a start date.");
  if (body.is_default) {
    // One default team per employee.
    for (const other of recs.values()) {
      for (const m of other.members) if (m.employee_id === emp.id) m.is_default = false;
    }
  }
  const m: TeamMember = {
    employee_id: emp.id,
    name: emp.name,
    is_default: body.is_default,
    role_id: null,
    valid_from: body.valid_from,
  };
  r.members.push(m);
  return { ...m };
}

export function unassignMember(id: string, employeeId: string): void {
  const r = rec(id);
  if (!r.members.some((m) => m.employee_id === employeeId)) {
    throw new ApiError(404, "That employee isn't on this team.");
  }
  r.members = r.members.filter((m) => m.employee_id !== employeeId);
}

export function updateMemberRole(id: string, body: UpdateMemberRole): TeamMember {
  const r = rec(id);
  const m = r.members.find((x) => x.employee_id === body.employee_id);
  if (!m) throw new ApiError(404, "That employee isn't on this team.");
  if (body.role_id && !r.roles.some((role) => role.id === body.role_id)) {
    throw validationError("role_id", "That role doesn't exist.");
  }
  m.role_id = body.role_id;
  return { ...m };
}

// --- admins (TeamMembership) ---------------------------------------------

export const listAdmins = (id: string): TeamAdmin[] =>
  rec(id)
    .admins.map((a) => ({ ...a }))
    .sort(byName);

export function grantAdmin(id: string, userId: string): TeamAdmin {
  const r = rec(id);
  const user = USERS.find((u) => u.id === userId);
  if (!user) throw validationError("user_id", "Choose a person.");
  if (r.admins.some((a) => a.user_id === userId)) {
    throw validationError("user_id", "Already an admin of this team.");
  }
  const admin: TeamAdmin = {
    user_id: user.id,
    name: user.name,
    email: user.email,
  };
  r.admins.push(admin);
  return { ...admin };
}

export function revokeAdmin(id: string, userId: string): void {
  const r = rec(id);
  r.admins = r.admins.filter((a) => a.user_id !== userId);
}

// --- roles (TeamRole) -----------------------------------------------------

const sortedRoles = (r: Rec) => [...r.roles].sort((a, b) => a.position - b.position);
const renumber = (list: TeamRole[]) => list.forEach((role, i) => (role.position = i));

export const listRoles = (id: string): TeamRole[] => sortedRoles(rec(id)).map((x) => ({ ...x }));

export function createRole(id: string, body: { name: string }): TeamRole {
  const r = rec(id);
  const name = body.name.trim();
  if (!name) throw validationError("name", "Role name is required.");
  if (r.roles.some((x) => same(x.name, name))) {
    throw validationError("name", "This team already has a role with that name.");
  }
  const role: TeamRole = { id: nid("role"), name, position: r.roles.length };
  r.roles.push(role);
  return { ...role };
}

export function deleteRole(id: string, roleId: string): void {
  const r = rec(id);
  const inUse = r.members.filter((m) => m.role_id === roleId).length;
  if (inUse > 0) {
    throw new ApiError(
      409,
      `${inUse} ${inUse === 1 ? "member has" : "members have"} this role. Reassign them first.`,
    );
  }
  r.roles = r.roles.filter((x) => x.id !== roleId);
  renumber(sortedRoles(r));
}

export function moveRole(id: string, body: MoveRole): TeamRole[] {
  const r = rec(id);
  const list = sortedRoles(r);
  const from = list.findIndex((x) => x.id === body.role_id);
  if (from < 0) throw new ApiError(404, "Role not found.");
  const [moved] = list.splice(from, 1);
  list.splice(Math.max(0, Math.min(body.position, list.length)), 0, moved as TeamRole);
  renumber(list);
  r.roles = list;
  return list.map((x) => ({ ...x }));
}

// --- pickers ---------------------------------------------------------------

export const employeeOptions = (): EmployeeOption[] => EMPLOYEES.map((e) => ({ ...e }));
export const userOptions = (): UserOption[] => USERS.map((u) => ({ ...u }));

// --- used by employeeFixtures ------------------------------------------------

/** Make a newly created employee assignable in the team dialogs. */
export function registerEmployee(opt: EmployeeOption): void {
  EMPLOYEES.push(opt);
}

/** The employee's default team + role, for the Employees table. */
export function defaultAssignment(
  employeeId: string,
): { team_name: string; role_name: string | null } | null {
  for (const r of recs.values()) {
    const m = r.members.find((x) => x.employee_id === employeeId && x.is_default);
    if (m) {
      const role = m.role_id ? r.roles.find((x) => x.id === m.role_id) : undefined;
      return { team_name: r.name, role_name: role?.name ?? null };
    }
  }
  return null;
}

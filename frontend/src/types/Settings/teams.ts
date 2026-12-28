export interface Team {
  id: string;
  name: string;
  allow_member_view_all: boolean;
  member_count: number;
  position: number; // 0-based order within the company
}
export type TeamCreate = Omit<Team, "id" | "member_count" | "position">;
export type TeamUpdate = Partial<TeamCreate> & { position?: number };
export interface MoveTeam {
  team_id: string;
  position: number;
}

/** EmployeeTeam: an employee's assignment to a team. */
export interface TeamMember {
  employee_id: string;
  name: string;
  is_default: boolean;
  role_id: string | null;
  valid_from: string; // YYYY-MM-DD
}
export interface AssignMember {
  employee_id: string;
  is_default: boolean;
  valid_from: string;
}
export interface UpdateMemberRole {
  employee_id: string;
  role_id: string | null;
}

/** TeamMembership with role admin. */
export interface TeamAdmin {
  user_id: string;
  name: string;
  email: string;
}

export interface TeamRole {
  id: string;
  name: string;
  position: number; // 0-based order within the team
}
export interface MoveRole {
  role_id: string;
  position: number;
}

// Picker options
export interface EmployeeOption {
  id: string;
  name: string;
}
export interface UserOption {
  id: string;
  name: string;
  email: string;
}

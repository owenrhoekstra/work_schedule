export type EmployeeStatus = "active" | "former";

export interface Employee {
  id: string; // UUID; links to /schedule/employees/<id>/defaults/
  first_name: string;
  last_name: string;
  title: string | null; // title label, e.g. "Dr."
  email: string;
  team_name: string | null; // default team (null = not on a team)
  role_name: string | null; // role on the default team
  start_date: string; // YYYY-MM-DD
  last_day: string | null; // YYYY-MM-DD
  is_active: boolean;
}

// No team on create; teams are assigned separately.
export interface EmployeeCreate {
  first_name: string;
  last_name: string;
  email: string;
  start_date: string;
  title_id: string | null;
}

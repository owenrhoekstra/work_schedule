export type MemberStatus = "pending" | "active";
export type MemberRole = "admin" | "member";

export interface CompanyMember {
  user_id: string;
  name: string;
  email: string;
  status: MemberStatus;
  role: MemberRole;
  employee_id: string | null; // linked Employee, if one exists
  requested_at: string | null; // YYYY-MM-DD; pending only
}

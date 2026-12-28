import { queryOptions } from "@tanstack/vue-query";
import { useApi } from "@/composables/useApi";

export interface CompanyMembership {
  id: string;
  name: string;
  slug: string;
  role: string;
}

export interface TeamMembership {
  id: string;
  name: string;
  company_id: string;
  role: string;
}

export interface CompanyAdmin {
  status: boolean;
  company_id: string;
}

export interface TeamAdmin {
  status: boolean;
  team_id: string;
  company_id: string;
}

export interface CurrentUser {
  id: string;
  first_name: string;
  last_name: string;
  email: string;
  is_platform_admin: boolean;
  is_company_admin: CompanyAdmin[];
  is_team_admin: TeamAdmin[];
  permissions: string[];
  current_company_id: string | null;
  current_team_id: string | null;
  companies: CompanyMembership[];
  teams: TeamMembership[];
  available_scopes: string[];
}

export function isCompanyAdmin(me: CurrentUser): boolean {
  return (
    me.is_platform_admin ||
    me.is_company_admin.some((c) => c.status && c.company_id === me.current_company_id)
  );
}

export function isAnyAdmin(me: CurrentUser): boolean {
  return (
    isCompanyAdmin(me) ||
    me.is_team_admin.some((t) => t.status && t.company_id === me.current_company_id)
  );
}

export function canManageTeam(me: CurrentUser, teamId: string): boolean {
  return isCompanyAdmin(me) || me.is_team_admin.some((t) => t.status && t.team_id === teamId);
}

// /me carries permissions + company context. 30s staleness means a
// company switch or deactivation surfaces within half a minute without
// hammering the endpoint on every navigation.
export const meQueryOptions = () =>
  queryOptions({
    queryKey: ["me"],
    queryFn: async () => {
      const me = await useApi().get<CurrentUser>("/me/");
      // Access to the chosen company ended: only an explicit pick recovers.
      if (!me.current_company_id && me.companies.length > 0) {
        window.location.assign("/accounts/company-picker/");
      }
      return me;
    },
    staleTime: 30_000,
  });

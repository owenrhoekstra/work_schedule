import { queryOptions } from "@tanstack/vue-query";
import { request } from "@/composables/useApi";
import type { CompanyMember } from "@/types/Settings/member";
import type { EmployeeOption, UserOption } from "@/types/Settings/teams";

// Picker options for the assign/grant dialogs. Both real endpoints now;
// the fixture layer is gone.

export function employeeOptionsQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: ["employee-options", companyId ?? ""] as const,
    queryFn: () => request<EmployeeOption[]>("/employees/options/"),
    enabled: !!companyId,
    staleTime: 60_000,
  });
}

// No dedicated users/options endpoint — derive from the memberships
// list, filter to active server-side once the API supports it.
// (Today the memberships endpoint returns active + pending; filter
// client-side.)
export function userOptionsQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: ["user-options", companyId ?? ""] as const,
    queryFn: async (): Promise<UserOption[]> => {
      const members = await request<CompanyMember[]>(`/companies/${companyId}/memberships/`);
      return members
        .filter((m) => m.status === "active")
        .map((m) => ({ id: m.user_id, name: m.name, email: m.email }));
    },
    enabled: !!companyId,
    staleTime: 60_000,
  });
}

import { queryOptions } from "@tanstack/vue-query";
import { fakeDelay } from "@/queries/Settings/fixtures";
import * as fx from "@/queries/Settings/teamFixtures";

// Company-wide option lists for the assign/grant dialogs.
// Full lists for now; switch to search-as-you-type if companies get big.

export function employeeOptionsQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: ["employee-options", companyId ?? ""] as const,
    // SWAP: request<EmployeeOption[]>("/employees/")  (active only)
    queryFn: async () => {
      await fakeDelay();
      return fx.employeeOptions();
    },
    enabled: !!companyId,
    staleTime: 60_000,
  });
}

export function userOptionsQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: ["user-options", companyId ?? ""] as const,
    // SWAP: request<UserOption[]>(`/companies/${companyId}/memberships/`)  (active members)
    queryFn: async () => {
      await fakeDelay();
      return fx.userOptions();
    },
    enabled: !!companyId,
    staleTime: 60_000,
  });
}

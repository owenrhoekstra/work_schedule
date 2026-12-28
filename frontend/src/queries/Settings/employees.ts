import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { request } from "@/composables/useApi";
import type {
  Employee,
  EmployeeCreate,
  EmployeeReactivate,
  EmployeeReactivateResult,
  EmployeeStatus,
} from "@/types/Settings/employee";

export const employeeKeys = {
  list: (companyId: string, status: EmployeeStatus) => ["employees", companyId, status] as const,
};

// Status is a server-side filter; search and sort happen in the browser.
// Company is in the cache key because the response is tenant-scoped —
// switching companies must fetch fresh, not reuse the previous
// company's roster.
export function employeesQueryOptions(companyId: string | null, status: EmployeeStatus) {
  return queryOptions({
    queryKey: employeeKeys.list(companyId ?? "", status),
    queryFn: () => request<Employee[]>(`/employees/?status=${status}`),
    enabled: !!companyId,
    staleTime: 30_000,
  });
}

export function useCreateEmployee() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: EmployeeCreate) =>
      request<Employee>("/employees/", { method: "POST", body }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["employees"] }),
        qc.invalidateQueries({ queryKey: ["employee-options"] }),
        qc.invalidateQueries({ queryKey: ["week"] }),
        // A linked account gets a pending membership.
        qc.invalidateQueries({ queryKey: ["members"] }),
      ]),
  });
}

export function useReactivateEmployee() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: EmployeeReactivate }) =>
      request<EmployeeReactivateResult>(`/employees/${id}/reactivate/`, {
        method: "POST",
        body,
      }),
    // They move from the Former list to Active, show up on the schedule,
    // and reappear in the pickers.
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["employees"] }),
        qc.invalidateQueries({ queryKey: ["employee-options"] }),
        qc.invalidateQueries({ queryKey: ["week"] }),
        // Removing teams closes their links, which changes team rosters and
        // each team's member count.
        qc.invalidateQueries({ queryKey: ["team"] }),
        qc.invalidateQueries({ queryKey: ["teams"] }),
        // Reactivating a linked account can restore its membership.
        qc.invalidateQueries({ queryKey: ["members"] }),
        qc.invalidateQueries({ queryKey: ["user-options"] }),
      ]),
  });
}

import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { request } from "@/composables/useApi";
import type { Employee, EmployeeCreate, EmployeeStatus } from "@/types/Settings/employee";

export const employeeKeys = {
  list: (status: EmployeeStatus) => ["employees", status] as const,
};

// Status is a server-side filter; search and sort happen in the browser
// (one fetch per status is plenty at this scale).
export function employeesQueryOptions(status: EmployeeStatus) {
  return queryOptions({
    queryKey: employeeKeys.list(status),
    queryFn: () => request<Employee[]>(`/employees/?status=${status}`),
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
      ]),
  });
}

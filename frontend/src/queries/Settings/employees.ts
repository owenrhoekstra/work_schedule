import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import * as fx from "@/queries/Settings/employeeFixtures";
import { fakeDelay } from "@/queries/Settings/fixtures";
import type { EmployeeCreate, EmployeeStatus } from "@/types/Settings/employee";

export const employeeKeys = {
  list: (status: EmployeeStatus) => ["employees", status] as const,
};

const call = async <T>(fn: () => T): Promise<T> => {
  await fakeDelay();
  return fn();
};

// Status is a server-side filter; search and sort happen in the browser
// (one fetch per status is plenty at this scale).
export function employeesQueryOptions(status: EmployeeStatus) {
  return queryOptions({
    queryKey: employeeKeys.list(status),
    // SWAP: request<Employee[]>("/employees/", { query: { status } })
    queryFn: () => call(() => fx.listEmployees(status)),
    staleTime: 30_000,
  });
}

export function useCreateEmployee() {
  const qc = useQueryClient();
  return useMutation({
    // SWAP: request<Employee>("/employees/", { method: "POST", body })
    mutationFn: (body: EmployeeCreate) => call(() => fx.createEmployee(body)),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["employees"] }),
        qc.invalidateQueries({ queryKey: ["employee-options"] }), // team assign picker
      ]),
  });
}

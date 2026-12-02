import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { request } from "@/composables/useApi";
import { meQueryOptions } from "@/queries/me";
import type { Company, CompanyUpdate } from "@/types/Settings/company";

export const companyKeys = {
  detail: (id: string) => ["company", id] as const,
};

export function companyQueryOptions(id: string | null) {
  return queryOptions({
    queryKey: companyKeys.detail(id ?? ""),
    queryFn: () => request<Company>(`/companies/${id}/`),
    enabled: !!id,
    staleTime: 60_000,
  });
}

export function useUpdateCompany(id: MaybeRefOrGetter<string | null>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CompanyUpdate) =>
      request<Company>(`/companies/${toValue(id)}/`, { method: "PATCH", body }),
    onSuccess: (company) => {
      qc.setQueryData(companyKeys.detail(company.id), company);
      // Company name shows up in /me/ (picker, menu), so refresh it.
      void qc.invalidateQueries({ queryKey: meQueryOptions().queryKey });
    },
  });
}

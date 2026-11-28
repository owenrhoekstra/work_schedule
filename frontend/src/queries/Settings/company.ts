import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { meQueryOptions } from "@/queries/me";
import { fakeDelay, fixtureCompany, saveFixtureCompany } from "@/queries/Settings/fixtures";
import type { Company, CompanyUpdate } from "@/types/Settings/company";

export const companyKeys = {
  detail: (id: string) => ["company", id] as const,
};

async function fetchCompany(id: string): Promise<Company> {
  // SWAP: return request<Company>(`/companies/${id}/`);
  await fakeDelay();
  return { ...fixtureCompany(id) };
}

async function patchCompany(id: string, body: CompanyUpdate): Promise<Company> {
  // SWAP: return request<Company>(`/companies/${id}/`, { method: "PATCH", body });
  await fakeDelay();
  return saveFixtureCompany(id, body);
}

export function companyQueryOptions(id: string | null) {
  return queryOptions({
    queryKey: companyKeys.detail(id ?? ""),
    queryFn: () => fetchCompany(id as string),
    enabled: !!id,
    staleTime: 60_000,
  });
}

export function useUpdateCompany(id: MaybeRefOrGetter<string | null>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CompanyUpdate) => patchCompany(toValue(id) as string, body),
    onSuccess: (company) => {
      qc.setQueryData(companyKeys.detail(company.id), company);
      // Company name shows up in /me/ (picker, menu), so refresh it.
      void qc.invalidateQueries({ queryKey: meQueryOptions().queryKey });
    },
  });
}

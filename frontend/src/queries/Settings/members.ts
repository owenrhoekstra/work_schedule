import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { request } from "@/composables/useApi";
import { meQueryOptions } from "@/queries/me";
import type { CompanyMember } from "@/types/Settings/member";

export const memberKeys = {
  list: (companyId: string) => ["members", companyId] as const,
};

// Active and pending together; the UI splits them.
export function membersQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: memberKeys.list(companyId ?? ""),
    queryFn: () => request<CompanyMember[]>(`/companies/${companyId}/memberships/`),
    enabled: !!companyId,
    staleTime: 30_000,
  });
}

type Cid = MaybeRefOrGetter<string | null>;

// `refreshMe`: admin changes can alter the current user's own permissions
// (if they revoked their own admin status).
function useMemberMutation<R>(
  companyId: Cid,
  action: "approve" | "reject" | "grant-admin" | "revoke-admin",
  opts: { refreshMe?: boolean } = {},
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      request<R>(`/companies/${toValue(companyId)}/memberships/${userId}/${action}/`, {
        method: "POST",
      }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["members"] }),
        opts.refreshMe ? qc.invalidateQueries({ queryKey: meQueryOptions().queryKey }) : null,
      ]),
  });
}

export const useApproveMember = (c: Cid) => useMemberMutation<CompanyMember>(c, "approve");

export const useRejectMember = (c: Cid) => useMemberMutation<void>(c, "reject");

export const useGrantCompanyAdmin = (c: Cid) =>
  useMemberMutation<CompanyMember>(c, "grant-admin", { refreshMe: true });

export const useRevokeCompanyAdmin = (c: Cid) =>
  useMemberMutation<CompanyMember>(c, "revoke-admin", { refreshMe: true });

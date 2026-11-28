import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { meQueryOptions } from "@/queries/me";
import { fakeDelay } from "@/queries/Settings/fixtures";
import * as fx from "@/queries/Settings/memberFixtures";

export const memberKeys = {
  list: (companyId: string) => ["members", companyId] as const,
};

const call = async <T>(fn: () => T): Promise<T> => {
  await fakeDelay();
  return fn();
};

// Active and pending together; the UI splits them.
export function membersQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: memberKeys.list(companyId ?? ""),
    // SWAP: request<CompanyMember[]>(`/companies/${companyId}/memberships/`)
    queryFn: () => call(() => fx.listCompanyMembers(companyId as string)),
    enabled: !!companyId,
    staleTime: 30_000,
  });
}

type Cid = MaybeRefOrGetter<string | null>;

// `refreshMe`: admin changes can alter the current user's own permissions.
function useMemberMutation<R>(
  companyId: Cid,
  fn: (companyId: string, userId: string) => R,
  opts: { refreshMe?: boolean } = {},
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) => call(() => fn(toValue(companyId) as string, userId)),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["members"] }),
        opts.refreshMe ? qc.invalidateQueries({ queryKey: meQueryOptions().queryKey }) : null,
      ]),
  });
}

// SWAP: POST /companies/<id>/memberships/<uid>/approve/
export const useApproveMember = (c: Cid) => useMemberMutation(c, fx.approveMember);
// SWAP: POST /companies/<id>/memberships/<uid>/reject/
export const useRejectMember = (c: Cid) => useMemberMutation(c, fx.rejectMember);
// SWAP: POST /companies/<id>/memberships/<uid>/grant-admin/
export const useGrantCompanyAdmin = (c: Cid) =>
  useMemberMutation(c, fx.grantCompanyAdmin, { refreshMe: true });
// SWAP: POST /companies/<id>/memberships/<uid>/revoke-admin/
export const useRevokeCompanyAdmin = (c: Cid) =>
  useMemberMutation(c, fx.revokeCompanyAdmin, { refreshMe: true });

import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { fakeDelay } from "@/queries/Settings//fixtures";
import * as fx from "@/queries/Settings//titleFixtures";

export const titleKeys = {
  list: (companyId: string) => ["titles", companyId] as const,
};

const call = async <T>(fn: () => T): Promise<T> => {
  await fakeDelay();
  return fn();
};

export function titlesQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: titleKeys.list(companyId ?? ""),
    // SWAP: request<Title[]>(`/companies/${companyId}/titles/`)
    queryFn: () => call(() => fx.listTitles(companyId as string)),
    enabled: !!companyId,
    staleTime: 60_000,
  });
}

// Titles also appear on employee rows, so refresh those too.
function useTitleMutation<V, R>(
  companyId: MaybeRefOrGetter<string | null>,
  fn: (companyId: string, v: V) => R,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: V) => call(() => fn(toValue(companyId) as string, v)),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["titles"] });
      void qc.invalidateQueries({ queryKey: ["employees"] });
    },
  });
}

type Cid = MaybeRefOrGetter<string | null>;

// SWAP: POST /companies/<id>/titles/
export const useCreateTitle = (c: Cid) => useTitleMutation(c, fx.createTitle);
// SWAP: PATCH /companies/<id>/titles/<tid>/
export const useUpdateTitle = (c: Cid) =>
  useTitleMutation(c, (_cid, v: { id: string; name: string }) => fx.updateTitle(v.id, v));
// SWAP: DELETE /companies/<id>/titles/<tid>/
export const useDeleteTitle = (c: Cid) =>
  useTitleMutation(c, (_cid, id: string) => fx.deleteTitle(id));

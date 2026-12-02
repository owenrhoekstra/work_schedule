import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { request } from "@/composables/useApi";
import type { Title } from "@/types/Settings/titles";

export const titleKeys = {
  list: (companyId: string) => ["titles", companyId] as const,
};

export function titlesQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: titleKeys.list(companyId ?? ""),
    queryFn: () => request<Title[]>(`/companies/${companyId}/titles/`),
    enabled: !!companyId,
    staleTime: 60_000,
  });
}

// Titles also appear on employee rows, so refresh those too.
function useTitleMutation<V, R>(
  companyId: MaybeRefOrGetter<string | null>,
  fn: (companyId: string, v: V) => Promise<R>,
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: V) => fn(toValue(companyId) as string, v),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["titles"] });
      void qc.invalidateQueries({ queryKey: ["employees"] });
    },
  });
}

type Cid = MaybeRefOrGetter<string | null>;

export const useCreateTitle = (c: Cid) =>
  useTitleMutation(c, (cid, v: { name: string }) =>
    request<Title>(`/companies/${cid}/titles/`, { method: "POST", body: v }),
  );

export const useUpdateTitle = (c: Cid) =>
  useTitleMutation(c, (cid, v: { id: string; name: string }) =>
    request<Title>(`/companies/${cid}/titles/${v.id}/`, {
      method: "PATCH",
      body: { name: v.name },
    }),
  );

export const useDeleteTitle = (c: Cid) =>
  useTitleMutation(c, (cid, id: string) =>
    request<void>(`/companies/${cid}/titles/${id}/`, { method: "DELETE" }),
  );

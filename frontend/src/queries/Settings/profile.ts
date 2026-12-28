import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { request } from "@/composables/useApi";
import { queryClient } from "@/lib/queryClient";
import { type CurrentUser, meQueryOptions } from "@/queries/me";
import type { Profile, ProfileUpdate } from "@/types/Settings/profile";

export const profileKeys = { detail: ["profile"] as const };

// Profile is a slice of /me/. Read from the me cache to avoid a
// duplicate /me/ request when the router guard already primed it.
// If me isn't cached (direct nav without guard), fetch /me/ once.
//
// Uses the queryClient singleton (not useQueryClient) because queryFn
// runs outside the component setup context.
export function profileQueryOptions() {
  return queryOptions({
    queryKey: profileKeys.detail,
    queryFn: async (): Promise<Profile> => {
      const me = queryClient.getQueryData<CurrentUser>(meQueryOptions().queryKey);
      if (me) {
        return {
          first_name: me.first_name,
          last_name: me.last_name,
          email: me.email,
        };
      }
      const resp = await request<CurrentUser>("/me/");
      return {
        first_name: resp.first_name,
        last_name: resp.last_name,
        email: resp.email,
      };
    },
    staleTime: 60_000,
  });
}

export function useUpdateProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProfileUpdate) => request<Profile>("/me/", { method: "PATCH", body }),
    onSuccess: (profile) => {
      qc.setQueryData(profileKeys.detail, profile);
      // Your name also appears on the schedule, rosters and pickers.
      for (const key of [
        "week",
        "employee",
        "employees",
        "employee-options",
        "team",
        "members",
        "user-options",
      ]) {
        void qc.invalidateQueries({ queryKey: [key] });
      }
      // Sync the MenuBar greeting. Email flows back unchanged (PATCH
      // doesn't accept it, but the response includes it so we keep the
      // cache coherent).
      qc.setQueryData<CurrentUser>(meQueryOptions().queryKey, (me) =>
        me
          ? {
              ...me,
              first_name: profile.first_name,
              last_name: profile.last_name,
              email: profile.email,
            }
          : me,
      );
    },
  });
}

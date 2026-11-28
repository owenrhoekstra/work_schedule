import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type CurrentUser, meQueryOptions } from "@/queries/me";
import { fakeDelay } from "@/queries/Settings/fixtures";
import * as fx from "@/queries/Settings/profileFixtures";
import type { ProfileUpdate } from "@/types/Settings/profile";

export const profileKeys = { detail: ["profile"] as const };

const call = async <T>(fn: () => T): Promise<T> => {
  await fakeDelay();
  return fn();
};

export function profileQueryOptions() {
  return queryOptions({
    queryKey: profileKeys.detail,
    // SWAP: request<Profile>("/me/")  (add `email` to MeResponse, or expose a profile endpoint)
    queryFn: () => call(() => fx.getProfile()),
    staleTime: 60_000,
  });
}

export function useUpdateProfile() {
  const qc = useQueryClient();
  return useMutation({
    // SWAP: request<Profile>("/me/", { method: "PATCH", body })
    mutationFn: (body: ProfileUpdate) => call(() => fx.saveProfile(body)),
    onSuccess: (profile) => {
      qc.setQueryData(profileKeys.detail, profile);
      // Keep the menu greeting in sync. SWAP: replace this with
      // qc.invalidateQueries({ queryKey: meQueryOptions().queryKey }) once /me/ is real.
      qc.setQueryData<CurrentUser>(meQueryOptions().queryKey, (me) =>
        me ? { ...me, first_name: profile.first_name, last_name: profile.last_name } : me,
      );
    },
  });
}

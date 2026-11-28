// Seeds names from the real /me/ response so the menu greeting matches;
// email is a placeholder because /me/ doesn't return one yet.
import { queryClient } from "@/lib/queryClient";
import { type CurrentUser, meQueryOptions } from "@/queries/me";
import { validationError } from "@/queries/Settings/fixtures";
import type { Profile, ProfileUpdate } from "@/types/Settings/profile";

let saved: ProfileUpdate | null = null;

export function getProfile(): Profile {
  const me = queryClient.getQueryData<CurrentUser>(meQueryOptions().queryKey);
  return {
    first_name: saved?.first_name ?? me?.first_name ?? "",
    last_name: saved?.last_name ?? me?.last_name ?? "",
    email: "you@example.com",
  };
}

export function saveProfile(body: ProfileUpdate): Profile {
  const first = body.first_name.trim();
  const last = body.last_name.trim();
  if (!first) throw validationError("first_name", "First name is required.");
  if (!last) throw validationError("last_name", "Last name is required.");
  saved = { first_name: first, last_name: last };
  return getProfile();
}

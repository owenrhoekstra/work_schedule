export interface Profile {
  first_name: string;
  last_name: string;
  email: string; // read-only here
}
export type ProfileUpdate = Pick<Profile, "first_name" | "last_name">;

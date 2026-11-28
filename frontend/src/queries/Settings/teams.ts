import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { ApiError } from "@/composables/useApi";
import { fakeDelay } from "@/queries/Settings/fixtures";
import * as fx from "@/queries/Settings/teamFixtures";
import type { TeamCreate, TeamUpdate } from "@/types/Settings/teams";

// Every key for one team starts with ["team", id], so
// invalidateQueries({ queryKey: ["team", id] }) refreshes detail,
// members, admins and roles in one call.
export const teamKeys = {
  list: (companyId: string) => ["teams", companyId] as const,
  detail: (id: string) => ["team", id] as const,
  members: (id: string) => ["team", id, "employees"] as const,
  admins: (id: string) => ["team", id, "memberships"] as const,
  roles: (id: string) => ["team", id, "roles"] as const,
};

// Fixture plumbing. Every SWAP comment below replaces one `call(...)`.
const call = async <T>(fn: () => T): Promise<T> => {
  await fakeDelay();
  return fn();
};

// --- queries ----------------------------------------------------------------

export function teamsQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: teamKeys.list(companyId ?? ""),
    // SWAP: request<Team[]>(`/companies/${companyId}/teams/`)
    queryFn: () => call(() => fx.listTeams(companyId as string)),
    enabled: !!companyId,
    staleTime: 30_000,
  });
}

export function teamQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.detail(id),
    // SWAP: request<Team>(`/teams/${id}/`)
    queryFn: () => call(() => fx.getTeam(id)),
    staleTime: 30_000,
    retry: (count, e) => !(e instanceof ApiError && e.status === 404) && count < 2,
  });
}

export function teamMembersQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.members(id),
    // SWAP: request<TeamMember[]>(`/teams/${id}/employees/`)
    queryFn: () => call(() => fx.listMembers(id)),
    staleTime: 30_000,
  });
}

export function teamAdminsQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.admins(id),
    // SWAP: request<TeamAdmin[]>(`/teams/${id}/memberships/`)
    queryFn: () => call(() => fx.listAdmins(id)),
    staleTime: 30_000,
  });
}

export function teamRolesQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.roles(id),
    // SWAP: request<TeamRole[]>(`/teams/${id}/roles/`)
    queryFn: () => call(() => fx.listRoles(id)),
    staleTime: 30_000,
  });
}

// --- team-level mutations ----------------------------------------------------

export function useCreateTeam(companyId: MaybeRefOrGetter<string | null>) {
  const qc = useQueryClient();
  return useMutation({
    // SWAP: request<Team>(`/companies/${id}/teams/`, { method: "POST", body })
    mutationFn: (body: TeamCreate) => call(() => fx.createTeam(toValue(companyId) as string, body)),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["teams"] }),
  });
}

export function useUpdateTeam() {
  const qc = useQueryClient();
  return useMutation({
    // SWAP: request<Team>(`/teams/${id}/`, { method: "PATCH", body })
    mutationFn: ({ id, body }: { id: string; body: TeamUpdate }) =>
      call(() => fx.updateTeam(id, body)),
    onSuccess: (team) => {
      qc.setQueryData(teamKeys.detail(team.id), team);
      return qc.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useDeleteTeam() {
  const qc = useQueryClient();
  return useMutation({
    // SWAP: request(`/teams/${id}/`, { method: "DELETE" })
    mutationFn: (id: string) => call(() => fx.deleteTeam(id)),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["teams"] }),
  });
}

// --- per-team mutations -------------------------------------------------------

// `counts`: also refresh the team list (member counts) and the schedule
// roster (["week"]), for changes that alter who is on a team.
function useTeamMutation<V, R>(
  teamId: MaybeRefOrGetter<string>,
  fn: (id: string, v: V) => R,
  opts: { counts?: boolean } = {},
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: V) => call(() => fn(toValue(teamId), v)),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["team", toValue(teamId)] });
      if (opts.counts) {
        void qc.invalidateQueries({ queryKey: ["teams"] });
        void qc.invalidateQueries({ queryKey: ["week"] });
      }
    },
  });
}

type Id = MaybeRefOrGetter<string>;

// SWAP: POST   /teams/<id>/employees/
export const useAssignMember = (id: Id) => useTeamMutation(id, fx.assignMember, { counts: true });
// SWAP: DELETE /teams/<id>/employees/<eid>/
export const useUnassignMember = (id: Id) =>
  useTeamMutation(id, fx.unassignMember, { counts: true });
// SWAP: PATCH  /teams/<id>/employees/<eid>/
export const useUpdateMemberRole = (id: Id) => useTeamMutation(id, fx.updateMemberRole);
// SWAP: POST   /teams/<id>/memberships/
export const useGrantAdmin = (id: Id) => useTeamMutation(id, fx.grantAdmin);
// SWAP: DELETE /teams/<id>/memberships/<uid>/
export const useRevokeAdmin = (id: Id) => useTeamMutation(id, fx.revokeAdmin);
// SWAP: POST   /teams/<id>/roles/
export const useCreateRole = (id: Id) => useTeamMutation(id, fx.createRole);
// SWAP: DELETE /teams/<id>/roles/<rid>/
export const useDeleteRole = (id: Id) => useTeamMutation(id, fx.deleteRole);
// SWAP: PATCH  /teams/<id>/roles/<rid>/  { position }
export const useMoveRole = (id: Id) => useTeamMutation(id, fx.moveRole);

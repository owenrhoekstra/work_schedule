import { queryOptions, useMutation, useQueryClient } from "@tanstack/vue-query";
import { type MaybeRefOrGetter, toValue } from "vue";
import { ApiError, request } from "@/composables/useApi";
import type {
  AssignMember,
  MoveRole,
  MoveTeam,
  Team,
  TeamAdmin,
  TeamCreate,
  TeamMember,
  TeamRole,
  TeamUpdate,
  UpdateMemberRole,
} from "@/types/Settings/teams";

export const teamKeys = {
  list: (companyId: string) => ["teams", companyId] as const,
  detail: (id: string) => ["team", id] as const,
  members: (id: string) => ["team", id, "employees"] as const,
  admins: (id: string) => ["team", id, "memberships"] as const,
  roles: (id: string) => ["team", id, "roles"] as const,
};

export function teamsQueryOptions(companyId: string | null) {
  return queryOptions({
    queryKey: teamKeys.list(companyId ?? ""),
    queryFn: () => request<Team[]>(`/companies/${companyId}/teams/`),
    enabled: !!companyId,
    staleTime: 30_000,
  });
}

export function teamQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.detail(id),
    queryFn: () => request<Team>(`/teams/${id}/`),
    staleTime: 30_000,
    retry: (count, e) => !(e instanceof ApiError && e.status === 404) && count < 2,
  });
}

export function teamMembersQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.members(id),
    queryFn: () => request<TeamMember[]>(`/teams/${id}/employees/`),
    staleTime: 30_000,
  });
}

export function teamAdminsQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.admins(id),
    queryFn: () => request<TeamAdmin[]>(`/teams/${id}/memberships/`),
    staleTime: 30_000,
  });
}

export function teamRolesQueryOptions(id: string) {
  return queryOptions({
    queryKey: teamKeys.roles(id),
    queryFn: () => request<TeamRole[]>(`/teams/${id}/roles/`),
    staleTime: 30_000,
  });
}

export function useCreateTeam(companyId: MaybeRefOrGetter<string | null>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: TeamCreate) =>
      request<Team>(`/companies/${toValue(companyId)}/teams/`, {
        method: "POST",
        body,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["teams"] }),
  });
}

export function useUpdateTeam() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: TeamUpdate }) =>
      request<Team>(`/teams/${id}/`, { method: "PATCH", body }),
    onSuccess: (team) => {
      qc.setQueryData(teamKeys.detail(team.id), team);
      // A rename changes team_name on schedule rows and in the Employees list.
      void qc.invalidateQueries({ queryKey: ["employees"] });
      void qc.invalidateQueries({ queryKey: ["week"] });
      return qc.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useMoveTeam() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ team_id, position }: MoveTeam) =>
      request<Team>(`/teams/${team_id}/`, { method: "PATCH", body: { position } }),
    onSuccess: () => {
      // A move renumbers every team, so every cached team is stale: the list,
      // each team's detail query (its `position`), and the schedule's row order.
      void qc.invalidateQueries({
        predicate: ({ queryKey }) => queryKey[0] === "team" && queryKey.length === 2,
      });
      void qc.invalidateQueries({ queryKey: ["week"] });
      // Returned, so the mutation stays pending (arrows stay disabled) until
      // the list has fresh positions. Otherwise a second click sends a stale target.
      return qc.invalidateQueries({ queryKey: ["teams"] });
    },
  });
}

export function useDeleteTeam() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => request<void>(`/teams/${id}/`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["teams"] }),
  });
}

/**
 * Shared invalidation for team-scoped mutations.
 *
 * `memberList` — the mutation changes who's on the team, so the team
 * roster, the count in ["teams"], the employee list (team_name and
 * role_name columns reflect the assignment), and the schedule
 * (["week"] shows the employee on team-scoped views) all change.
 *
 * `employeeRole` — the mutation changes an employee's TeamRole but
 * not team membership; still need ["employees"] (role_name column)
 * and ["week"] (schedule subtext).
 *
 * `schedule` — the mutation only changes how the schedule is ordered or
 * labelled (e.g. reordering roles), so just ["week"] is stale.
 *
 * Team-admin CRUD (grant/revoke) and role create/delete don't need any
 * flag — the team detail query alone is enough.
 */
function useTeamMutation<V, R>(
  teamId: MaybeRefOrGetter<string>,
  fn: (id: string, v: V) => Promise<R>,
  opts: { memberList?: boolean; employeeRole?: boolean; schedule?: boolean } = {},
) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: V) => fn(toValue(teamId), v),
    onSuccess: () => {
      const refreshTeam = qc.invalidateQueries({ queryKey: ["team", toValue(teamId)] });
      if (opts.memberList) {
        void qc.invalidateQueries({ queryKey: ["teams"] });
      }
      if (opts.memberList || opts.employeeRole) {
        void qc.invalidateQueries({ queryKey: ["employees"] });
        void qc.invalidateQueries({ queryKey: ["week"] });
      } else if (opts.schedule) {
        void qc.invalidateQueries({ queryKey: ["week"] });
      }
      return refreshTeam;
    },
  });
}

type Id = MaybeRefOrGetter<string>;

export const useAssignMember = (id: Id) =>
  useTeamMutation<AssignMember, TeamMember>(
    id,
    (tid, body) =>
      request<TeamMember>(`/teams/${tid}/employees/`, {
        method: "POST",
        body,
      }),
    { memberList: true },
  );

export const useUnassignMember = (id: Id) =>
  useTeamMutation<string, void>(
    id,
    (tid, employeeId) =>
      request<void>(`/teams/${tid}/employees/${employeeId}/`, {
        method: "DELETE",
      }),
    { memberList: true },
  );

export const useUpdateMemberRole = (id: Id) =>
  useTeamMutation<UpdateMemberRole, TeamMember>(
    id,
    (tid, body) =>
      request<TeamMember>(`/teams/${tid}/employees/${body.employee_id}/`, {
        method: "PATCH",
        body: { role_id: body.role_id },
      }),
    { employeeRole: true },
  );

export const useGrantAdmin = (id: Id) =>
  useTeamMutation<string, TeamAdmin>(id, (tid, userId) =>
    request<TeamAdmin>(`/teams/${tid}/memberships/`, {
      method: "POST",
      body: { user_id: userId },
    }),
  );

export const useRevokeAdmin = (id: Id) =>
  useTeamMutation<string, void>(id, (tid, userId) =>
    request<void>(`/teams/${tid}/memberships/${userId}/`, {
      method: "DELETE",
    }),
  );

export const useCreateRole = (id: Id) =>
  useTeamMutation<{ name: string }, TeamRole>(id, (tid, body) =>
    request<TeamRole>(`/teams/${tid}/roles/`, {
      method: "POST",
      body,
    }),
  );

export const useDeleteRole = (id: Id) =>
  useTeamMutation<string, void>(id, (tid, roleId) =>
    request<void>(`/teams/${tid}/roles/${roleId}/`, { method: "DELETE" }),
  );

export const useMoveRole = (id: Id) =>
  useTeamMutation<MoveRole, TeamRole>(
    id,
    (tid, body) =>
      request<TeamRole>(`/teams/${tid}/roles/${body.role_id}/`, {
        method: "PATCH",
        body: { position: body.position },
      }),
    { schedule: true },
  );

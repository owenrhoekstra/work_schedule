<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import NativeSelect from "@/components/Settings/NativeSelect.vue";
import TeamAssignDialog from "@/components/Settings/Teams/TeamAssignDialog.vue";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { apiMessage } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import {
  teamMembersQueryOptions,
  teamRolesQueryOptions,
  useUnassignMember,
  useUpdateMemberRole,
} from "@/queries/Settings/teams";
import type { TeamMember } from "@/types/Settings/teams";

const props = defineProps<{ teamId: string }>();
const { canManage } = useSettingsAccess();
const manage = computed(() => canManage(props.teamId));

const { data: members, isPending } = useQuery(
  computed(() => teamMembersQueryOptions(props.teamId)),
);
const { data: roles } = useQuery(computed(() => teamRolesQueryOptions(props.teamId)));

const updateRole = useUpdateMemberRole(() => props.teamId);
const unassign = useUnassignMember(() => props.teamId);
const busy = computed(() => updateRole.isPending.value || unassign.isPending.value);

const assignOpen = ref(false);
const error = ref("");
const takenIds = computed(() => (members.value ?? []).map((m) => m.employee_id));

async function run(action: Promise<unknown>) {
  error.value = "";
  try {
    await action;
  } catch (e) {
    error.value = apiMessage(e);
  }
}
const changeRole = (m: TeamMember, roleId: string) =>
  run(updateRole.mutateAsync({ employee_id: m.employee_id, role_id: roleId || null }));
const remove = (m: TeamMember) => run(unassign.mutateAsync(m.employee_id));
</script>

<template>
  <section aria-labelledby="members-heading">
    <header class="mb-4 flex items-start justify-between gap-4">
      <div>
        <h3 id="members-heading" class="text-lg font-semibold">Members</h3>
        <p class="text-sm text-muted-foreground">
          Employees scheduled on this team, and their roles.
        </p>
      </div>
      <Button v-if="manage && members" type="button" variant="outline" @click="assignOpen = true">
        Assign employee
      </Button>
    </header>

    <FormAlert v-if="error" class="mb-4">{{ error }}</FormAlert>

    <Skeleton v-if="isPending" class="h-24 w-full" aria-busy="true" />

    <FormAlert v-else-if="!members">Couldn't load members. Refresh to try again.</FormAlert>
    <p v-else-if="!members?.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
      No one is on this team yet.
    </p>

    <ul v-else class="divide-y rounded-lg border">
      <li v-for="m in members" :key="m.employee_id" class="flex flex-wrap items-center gap-3 p-4">
        <div class="min-w-0 flex-1">
          <p class="truncate font-medium">{{ m.name }}</p>
          <p v-if="m.is_default" class="text-xs text-muted-foreground">Default team</p>
        </div>

        <NativeSelect
          :aria-label="`Role for ${m.name}`"
          :model-value="m.role_id ?? ''"
          :disabled="!manage || busy || !roles"
          @update:model-value="(v) => changeRole(m, v ?? '')"
        >
          <option value="">No role</option>
          <option v-for="r in roles ?? []" :key="r.id" :value="r.id">{{ r.name }}</option>
        </NativeSelect>

        <Button
          v-if="manage"
          type="button"
          variant="outline"
          size="sm"
          :disabled="busy"
          :aria-label="`Remove ${m.name} from this team`"
          @click="remove(m)"
        >
          Remove
        </Button>
      </li>
    </ul>

    <TeamAssignDialog v-model:open="assignOpen" :team-id="teamId" :taken-ids="takenIds" />
  </section>
</template>

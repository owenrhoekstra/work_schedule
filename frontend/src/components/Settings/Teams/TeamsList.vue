<script setup lang="ts">
import { PhArrowDown, PhArrowUp } from "@phosphor-icons/vue";
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import { RouterLink } from "vue-router";
import FormAlert from "@/components/Settings/FormAlert.vue";
import TeamCreateDialog from "@/components/Settings/Teams/TeamCreateDialog.vue";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { apiMessage } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { teamsQueryOptions, useMoveTeam, useUpdateTeam } from "@/queries/Settings/teams";
import type { Team } from "@/types/Settings/teams";

const { companyId, companyAdmin, canManage } = useSettingsAccess();

// The server returns only teams this user may see/manage.
const {
  data: teams,
  isPending,
  isError,
} = useQuery(computed(() => teamsQueryOptions(companyId.value)));

const update = useUpdateTeam();
const move = useMoveTeam();
const busy = computed(() => update.isPending.value || move.isPending.value);
const createOpen = ref(false);
const error = ref("");

async function shift(team: Team, delta: -1 | 1) {
  error.value = "";
  try {
    await move.mutateAsync({ team_id: team.id, position: team.position + delta });
  } catch (e) {
    error.value = apiMessage(e);
  }
}

async function toggle(team: Team, value: boolean) {
  error.value = "";
  try {
    await update.mutateAsync({
      id: team.id,
      body: { name: team.name, allow_member_view_all: value },
    });
  } catch (e) {
    error.value = apiMessage(e);
  }
}
</script>

<template>
  <section>
    <header class="mb-6 flex items-start justify-between gap-4">
      <div>
        <h2 class="text-xl font-semibold">Teams</h2>
        <p class="text-sm text-muted-foreground">Groups of employees that share a schedule.</p>
      </div>
      <Button v-if="companyAdmin" type="button" @click="createOpen = true">Add team</Button>
    </header>

    <FormAlert v-if="error" class="mb-4">{{ error }}</FormAlert>

    <div v-if="isPending" class="space-y-3" aria-busy="true">
      <Skeleton class="h-16 w-full" />
      <Skeleton class="h-16 w-full" />
      <Skeleton class="h-16 w-full" />
    </div>

    <FormAlert v-else-if="isError">Couldn't load teams. Refresh to try again.</FormAlert>

    <p v-else-if="!teams?.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
      No teams yet.
      <span v-if="companyAdmin">Use "Add team" to create the first one.</span>
    </p>

    <ul v-else class="divide-y rounded-lg border">
      <li v-for="(t, i) in teams" :key="t.id" class="flex items-center gap-4 p-4">
        <RouterLink
          :to="{ name: 'settings', params: { section: 'teams', id: t.id } }"
          class="min-w-0 flex-1 rounded-md outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
        >
          <span class="block truncate font-medium">{{ t.name }}</span>
          <span class="block text-sm text-muted-foreground">
            {{ t.member_count }} {{ t.member_count === 1 ? "member" : "members" }}
          </span>
        </RouterLink>

        <div class="flex items-center gap-2">
          <Label :for="`view-all-${t.id}`" class="text-sm text-muted-foreground">
            Members view all
          </Label>
          <Switch
            :id="`view-all-${t.id}`"
            :model-value="t.allow_member_view_all"
            :disabled="!canManage(t.id) || busy"
            @update:model-value="(v: boolean) => toggle(t, v)"
          />
        </div>

        <div v-if="companyAdmin" class="flex items-center">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            :disabled="busy || i === 0"
            :aria-label="`Move ${t.name} up`"
            @click="shift(t, -1)"
          >
            <PhArrowUp class="size-4" aria-hidden="true" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            :disabled="busy || i === teams.length - 1"
            :aria-label="`Move ${t.name} down`"
            @click="shift(t, 1)"
          >
            <PhArrowDown class="size-4" aria-hidden="true" />
          </Button>
        </div>
      </li>
    </ul>

    <TeamCreateDialog v-model:open="createOpen" />
  </section>
</template>

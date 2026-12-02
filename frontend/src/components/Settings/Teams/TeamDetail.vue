<script setup lang="ts">
import { PhCaretLeft } from "@phosphor-icons/vue";
import { useQuery } from "@tanstack/vue-query";
import { computed, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import ConfirmDialog from "@/components/Settings/ConfirmDialog.vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import TeamAdmins from "@/components/Settings/Teams/TeamAdmins.vue";
import TeamMembers from "@/components/Settings/Teams/TeamMembers.vue";
import TeamRoles from "@/components/Settings/Teams/TeamRoles.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { apiMessage } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { useSettingsForm } from "@/composables/Settings/useSettingsForm";
import { teamQueryOptions, useDeleteTeam, useUpdateTeam } from "@/queries/Settings/teams";

const props = defineProps<{ teamId: string }>();
const router = useRouter();
const { companyAdmin, canManage } = useSettingsAccess();

const { data: team, isPending, isError } = useQuery(computed(() => teamQueryOptions(props.teamId)));

const update = useUpdateTeam();
const { values, isDirty, saving, saved, submit, reset, formError, fieldErrors } = useSettingsForm({
  source: team,
  fields: ["name", "allow_member_view_all"],
  save: (v) => update.mutateAsync({ id: props.teamId, body: v }),
});

const a11y = (field: keyof typeof fieldErrors) => ({
  "aria-invalid": !!fieldErrors[field],
  "aria-describedby": fieldErrors[field] ? `${field}-error` : undefined,
});

// Delete (company admin only). The button is disabled while the team has
// members; the server also rejects it (409) in case the list is stale.
const del = useDeleteTeam();
const deleteOpen = ref(false);
const deleteError = computed(() => (del.error.value ? apiMessage(del.error.value) : ""));
watch(deleteOpen, (isOpen) => {
  if (isOpen) del.reset();
});

async function remove() {
  try {
    await del.mutateAsync(props.teamId);
    deleteOpen.value = false;
    await router.push({ name: "settings", params: { section: "teams" } });
  } catch {
    /* surfaced through deleteError */
  }
}
</script>

<template>
  <div class="max-w-2xl space-y-10">
    <RouterLink
      :to="{ name: 'settings', params: { section: 'teams' } }"
      class="inline-flex items-center gap-1 rounded-md text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <PhCaretLeft class="size-4" aria-hidden="true" />
      Teams
    </RouterLink>

    <div v-if="isPending" class="space-y-6" aria-busy="true">
      <Skeleton class="h-8 w-48" />
      <Skeleton class="h-10 w-full" />
      <Skeleton class="h-40 w-full" />
    </div>

    <FormAlert v-else-if="isError || !team"> Team not found. It may have been deleted. </FormAlert>

    <template v-else>
      <section>
        <header class="mb-6">
          <h2 class="text-xl font-semibold">{{ team.name }}</h2>
          <p class="text-sm text-muted-foreground">
            {{ team.member_count }} {{ team.member_count === 1 ? "member" : "members" }}
          </p>
        </header>

        <form class="space-y-6" novalidate @submit.prevent="submit">
          <FormAlert v-if="formError" id="form-error">{{ formError }}</FormAlert>

          <div class="space-y-2">
            <Label for="name">Team name</Label>
            <Input
              id="name"
              v-model="values.name"
              :disabled="!canManage(teamId)"
              v-bind="a11y('name')"
            />
            <p v-if="fieldErrors.name" id="name-error" class="text-sm text-destructive">
              {{ fieldErrors.name }}
            </p>
          </div>

          <div class="flex items-start justify-between gap-4 rounded-lg border p-4">
            <div class="space-y-1">
              <Label for="allow_member_view_all">Members can view all schedules</Label>
              <p id="allow_member_view_all-desc" class="text-sm text-muted-foreground">
                Let members of this team see schedules beyond their own.
              </p>
            </div>
            <Switch
              id="allow_member_view_all"
              v-model="values.allow_member_view_all"
              :disabled="!canManage(teamId)"
              aria-describedby="allow_member_view_all-desc"
            />
          </div>

          <div v-if="canManage(teamId)" class="flex items-center gap-3">
            <Button type="submit" :disabled="!isDirty || saving">
              {{ saving ? "Saving…" : "Save changes" }}
            </Button>
            <Button type="button" variant="outline" :disabled="!isDirty || saving" @click="reset">
              Discard
            </Button>
            <p role="status" class="text-sm text-muted-foreground">{{ saved ? "Saved." : "" }}</p>
          </div>
        </form>
      </section>

      <TeamMembers :team-id="teamId" />
      <TeamAdmins :team-id="teamId" />
      <TeamRoles :team-id="teamId" />

      <section v-if="companyAdmin" aria-labelledby="delete-heading">
        <h3 id="delete-heading" class="text-lg font-semibold">Delete team</h3>
        <p class="mt-1 text-sm text-muted-foreground">
          {{
            team.member_count > 0
              ? "Remove all members before deleting this team."
              : "This permanently removes the team and its roles."
          }}
        </p>
        <Button
          type="button"
          variant="destructive"
          class="mt-4"
          :disabled="team.member_count > 0"
          @click="deleteOpen = true"
        >
          Delete team
        </Button>
      </section>

      <ConfirmDialog
        v-model:open="deleteOpen"
        title="Delete this team?"
        :description="`“${team.name}” and its roles will be permanently removed.`"
        confirm-label="Delete team"
        destructive
        :pending="del.isPending.value"
        :error="deleteError"
        @confirm="remove"
      />
    </template>
  </div>
</template>

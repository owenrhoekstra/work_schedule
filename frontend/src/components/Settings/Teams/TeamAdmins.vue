<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import TeamGrantAdminDialog from "@/components/Settings/Teams/TeamGrantAdminDialog.vue";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { apiMessage } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { teamAdminsQueryOptions, useRevokeAdmin } from "@/queries/Settings/teams";
import type { TeamAdmin } from "@/types/Settings/teams";

const props = defineProps<{ teamId: string }>();
// Granting and revoking team admin is company-admin only (authz matrix).
const { companyAdmin } = useSettingsAccess();

const { data: admins, isPending } = useQuery(computed(() => teamAdminsQueryOptions(props.teamId)));
const revoke = useRevokeAdmin(() => props.teamId);

const grantOpen = ref(false);
const error = ref("");
const takenIds = computed(() => (admins.value ?? []).map((a) => a.user_id));

async function remove(a: TeamAdmin) {
  error.value = "";
  try {
    await revoke.mutateAsync(a.user_id);
  } catch (e) {
    error.value = apiMessage(e);
  }
}
</script>

<template>
  <section aria-labelledby="admins-heading">
    <header class="mb-4 flex items-start justify-between gap-4">
      <div>
        <h3 id="admins-heading" class="text-lg font-semibold">Admins</h3>
        <p class="text-sm text-muted-foreground">People who can manage this team.</p>
      </div>
      <Button
        v-if="companyAdmin && admins"
        type="button"
        variant="outline"
        @click="grantOpen = true"
      >
        Grant admin
      </Button>
    </header>

    <FormAlert v-if="error" class="mb-4">{{ error }}</FormAlert>

    <Skeleton v-if="isPending" class="h-16 w-full" aria-busy="true" />

    <FormAlert v-else-if="!admins">Couldn't load admins. Refresh to try again.</FormAlert>
    <p v-else-if="!admins?.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
      No team admins. Company admins can still manage this team.
    </p>

    <ul v-else class="divide-y rounded-lg border">
      <li v-for="a in admins" :key="a.user_id" class="flex items-center gap-3 p-4">
        <div class="min-w-0 flex-1">
          <p class="truncate font-medium">{{ a.name }}</p>
          <p class="truncate text-sm text-muted-foreground">{{ a.email }}</p>
        </div>
        <Button
          v-if="companyAdmin"
          type="button"
          variant="outline"
          size="sm"
          :disabled="revoke.isPending.value"
          :aria-label="`Revoke admin from ${a.name}`"
          @click="remove(a)"
        >
          Revoke
        </Button>
      </li>
    </ul>

    <TeamGrantAdminDialog
      v-if="companyAdmin"
      v-model:open="grantOpen"
      :team-id="teamId"
      :taken-ids="takenIds"
    />
  </section>
</template>

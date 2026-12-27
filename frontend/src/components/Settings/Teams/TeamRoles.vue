<script setup lang="ts">
import { PhArrowDown, PhArrowUp, PhTrash } from "@phosphor-icons/vue";
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { ApiError } from "@/composables/useApi";
import {
  teamRolesQueryOptions,
  useCreateRole,
  useDeleteRole,
  useMoveRole,
} from "@/queries/Settings/teams";
import type { TeamRole } from "@/types/Settings/teams";

const props = defineProps<{ teamId: string }>();
const { canManage } = useSettingsAccess();
const manage = computed(() => canManage(props.teamId));

const { data: roles, isPending } = useQuery(computed(() => teamRolesQueryOptions(props.teamId)));
const create = useCreateRole(() => props.teamId);
const remove = useDeleteRole(() => props.teamId);
const move = useMoveRole(() => props.teamId);
const busy = computed(
  () => create.isPending.value || remove.isPending.value || move.isPending.value,
);

const name = ref("");
const nameError = ref("");
const error = ref("");

async function add() {
  nameError.value = "";
  error.value = "";
  try {
    await create.mutateAsync({ name: name.value });
    name.value = "";
  } catch (e) {
    const hit =
      e instanceof ApiError && e.status === 422
        ? fieldErrorsFromApi(e.data).find(([f]) => f === "name")
        : undefined;
    if (hit) nameError.value = hit[1];
    else error.value = apiMessage(e);
  }
}

async function run(action: Promise<unknown>) {
  error.value = "";
  try {
    await action;
  } catch (e) {
    error.value = apiMessage(e);
  }
}
const shift = (r: TeamRole, delta: -1 | 1) =>
  run(move.mutateAsync({ role_id: r.id, position: r.position + delta }));
const del = (r: TeamRole) => run(remove.mutateAsync(r.id));
</script>

<template>
  <section aria-labelledby="roles-heading">
    <header class="mb-4">
      <h3 id="roles-heading" class="text-lg font-semibold">Roles</h3>
      <p class="text-sm text-muted-foreground">
        Job titles on this team (Head Chef, Server). The order here is the order shown elsewhere.
      </p>
    </header>

    <FormAlert v-if="error" class="mb-4">{{ error }}</FormAlert>

    <Skeleton v-if="isPending" class="h-24 w-full" aria-busy="true" />

    <FormAlert v-else-if="!roles">Couldn't load roles. Refresh to try again.</FormAlert>
    <p v-else-if="!roles?.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
      No roles yet.
    </p>

    <ol v-else class="divide-y rounded-lg border">
      <li v-for="(r, i) in roles" :key="r.id" class="flex items-center gap-2 p-3 pl-4">
        <span class="min-w-0 flex-1 truncate">{{ r.name }}</span>
        <template v-if="manage">
          <Button
            type="button"
            variant="ghost"
            size="icon"
            :disabled="busy || i === 0"
            :aria-label="`Move ${r.name} up`"
            @click="shift(r, -1)"
          >
            <PhArrowUp class="size-4" aria-hidden="true" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            :disabled="busy || i === roles.length - 1"
            :aria-label="`Move ${r.name} down`"
            @click="shift(r, 1)"
          >
            <PhArrowDown class="size-4" aria-hidden="true" />
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            :disabled="busy"
            :aria-label="`Delete ${r.name}`"
            @click="del(r)"
          >
            <PhTrash class="size-4" aria-hidden="true" />
          </Button>
        </template>
      </li>
    </ol>

    <form v-if="manage && roles" class="mt-4 space-y-2" novalidate @submit.prevent="add">
      <Label for="new-role-name">Add a role</Label>
      <div class="flex gap-2">
        <Input
          id="new-role-name"
          v-model="name"
          placeholder="e.g. Line Cook"
          :aria-invalid="!!nameError"
          :aria-describedby="nameError ? 'new-role-name-error' : undefined"
        />
        <Button type="submit" variant="outline" :disabled="busy || !name.trim()">Add</Button>
      </div>
      <p v-if="nameError" id="new-role-name-error" class="text-sm text-destructive">
        {{ nameError }}
      </p>
    </form>
  </section>
</template>

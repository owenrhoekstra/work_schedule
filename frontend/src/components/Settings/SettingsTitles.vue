<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed, nextTick, ref } from "vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { ApiError } from "@/composables/useApi";
import {
  titlesQueryOptions,
  useCreateTitle,
  useDeleteTitle,
  useUpdateTitle,
} from "@/queries/Settings/titles";
import type { Title } from "@/types/Settings/titles";

// Every section receives this; titles have no detail view.
defineProps<{ itemId?: string }>();

const { companyId } = useSettingsAccess();
const {
  data: titles,
  isPending,
  isError,
} = useQuery(computed(() => titlesQueryOptions(companyId.value)));

const create = useCreateTitle(companyId);
const update = useUpdateTitle(companyId);
const remove = useDeleteTitle(companyId);
const busy = computed(
  () => create.isPending.value || update.isPending.value || remove.isPending.value,
);

const error = ref("");

// Field-level 422 message for `name`, else a form-level message.
function nameError(e: unknown): string | null {
  if (e instanceof ApiError && e.status === 422) {
    return fieldErrorsFromApi(e.data).find(([f]) => f === "name")?.[1] ?? null;
  }
  return null;
}

// --- add ---
const newName = ref("");
const newError = ref("");

async function add() {
  newError.value = "";
  error.value = "";
  try {
    await create.mutateAsync({ name: newName.value });
    newName.value = "";
  } catch (e) {
    const msg = nameError(e);
    if (msg) newError.value = msg;
    else error.value = apiMessage(e);
  }
}

// --- rename (one row at a time) ---
const editingId = ref<string | null>(null);
const draft = ref("");
const editError = ref("");

function startEdit(t: Title) {
  editingId.value = t.id;
  draft.value = t.name;
  editError.value = "";
  error.value = "";
  void nextTick(() => document.getElementById("title-edit")?.focus());
}
function cancelEdit() {
  editingId.value = null;
  editError.value = "";
}
async function saveEdit() {
  if (!editingId.value) return;
  editError.value = "";
  try {
    await update.mutateAsync({ id: editingId.value, name: draft.value });
    editingId.value = null;
  } catch (e) {
    const msg = nameError(e);
    if (msg) editError.value = msg;
    else error.value = apiMessage(e);
  }
}

async function del(t: Title) {
  error.value = "";
  try {
    await remove.mutateAsync(t.id);
  } catch (e) {
    error.value = apiMessage(e);
  }
}
</script>

<template>
  <section class="max-w-2xl">
    <header class="mb-6">
      <h2 class="text-xl font-semibold">Titles</h2>
      <p class="text-sm text-muted-foreground">
        Honorifics shown before employee names (Dr., Ms., Mr.). Shared across the whole company.
      </p>
    </header>

    <FormAlert v-if="error" class="mb-4">{{ error }}</FormAlert>

    <div v-if="isPending" class="space-y-3" aria-busy="true">
      <Skeleton class="h-12 w-full" />
      <Skeleton class="h-12 w-full" />
    </div>

    <FormAlert v-else-if="isError">Couldn't load titles. Refresh to try again.</FormAlert>

    <p v-else-if="!titles?.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
      No titles yet.
    </p>

    <ul v-else class="divide-y rounded-lg border">
      <li v-for="t in titles" :key="t.id" class="p-3 pl-4">
        <form
          v-if="editingId === t.id"
          class="space-y-2"
          novalidate
          @submit.prevent="saveEdit"
          @keydown.esc="cancelEdit"
        >
          <div class="flex items-center gap-2">
            <Label for="title-edit" class="sr-only">Title</Label>
            <Input
              id="title-edit"
              v-model="draft"
              :aria-invalid="!!editError"
              :aria-describedby="editError ? 'title-edit-error' : undefined"
            />
            <Button type="submit" size="sm" :disabled="busy || !draft.trim()">Save</Button>
            <Button type="button" size="sm" variant="outline" :disabled="busy" @click="cancelEdit">
              Cancel
            </Button>
          </div>
          <p v-if="editError" id="title-edit-error" class="text-sm text-destructive">
            {{ editError }}
          </p>
        </form>

        <div v-else class="flex items-center gap-2">
          <span class="min-w-0 flex-1 truncate">{{ t.name }}</span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="busy"
            :aria-label="`Rename ${t.name}`"
            @click="startEdit(t)"
          >
            Rename
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            :disabled="busy"
            :aria-label="`Delete ${t.name}`"
            @click="del(t)"
          >
            Delete
          </Button>
        </div>
      </li>
    </ul>

    <form class="mt-4 space-y-2" novalidate @submit.prevent="add">
      <Label for="new-title">Add a title</Label>
      <div class="flex gap-2">
        <Input
          id="new-title"
          v-model="newName"
          placeholder="e.g. Prof."
          :aria-invalid="!!newError"
          :aria-describedby="newError ? 'new-title-error' : undefined"
        />
        <Button type="submit" variant="outline" :disabled="busy || !newName.trim()">Add</Button>
      </div>
      <p v-if="newError" id="new-title-error" class="text-sm text-destructive">{{ newError }}</p>
    </form>
  </section>
</template>

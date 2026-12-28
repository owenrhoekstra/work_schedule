<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed, ref, watch } from "vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import NativeSelect from "@/components/Settings/NativeSelect.vue";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { ApiError } from "@/composables/useApi";
import { userOptionsQueryOptions } from "@/queries/Settings/pickers";
import { useGrantAdmin } from "@/queries/Settings/teams";

const props = defineProps<{ teamId: string; takenIds: string[] }>();
const open = defineModel<boolean>("open", { required: true });

const { companyId } = useSettingsAccess();
const { data: users, isPending } = useQuery(
  computed(() => userOptionsQueryOptions(companyId.value)),
);
const grant = useGrantAdmin(() => props.teamId);

const available = computed(() => (users.value ?? []).filter((u) => !props.takenIds.includes(u.id)));

const userId = ref("");
const fieldError = ref("");
const formError = ref("");

watch(open, (isOpen) => {
  if (!isOpen) return;
  userId.value = "";
  fieldError.value = "";
  formError.value = "";
});

async function submit() {
  fieldError.value = "";
  formError.value = "";
  if (!userId.value) {
    fieldError.value = "Choose a person.";
    return;
  }
  try {
    await grant.mutateAsync(userId.value);
    open.value = false;
  } catch (e) {
    const hit =
      e instanceof ApiError && e.status === 422
        ? fieldErrorsFromApi(e.data).find(([f]) => f === "user_id")
        : undefined;
    if (hit) fieldError.value = hit[1];
    else formError.value = apiMessage(e);
  }
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent>
      <form class="space-y-4" novalidate @submit.prevent="submit">
        <DialogHeader>
          <DialogTitle>Grant team admin</DialogTitle>
          <DialogDescription
            >Team admins can manage this team's members and roles.</DialogDescription
          >
        </DialogHeader>

        <FormAlert v-if="formError">{{ formError }}</FormAlert>

        <div class="space-y-2">
          <Label for="grant-user">Person</Label>
          <NativeSelect
            id="grant-user"
            v-model="userId"
            class="w-full"
            :disabled="isPending"
            :aria-invalid="!!fieldError"
            :aria-describedby="fieldError ? 'grant-user-error' : undefined"
          >
            <option value="" disabled>
              {{
                isPending
                  ? "Loading…"
                  : !users
                    ? "Couldn't load people"
                    : available.length
                      ? "Choose a person"
                      : "No one left to add"
              }}
            </option>
            <option v-for="u in available" :key="u.id" :value="u.id">
              {{ u.name }} ({{ u.email }})
            </option>
          </NativeSelect>
          <p v-if="fieldError" id="grant-user-error" class="text-sm text-destructive">
            {{ fieldError }}
          </p>
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            :disabled="grant.isPending.value"
            @click="open = false"
          >
            Cancel
          </Button>
          <Button type="submit" :disabled="grant.isPending.value || !users">
            {{ grant.isPending.value ? "Granting…" : "Grant admin" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

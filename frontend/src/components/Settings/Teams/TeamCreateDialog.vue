<script setup lang="ts">
import { ref, watch } from "vue";
import { useRouter } from "vue-router";
import FormAlert from "@/components/Settings/FormAlert.vue";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { ApiError } from "@/composables/useApi";
import { useCreateTeam } from "@/queries/Settings/teams";

const open = defineModel<boolean>("open", { required: true });
const router = useRouter();
const { companyId } = useSettingsAccess();
const create = useCreateTeam(companyId);

const name = ref("");
const nameError = ref("");
const formError = ref("");

watch(open, (isOpen) => {
  if (!isOpen) return;
  name.value = "";
  nameError.value = "";
  formError.value = "";
});

async function submit() {
  nameError.value = "";
  formError.value = "";
  try {
    // New teams start private; flip the switch on the team page.
    const team = await create.mutateAsync({ name: name.value, allow_member_view_all: false });
    open.value = false;
    await router.push({ name: "settings", params: { section: "teams", id: team.id } });
  } catch (e) {
    const hit =
      e instanceof ApiError && e.status === 422
        ? fieldErrorsFromApi(e.data).find(([f]) => f === "name")
        : undefined;
    if (hit) nameError.value = hit[1];
    else formError.value = apiMessage(e);
  }
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent>
      <form class="space-y-4" novalidate @submit.prevent="submit">
        <DialogHeader>
          <DialogTitle>Add team</DialogTitle>
          <DialogDescription>You can add members and roles on the next screen.</DialogDescription>
        </DialogHeader>

        <FormAlert v-if="formError">{{ formError }}</FormAlert>

        <div class="space-y-2">
          <Label for="new-team-name">Team name</Label>
          <Input
            id="new-team-name"
            v-model="name"
            :aria-invalid="!!nameError"
            :aria-describedby="nameError ? 'new-team-name-error' : undefined"
          />
          <p v-if="nameError" id="new-team-name-error" class="text-sm text-destructive">
            {{ nameError }}
          </p>
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            :disabled="create.isPending.value"
            @click="open = false"
          >
            Cancel
          </Button>
          <Button type="submit" :disabled="create.isPending.value">
            {{ create.isPending.value ? "Adding…" : "Add team" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

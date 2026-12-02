<script setup lang="ts">
import { ref, watch } from "vue";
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
import { apiMessage } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { useGrantCompanyAdmin } from "@/queries/Settings/members";
import type { CompanyMember } from "@/types/Settings/member";

// Active, non-admin members only (the parent filters).
defineProps<{ candidates: CompanyMember[] }>();
const open = defineModel<boolean>("open", { required: true });

const { companyId } = useSettingsAccess();
const grant = useGrantCompanyAdmin(companyId);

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
    formError.value = apiMessage(e);
  }
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent>
      <form class="space-y-4" novalidate @submit.prevent="submit">
        <DialogHeader>
          <DialogTitle>Grant company admin</DialogTitle>
          <DialogDescription>
            Company admins can manage settings, employees, teams, and who has access.
          </DialogDescription>
        </DialogHeader>

        <FormAlert v-if="formError">{{ formError }}</FormAlert>

        <div class="space-y-2">
          <Label for="grant-company-user">Person</Label>
          <NativeSelect
            id="grant-company-user"
            v-model="userId"
            class="w-full"
            :aria-invalid="!!fieldError"
            :aria-describedby="fieldError ? 'grant-company-user-error' : undefined"
          >
            <option value="" disabled>
              {{ candidates.length ? "Choose a person" : "No one left to add" }}
            </option>
            <option v-for="c in candidates" :key="c.user_id" :value="c.user_id">
              {{ c.name }} ({{ c.email }})
            </option>
          </NativeSelect>
          <p v-if="fieldError" id="grant-company-user-error" class="text-sm text-destructive">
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
          <Button type="submit" :disabled="grant.isPending.value || !candidates.length">
            {{ grant.isPending.value ? "Granting…" : "Grant admin" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

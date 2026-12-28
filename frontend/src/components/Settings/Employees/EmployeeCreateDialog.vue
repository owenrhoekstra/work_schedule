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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { ApiError } from "@/composables/useApi";
import { useCreateEmployee } from "@/queries/Settings/employees";
import { titlesQueryOptions } from "@/queries/Settings/titles";

const open = defineModel<boolean>("open", { required: true });

const { companyId } = useSettingsAccess();
const { data: titles } = useQuery(computed(() => titlesQueryOptions(companyId.value)));
const create = useCreateEmployee();

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD
const firstName = ref("");
const lastName = ref("");
const email = ref("");
const startDate = ref(today());
const titleId = ref("");
const errors = ref<Record<string, string>>({});
const formError = ref("");

watch(open, (isOpen) => {
  if (!isOpen) return;
  firstName.value = "";
  lastName.value = "";
  email.value = "";
  startDate.value = today();
  titleId.value = "";
  errors.value = {};
  formError.value = "";
});

const a11y = (field: string) => ({
  "aria-invalid": !!errors.value[field],
  "aria-describedby": errors.value[field] ? `emp-${field}-error` : undefined,
});

async function submit() {
  errors.value = {};
  formError.value = "";
  try {
    await create.mutateAsync({
      first_name: firstName.value,
      last_name: lastName.value,
      email: email.value,
      start_date: startDate.value,
      title_id: titleId.value || null,
    });
    open.value = false;
  } catch (e) {
    if (e instanceof ApiError && e.status === 422) {
      errors.value = Object.fromEntries(fieldErrorsFromApi(e.data));
      const first = Object.keys(errors.value)[0];
      if (first) document.getElementById(`emp-${first}`)?.focus();
    }
    if (Object.keys(errors.value).length === 0) formError.value = apiMessage(e);
  }
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent>
      <form class="space-y-4" novalidate @submit.prevent="submit">
        <DialogHeader>
          <DialogTitle>Add employee</DialogTitle>
          <DialogDescription>
            Assign them to a team afterwards from the team's page. This person won't appear in team
            views until you assign them a team.
          </DialogDescription>
        </DialogHeader>

        <FormAlert v-if="formError">{{ formError }}</FormAlert>

        <div class="grid gap-4 sm:grid-cols-2">
          <div class="space-y-2">
            <Label for="emp-first_name">First name</Label>
            <Input
              id="emp-first_name"
              v-model="firstName"
              autocomplete="off"
              v-bind="a11y('first_name')"
            />
            <p v-if="errors.first_name" id="emp-first_name-error" class="text-sm text-destructive">
              {{ errors.first_name }}
            </p>
          </div>
          <div class="space-y-2">
            <Label for="emp-last_name">Last name</Label>
            <Input
              id="emp-last_name"
              v-model="lastName"
              autocomplete="off"
              v-bind="a11y('last_name')"
            />
            <p v-if="errors.last_name" id="emp-last_name-error" class="text-sm text-destructive">
              {{ errors.last_name }}
            </p>
          </div>
        </div>

        <div class="space-y-2">
          <Label for="emp-email">Email</Label>
          <Input
            id="emp-email"
            v-model="email"
            type="email"
            autocomplete="off"
            v-bind="a11y('email')"
          />
          <p v-if="errors.email" id="emp-email-error" class="text-sm text-destructive">
            {{ errors.email }}
          </p>
        </div>

        <div class="grid gap-4 sm:grid-cols-2">
          <div class="space-y-2">
            <Label for="emp-start_date">Start date</Label>
            <Input
              id="emp-start_date"
              v-model="startDate"
              type="date"
              v-bind="a11y('start_date')"
            />
            <p v-if="errors.start_date" id="emp-start_date-error" class="text-sm text-destructive">
              {{ errors.start_date }}
            </p>
          </div>
          <div class="space-y-2">
            <Label for="emp-title_id">Title (optional)</Label>
            <NativeSelect
              id="emp-title_id"
              v-model="titleId"
              class="w-full"
              v-bind="a11y('title_id')"
            >
              <option value="">No title</option>
              <option v-for="t in titles ?? []" :key="t.id" :value="t.id">{{ t.name }}</option>
            </NativeSelect>
            <p v-if="errors.title_id" id="emp-title_id-error" class="text-sm text-destructive">
              {{ errors.title_id }}
            </p>
          </div>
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
            {{ create.isPending.value ? "Adding…" : "Add employee" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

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
import { Switch } from "@/components/ui/switch";
import { apiMessage, fieldErrorsFromApi } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { ApiError } from "@/composables/useApi";
import { employeeOptionsQueryOptions } from "@/queries/Settings/pickers";
import { useAssignMember } from "@/queries/Settings/teams";

const props = defineProps<{ teamId: string; takenIds: string[] }>();
const open = defineModel<boolean>("open", { required: true });

const { companyId } = useSettingsAccess();
const { data: employees, isPending } = useQuery(
  computed(() => employeeOptionsQueryOptions(companyId.value)),
);
const assign = useAssignMember(() => props.teamId);

const available = computed(() =>
  (employees.value ?? []).filter((e) => !props.takenIds.includes(e.id)),
);

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD
const employeeId = ref("");
const isDefault = ref(false);
const validFrom = ref(today());
const errors = ref<Record<string, string>>({});
const formError = ref("");

watch(open, (isOpen) => {
  if (!isOpen) return;
  employeeId.value = "";
  isDefault.value = false;
  validFrom.value = today();
  errors.value = {};
  formError.value = "";
});

async function submit() {
  errors.value = {};
  formError.value = "";
  if (!employeeId.value) {
    errors.value = { employee_id: "Choose an employee." };
    return;
  }
  try {
    await assign.mutateAsync({
      employee_id: employeeId.value,
      is_default: isDefault.value,
      valid_from: validFrom.value,
    });
    open.value = false;
  } catch (e) {
    if (e instanceof ApiError && e.status === 422) {
      errors.value = Object.fromEntries(fieldErrorsFromApi(e.data));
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
          <DialogTitle>Assign employee</DialogTitle>
          <DialogDescription>Add an employee to this team's schedule.</DialogDescription>
        </DialogHeader>

        <FormAlert v-if="formError">{{ formError }}</FormAlert>

        <div class="space-y-2">
          <Label for="assign-employee">Employee</Label>
          <NativeSelect
            id="assign-employee"
            v-model="employeeId"
            class="w-full"
            :disabled="isPending"
            :aria-invalid="!!errors.employee_id"
            :aria-describedby="errors.employee_id ? 'assign-employee-error' : undefined"
          >
            <option value="" disabled>
              {{
                isPending
                  ? "Loading…"
                  : !employees
                    ? "Couldn't load employees"
                    : available.length
                      ? "Choose an employee"
                      : "Everyone is already on this team"
              }}
            </option>
            <option v-for="e in available" :key="e.id" :value="e.id">{{ e.name }}</option>
          </NativeSelect>
          <p v-if="errors.employee_id" id="assign-employee-error" class="text-sm text-destructive">
            {{ errors.employee_id }}
          </p>
        </div>

        <div class="space-y-2">
          <Label for="assign-valid-from">Starts on</Label>
          <Input
            id="assign-valid-from"
            v-model="validFrom"
            type="date"
            :aria-invalid="!!errors.valid_from"
            :aria-describedby="errors.valid_from ? 'assign-valid-from-error' : undefined"
          />
          <p v-if="errors.valid_from" id="assign-valid-from-error" class="text-sm text-destructive">
            {{ errors.valid_from }}
          </p>
        </div>

        <div class="flex items-center justify-between gap-4 rounded-lg border p-3">
          <Label for="assign-default" class="text-sm">Make this their default team</Label>
          <Switch id="assign-default" v-model="isDefault" />
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            :disabled="assign.isPending.value"
            @click="open = false"
          >
            Cancel
          </Button>
          <Button type="submit" :disabled="assign.isPending.value || !employees">
            {{ assign.isPending.value ? "Assigning…" : "Assign" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

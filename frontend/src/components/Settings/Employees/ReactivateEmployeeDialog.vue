<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { toast } from "vue-sonner";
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
import { ApiError } from "@/composables/useApi";
import { formatDateMedium } from "@/lib/format";
import { useReactivateEmployee } from "@/queries/Settings/employees";
import type { Employee } from "@/types/Settings/employee";

const open = defineModel<boolean>("open", { required: true });
const props = defineProps<{ employee: Employee | null }>();

const reactivate = useReactivateEmployee();

const today = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD
// Noon avoids the date shifting across a DST boundary.
function dayAfter(iso: string) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() + 1);
  return d.toLocaleDateString("en-CA");
}

const startDate = ref(today());
const pattern = ref<"resume" | "fresh">("resume");
const teams = ref<"keep" | "clear">("keep");
const notify = ref(false);
const errors = ref<Record<string, string>>({});
const formError = ref("");

// Bumped on every open and every submit. A request only touches the form
// while its token is still current, so a slow response can't close or
// error a dialog that has since been reopened for someone else.
let submitToken = 0;

// Patterns are week-granular, so returning in the week they left needs a
// caveat. Monday-based; ISO dates compare correctly as strings.
function mondayOf(iso: string) {
  const d = new Date(`${iso}T12:00:00`);
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d.toLocaleDateString("en-CA");
}
const returnsInWeekTheyLeft = computed(() => {
  const last = props.employee?.last_day;
  return !!last && !!startDate.value && mondayOf(startDate.value) <= last;
});

const name = computed(() => {
  const e = props.employee;
  return e ? `${e.title ? `${e.title} ` : ""}${e.first_name} ${e.last_name}` : "";
});
// A hint for the date picker only; the server is the authority.
const earliest = computed(() =>
  props.employee?.last_day ? dayAfter(props.employee.last_day) : undefined,
);

watch(open, (isOpen) => {
  if (!isOpen) return;
  submitToken++;
  startDate.value = today();
  pattern.value = "resume";
  teams.value = "keep";
  notify.value = false;
  errors.value = {};
  formError.value = "";
});

const a11y = (field: string) => ({
  "aria-invalid": !!errors.value[field],
  "aria-describedby": errors.value[field] ? `react-${field}-error` : undefined,
});

async function submit() {
  const emp = props.employee;
  if (!emp) return;

  const token = ++submitToken;
  const ownsForm = () => token === submitToken;
  // Capture everything the messages need now. The checkboxes stay editable
  // while the request runs, and the dialog can reopen for another employee.
  const sent = {
    employeeName: name.value,
    startDate: startDate.value,
    resumePattern: pattern.value === "resume",
    keepTeams: teams.value === "keep",
    notify: notify.value,
  };

  errors.value = {};
  formError.value = "";
  try {
    const result = await reactivate.mutateAsync({
      id: emp.id,
      body: {
        start_date: sent.startDate,
        resume_pattern: sent.resumePattern,
        keep_teams: sent.keepTeams,
        notify: sent.notify,
      },
    });
    if (ownsForm()) open.value = false;

    const notes: string[] = [];
    if (!sent.keepTeams && emp.team_name) {
      notes.push("Assign a team to put them on the schedule.");
    }
    if (result.user_reactivated) notes.push("Their login was turned back on.");
    if (sent.notify && result.notification_sent) notes.push(`Email sent to ${emp.email}.`);

    // No redirect: the employee page is still Django, so opening it is a
    // full page load the person should choose.
    toast.success(`${sent.employeeName} reactivated`, {
      description: notes.join(" ") || undefined,
      action: {
        label: "Open employee",
        onClick: () => window.location.assign(`/schedule/employees/${emp.id}/defaults/`),
      },
    });
    // The reactivation succeeded either way; a failed email is a warning,
    // not an error, and the admin can follow up another way.
    if (sent.notify && !result.notification_sent) {
      toast.warning(result.notification_error ?? "The email couldn't be sent.");
    }
  } catch (e) {
    if (!ownsForm()) return;
    if (e instanceof ApiError && e.status === 422) {
      errors.value = Object.fromEntries(fieldErrorsFromApi(e.data));
      const first = Object.keys(errors.value)[0];
      if (first) document.getElementById(`react-${first}`)?.focus();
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
          <DialogTitle>Reactivate {{ name }}</DialogTitle>
          <DialogDescription>
            Starts a new employment period. Their last day was
            {{ formatDateMedium(employee?.last_day ?? null) }}, and that history stays as it is.
          </DialogDescription>
        </DialogHeader>

        <FormAlert v-if="formError">{{ formError }}</FormAlert>

        <div class="space-y-2">
          <Label for="react-start_date">Start date</Label>
          <Input
            id="react-start_date"
            v-model="startDate"
            type="date"
            :min="earliest"
            v-bind="a11y('start_date')"
          />
          <p v-if="errors.start_date" id="react-start_date-error" class="text-sm text-destructive">
            {{ errors.start_date }}
          </p>
        </div>

        <div class="space-y-2">
          <Label for="react-pattern">Schedule pattern</Label>
          <NativeSelect id="react-pattern" v-model="pattern" class="w-full">
            <option value="resume">Resume their previous pattern</option>
            <option value="fresh">Don't carry over their pattern</option>
          </NativeSelect>
          <p class="text-xs text-muted-foreground">
            <template v-if="pattern === 'resume'">
              Their last pattern carries on from the start date.
              <template v-if="returnsInWeekTheyLeft">
                They're returning in the week they left, so a copied pattern may only start the
                following Monday.
              </template>
            </template>
            <template v-else>
              Any pattern added after they left is deleted. Earlier ones stay in their history.
              <template v-if="returnsInWeekTheyLeft">
                They're returning in the week they left, so the pattern from their earlier stint
                still covers that week and its shifts may show until the following Monday.
              </template>
            </template>
          </p>
        </div>

        <div v-if="employee?.team_name" class="space-y-2">
          <Label for="react-teams">Team</Label>
          <NativeSelect id="react-teams" v-model="teams" class="w-full">
            <option value="keep">Keep {{ employee.team_name }}</option>
            <option value="clear">Remove from all teams</option>
          </NativeSelect>
          <p v-if="teams === 'clear'" class="text-xs text-muted-foreground">
            They won't appear on the schedule until you assign a team.
          </p>
        </div>

        <div class="flex items-start gap-2">
          <input
            id="react-notify"
            v-model="notify"
            type="checkbox"
            class="mt-0.5 size-4 rounded border-input accent-primary"
          />
          <Label for="react-notify" class="font-normal leading-snug">
            Email {{ employee?.email }} to let them know
          </Label>
        </div>

        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            :disabled="reactivate.isPending.value"
            @click="open = false"
          >
            Cancel
          </Button>
          <Button type="submit" :disabled="reactivate.isPending.value">
            {{ reactivate.isPending.value ? "Reactivating…" : "Reactivate" }}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { PhCaretDown, PhCaretUp, PhCaretUpDown } from "@phosphor-icons/vue";
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import EmployeeCreateDialog from "@/components/Settings/Employees/EmployeeCreateDialog.vue";
import ReactivateEmployeeDialog from "@/components/Settings/Employees/ReactivateEmployeeDialog.vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateMedium } from "@/lib/format";
import { meQueryOptions } from "@/queries/me";
import { employeesQueryOptions } from "@/queries/Settings/employees";
import type { Employee, EmployeeStatus } from "@/types/Settings/employee";

// Every section receives this; the employees list has no detail view
// (rows link out to the Django employee page).
defineProps<{ itemId?: string }>();

const { data: me } = useQuery(meQueryOptions());
const companyId = computed(() => me.value?.current_company_id ?? null);

type SortKey = "name" | "team" | "role" | "start_date" | "last_day";

const today = new Date().toLocaleDateString("en-CA");

const columns: Array<{ key: SortKey; label: string }> = [
  { key: "name", label: "Name" },
  { key: "team", label: "Team" },
  { key: "role", label: "Role" },
  { key: "start_date", label: "Start date" },
  { key: "last_day", label: "Last day" },
];
const statuses: Array<{ value: EmployeeStatus; label: string }> = [
  { value: "active", label: "Active" },
  { value: "former", label: "Former" },
];

const status = ref<EmployeeStatus>("active");
const search = ref("");
const sortKey = ref<SortKey>("name");
const sortDir = ref<"asc" | "desc">("asc");
const createOpen = ref(false);

// The target is kept after close so the dialog doesn't blank mid-animation.
const reactivateOpen = ref(false);
const reactivateTarget = ref<Employee | null>(null);
function openReactivate(e: Employee) {
  reactivateTarget.value = e;
  reactivateOpen.value = true;
}

const {
  data: employees,
  isPending,
  isError,
} = useQuery(computed(() => employeesQueryOptions(companyId.value, status.value)));

const fullName = (e: Employee) => `${e.title ? `${e.title} ` : ""}${e.first_name} ${e.last_name}`;

function sortValue(e: Employee, key: SortKey): string | null {
  switch (key) {
    case "name":
      return `${e.last_name} ${e.first_name}`.toLowerCase();
    case "team":
      return e.team_name?.toLowerCase() ?? null;
    case "role":
      return e.role_name?.toLowerCase() ?? null;
    case "start_date":
      return e.start_date; // ISO dates sort as strings
    case "last_day":
      return e.last_day;
  }
}

const rows = computed(() => {
  const q = search.value.trim().toLowerCase();
  const list = (employees.value ?? []).filter(
    (e) => !q || fullName(e).toLowerCase().includes(q) || e.email.toLowerCase().includes(q),
  );
  const dir = sortDir.value === "asc" ? 1 : -1;
  const byName = (a: Employee, b: Employee) =>
    (sortValue(a, "name") ?? "").localeCompare(sortValue(b, "name") ?? "");
  return [...list].sort((a, b) => {
    const av = sortValue(a, sortKey.value);
    const bv = sortValue(b, sortKey.value);
    if (av === bv) return byName(a, b);
    if (av === null) return 1; // empty values always sort last
    if (bv === null) return -1;
    return av.localeCompare(bv) * dir;
  });
});

function toggleSort(key: SortKey) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === "asc" ? "desc" : "asc";
  } else {
    sortKey.value = key;
    sortDir.value = "asc";
  }
}
const ariaSort = (key: SortKey) =>
  sortKey.value !== key ? "none" : sortDir.value === "asc" ? "ascending" : "descending";
const sortIcon = (key: SortKey) =>
  sortKey.value !== key ? PhCaretUpDown : sortDir.value === "asc" ? PhCaretUp : PhCaretDown;

const emptyMessage = computed(() =>
  search.value.trim()
    ? `No employees match “${search.value.trim()}”.`
    : status.value === "active"
      ? "No active employees yet."
      : "No former employees.",
);
</script>

<template>
  <section>
    <header class="mb-6 flex items-start justify-between gap-4">
      <div>
        <h2 class="text-xl font-semibold">Employees</h2>
        <p class="text-sm text-muted-foreground">
          Everyone on the schedule. Select a name to edit their details and shifts.
        </p>
      </div>
      <Button type="button" @click="createOpen = true">Add employee</Button>
    </header>

    <div class="mb-4 flex flex-wrap items-center gap-3">
      <div class="min-w-48 flex-1 sm:max-w-xs">
        <Label for="employee-search" class="sr-only">Search employees</Label>
        <Input
          id="employee-search"
          v-model="search"
          type="search"
          placeholder="Search by name or email"
          autocomplete="off"
        />
      </div>

      <div role="group" aria-label="Employee status" class="inline-flex rounded-md border p-0.5">
        <Button
          v-for="s in statuses"
          :key="s.value"
          type="button"
          size="sm"
          :variant="status === s.value ? 'default' : 'ghost'"
          :aria-pressed="status === s.value"
          @click="status = s.value"
        >
          {{ s.label }}
        </Button>
      </div>

      <p v-if="employees" role="status" class="ml-auto text-sm text-muted-foreground">
        {{ rows.length }} {{ rows.length === 1 ? "employee" : "employees" }}
      </p>
    </div>

    <div v-if="isPending" class="space-y-2" aria-busy="true">
      <Skeleton v-for="n in 5" :key="n" class="h-12 w-full" />
    </div>

    <FormAlert v-else-if="isError">Couldn't load employees. Refresh to try again.</FormAlert>

    <p v-else-if="!rows.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
      {{ emptyMessage }}
    </p>

    <div v-else class="overflow-x-auto rounded-lg border">
      <table class="w-full text-sm">
        <caption class="sr-only">
          {{
            status === "active" ? "Active" : "Former"
          }}
          employees
        </caption>
        <thead class="border-b bg-muted/50 text-left">
          <tr>
            <th
              v-for="col in columns"
              :key="col.key"
              scope="col"
              :aria-sort="ariaSort(col.key)"
              class="px-4 py-2.5 font-medium whitespace-nowrap"
            >
              <button
                type="button"
                class="inline-flex items-center gap-1 rounded-sm outline-none hover:text-foreground focus-visible:ring-[3px] focus-visible:ring-ring/50"
                @click="toggleSort(col.key)"
              >
                {{ col.label }}
                <component :is="sortIcon(col.key)" class="size-3.5" aria-hidden="true" />
              </button>
            </th>
            <th v-if="status === 'former'" scope="col" class="px-4 py-2.5">
              <span class="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="e in rows" :key="e.id" class="border-b last:border-0 hover:bg-muted/30">
            <td class="px-4 py-3">
              <!-- Full page load: the employee page is a Django template, not a Vue route. -->
              <a
                v-if="!e.last_day || e.last_day >= today"
                :href="`/schedule/employees/${e.id}/defaults/`"
                class="rounded-sm font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-[3px] focus-visible:ring-ring/50"
              >
                {{ fullName(e) }}
              </a>
              <span v-else class="font-medium">{{ fullName(e) }}</span>
              <p class="text-xs text-muted-foreground">{{ e.email }}</p>
            </td>
            <td class="px-4 py-3">
              <span v-if="e.team_name">{{ e.team_name }}</span>
              <span v-else class="text-amber-700 dark:text-amber-400">
                No team<span class="sr-only"> (not shown in team views)</span>
              </span>
            </td>
            <td class="px-4 py-3">
              <span v-if="e.role_name">{{ e.role_name }}</span>
              <span v-else class="text-muted-foreground">—</span>
            </td>
            <td class="px-4 py-3 whitespace-nowrap">{{ formatDateMedium(e.start_date) }}</td>
            <td class="px-4 py-3 whitespace-nowrap">{{ formatDateMedium(e.last_day) }}</td>
            <td v-if="status === 'former'" class="px-4 py-3 text-right">
              <Button
                type="button"
                variant="outline"
                size="sm"
                :aria-label="`Reactivate ${fullName(e)}`"
                @click="openReactivate(e)"
              >
                Reactivate
              </Button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <EmployeeCreateDialog v-model:open="createOpen" />
    <ReactivateEmployeeDialog v-model:open="reactivateOpen" :employee="reactivateTarget" />
  </section>
</template>

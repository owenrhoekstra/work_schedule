<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed } from "vue";
import SettingsCompanyBilling from "@/components/Settings/SettingsCompanyBilling.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useSettingsForm } from "@/composables/Settings/useSettingsForm";
import { meQueryOptions } from "@/queries/me";
import { companyQueryOptions, useUpdateCompany } from "@/queries/Settings/company";

// Every section receives this; the company form has no detail view.
defineProps<{ itemId?: string }>();

const { data: me } = useQuery(meQueryOptions());
const companyId = computed(() => me.value?.current_company_id ?? null);

const {
  data: company,
  isPending,
  isError,
} = useQuery(computed(() => companyQueryOptions(companyId.value)));
const update = useUpdateCompany(companyId);

const { values, isDirty, saving, saved, submit, reset, formError, fieldErrors } = useSettingsForm({
  source: company,
  fields: ["name", "allow_member_view_all"],
  save: (v) => update.mutateAsync(v),
});

const a11y = (field: keyof typeof fieldErrors) => ({
  "aria-invalid": !!fieldErrors[field],
  "aria-describedby": fieldErrors[field] ? `${field}-error` : undefined,
});
</script>

<template>
  <div class="max-w-2xl space-y-10">
    <section>
      <header class="mb-6">
        <h2 class="text-xl font-semibold">Company</h2>
        <p class="text-sm text-muted-foreground">Your company's name and visibility settings.</p>
      </header>

      <div v-if="isPending" class="space-y-6" aria-busy="true">
        <Skeleton class="h-10 w-full" />
        <Skeleton class="h-16 w-full" />
      </div>

      <p
        v-else-if="isError || !company"
        role="alert"
        class="rounded-md border border-destructive/50 bg-destructive/10 px-3 py-2 text-sm text-destructive"
      >
        Couldn't load company settings. Refresh to try again.
      </p>

      <form v-else class="space-y-6" novalidate @submit.prevent="submit">
        <p
          v-if="formError"
          id="form-error"
          role="alert"
          class="rounded-md border border-destructive/50 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          {{ formError }}
        </p>

        <div class="space-y-2">
          <Label for="name">Company name</Label>
          <Input
            id="name"
            v-model="values.name"
            autocomplete="organization"
            v-bind="a11y('name')"
          />
          <p v-if="fieldErrors.name" id="name-error" class="text-sm text-destructive">
            {{ fieldErrors.name }}
          </p>
        </div>

        <div class="flex items-start justify-between gap-4 rounded-lg border p-4">
          <div class="space-y-1">
            <Label for="allow_member_view_all">Members can view all schedules</Label>
            <p id="allow_member_view_all-desc" class="text-sm text-muted-foreground">
              Let members see schedules beyond their own.
            </p>
          </div>
          <Switch
            id="allow_member_view_all"
            v-model="values.allow_member_view_all"
            aria-describedby="allow_member_view_all-desc"
          />
        </div>

        <div class="flex items-center gap-3">
          <Button type="submit" :disabled="!isDirty || saving">
            {{ saving ? "Saving…" : "Save changes" }}
          </Button>
          <Button type="button" variant="outline" :disabled="!isDirty || saving" @click="reset">
            Discard
          </Button>
          <p role="status" class="text-sm text-muted-foreground">{{ saved ? "Saved." : "" }}</p>
        </div>
      </form>
    </section>

    <SettingsCompanyBilling />
  </div>
</template>

<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import FormAlert from "@/components/Settings/FormAlert.vue";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useSettingsForm } from "@/composables/Settings/useSettingsForm";
import { profileQueryOptions, useUpdateProfile } from "@/queries/Settings/profile";

// Every section receives this; profile has no detail view.
defineProps<{ itemId?: string }>();

const { data: profile, isPending, isError } = useQuery(profileQueryOptions());
const update = useUpdateProfile();

const { values, isDirty, saving, saved, submit, reset, formError, fieldErrors } = useSettingsForm({
  source: profile,
  fields: ["first_name", "last_name"],
  save: (_changes, all) => update.mutateAsync(all),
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
        <h2 class="text-xl font-semibold">Profile</h2>
        <p class="text-sm text-muted-foreground">Your account details.</p>
      </header>

      <div v-if="isPending" class="space-y-6" aria-busy="true">
        <Skeleton class="h-10 w-full" />
        <Skeleton class="h-10 w-full" />
      </div>

      <FormAlert v-else-if="isError || !profile">
        Couldn't load your profile. Refresh to try again.
      </FormAlert>

      <form v-else class="space-y-6" novalidate @submit.prevent="submit">
        <FormAlert v-if="formError" id="form-error">{{ formError }}</FormAlert>

        <div class="grid gap-4 sm:grid-cols-2">
          <div class="space-y-2">
            <Label for="first_name">First name</Label>
            <Input
              id="first_name"
              v-model="values.first_name"
              autocomplete="given-name"
              v-bind="a11y('first_name')"
            />
            <p v-if="fieldErrors.first_name" id="first_name-error" class="text-sm text-destructive">
              {{ fieldErrors.first_name }}
            </p>
          </div>
          <div class="space-y-2">
            <Label for="last_name">Last name</Label>
            <Input
              id="last_name"
              v-model="values.last_name"
              autocomplete="family-name"
              v-bind="a11y('last_name')"
            />
            <p v-if="fieldErrors.last_name" id="last_name-error" class="text-sm text-destructive">
              {{ fieldErrors.last_name }}
            </p>
          </div>
        </div>
        <p class="-mt-3 text-xs text-muted-foreground">
          This is your account name. Your name on each company's schedule is set by that company.
        </p>

        <div class="space-y-2">
          <Label for="email">Email</Label>
          <Input
            id="email"
            :model-value="profile.email"
            type="email"
            readonly
            aria-describedby="email-desc"
          />
          <p id="email-desc" class="text-xs text-muted-foreground">
            Used to sign in and to match you to employee records. It can't be changed here.
          </p>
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

    <section aria-labelledby="security-heading">
      <header class="mb-4">
        <h3 id="security-heading" class="text-lg font-semibold">Security</h3>
        <p class="text-sm text-muted-foreground">Password and sign-in.</p>
      </header>

      <div class="flex items-center justify-between gap-4 rounded-lg border p-4">
        <div class="space-y-1">
          <p class="text-sm font-medium">Password</p>
          <p class="text-sm text-muted-foreground">
            You'll be sent a one-time code before you can change it.
          </p>
        </div>
        <!-- Full page load: the password flow is a Django, OTP-gated page. -->
        <Button as-child variant="outline">
          <a href="/accounts/password_change/">Change password</a>
        </Button>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { RouterLink } from "vue-router";
import type { SettingsSection } from "@/components/Settings/sections";

defineProps<{
  sections: SettingsSection[];
  active: SettingsSection;
  itemId?: string;
}>();
</script>

<template>
  <div class="mx-auto flex max-w-6xl gap-10 px-4 py-6">
    <aside class="w-56 shrink-0">
      <h1 class="mb-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
        Settings
      </h1>
      <nav class="flex flex-col gap-1" aria-label="Settings">
        <RouterLink
          v-for="s in sections"
          :key="s.key"
          :to="{ name: 'settings', params: { section: s.key } }"
          class="rounded-md px-3 py-2 text-sm hover:bg-accent"
          :class="{ 'bg-accent font-medium text-accent-foreground': s.key === active.key }"
        >
          {{ s.label }}
        </RouterLink>

        <!-- TEMPORARY (remove in C10): Django settings still owns titles,
             employees, deactivation, and welcome emails. Plain anchor = full page load. -->
        <a
          href="/schedule/settings/"
          class="mt-4 border-t px-3 pt-4 text-sm text-muted-foreground hover:bg-accent"
        >
          Legacy settings
        </a>
      </nav>
    </aside>

    <main class="min-w-0 flex-1">
      <component :is="active.component" :item-id="itemId" />
    </main>
  </div>
</template>

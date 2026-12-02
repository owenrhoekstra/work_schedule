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
  <!--
    Mobile: stacked (nav on top, content below). Desktop (lg+): side
    sidebar with a 224px fixed column, matching the original layout.
    Below lg, a 224px sidebar plus 40px gap consumes nearly all of the
    narrow viewport before the form gets any space.
  -->
  <div class="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6 lg:flex-row lg:gap-10">
    <aside class="lg:w-56 lg:shrink-0">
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
          class="rounded-md px-3 py-2 text-sm text-muted-foreground hover:bg-accent lg:mt-4 lg:border-t lg:pt-4"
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

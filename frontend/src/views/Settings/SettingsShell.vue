<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed } from "vue";
import { RouterLink, RouterView } from "vue-router";
import { isCompanyAdmin, meQueryOptions } from "@/queries/me";

const { data: me } = useQuery(meQueryOptions());

// C4 adds teams, C9 adds profile; later commits append here.
const allItems = [
  { name: "settings-company", label: "Company", adminOnly: true },
];

const items = computed(() =>
  allItems.filter((i) => !i.adminOnly || (me.value && isCompanyAdmin(me.value))),
);
</script>

<template>
  <div class="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6 md:flex-row md:gap-10">
    <aside class="md:w-56 md:shrink-0">
      <h1 class="mb-3 hidden text-xs font-semibold uppercase tracking-wider text-muted-foreground md:block">
        Settings
      </h1>
      <nav class="flex gap-1 overflow-x-auto md:flex-col" aria-label="Settings">
        <RouterLink
          v-for="item in items"
          :key="item.name"
          :to="{ name: item.name }"
          class="whitespace-nowrap rounded-md px-3 py-2 text-sm hover:bg-accent"
          active-class="bg-accent font-medium text-accent-foreground"
        >
          {{ item.label }}
        </RouterLink>

        <!-- TEMPORARY (remove in C10): Django settings still owns titles,
             employees, deactivation, and welcome emails. Plain anchor:
             full page load, not a router link. -->
        <a
          href="/schedule/settings/"
          class="mt-2 whitespace-nowrap rounded-md border-t px-3 py-2 text-sm text-muted-foreground hover:bg-accent md:mt-4 md:rounded-none md:pt-4"
        >
          Legacy settings
        </a>
      </nav>
    </aside>

    <main class="min-w-0 flex-1">
      <RouterView />
    </main>
  </div>
</template>

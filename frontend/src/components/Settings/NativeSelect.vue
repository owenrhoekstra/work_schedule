<script setup lang="ts">
// Plain <select> styled to match Input. Attributes (id, aria-label,
// disabled) fall through onto the <select>. Swap for shadcn Select
// later if you want search/grouping; the call sites won't change.
const model = defineModel<string>();
</script>

<template>
  <select
    v-model="model"
    class="h-9 rounded-md border border-input bg-background px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
  >
    <slot />
  </select>
</template>

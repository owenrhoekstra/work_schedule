<script setup lang="ts">
// Declared so the prop doesn't fall through as an HTML attribute.
defineProps<{ itemId?: string }>();
</script>

<template>
  <section>
    <h2 class="text-xl font-semibold">Company</h2>
    <p class="mt-2 text-sm text-muted-foreground">Profile form goes here.</p>
  </section>
</template>

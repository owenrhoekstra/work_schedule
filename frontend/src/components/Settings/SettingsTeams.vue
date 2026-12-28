<script setup lang="ts">
import TeamDetail from "@/components/Settings/Teams/TeamDetail.vue";
import TeamsList from "@/components/Settings/Teams/TeamsList.vue";

// /settings/teams/ → list, /settings/teams/<id>/ → detail.
defineProps<{ itemId?: string }>();
</script>

<template>
  <TeamDetail v-if="itemId" :key="itemId" :team-id="itemId" />
  <TeamsList v-else />
</template>

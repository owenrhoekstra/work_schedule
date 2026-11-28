<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed } from "vue";
import { useRoute } from "vue-router";
import SettingsDesktop from "@/components/Settings/SettingsDesktop.vue";
import { sections } from "@/components/Settings/sections";
import { meQueryOptions } from "@/queries/me";

const route = useRoute();
const { data: me } = useQuery(meQueryOptions());

const visible = computed(() => (me.value ? sections.filter((s) => s.allowed(me.value!)) : []));
const active = computed(() => visible.value.find((s) => s.key === route.params.section));
const itemId = computed(() => route.params.id as string | undefined);
</script>

<template>
  <SettingsDesktop v-if="active" :sections="visible" :active="active" :item-id="itemId" />
</template>

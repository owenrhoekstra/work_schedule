<script setup lang="ts">
import { computed, ref } from "vue";
import { RouterView, useRoute, useRouter } from "vue-router";
import { toast } from "vue-sonner";
import MenuBar from "@/components/MenuBar.vue";
import PageSkeleton from "@/components/PageSkeleton.vue";
import { Toaster } from "@/components/ui/sonner";
import "vue-sonner/style.css";

const route = useRoute();
const router = useRouter();

function consumeDjangoMessages() {
  const el = document.getElementById("django-messages");
  if (!el?.textContent) return;
  let msgs: Array<{ level: string; text: string }>;
  try {
    msgs = JSON.parse(el.textContent);
  } catch {
    return;
  }
  for (const m of msgs) {
    const fn =
      m.level === "error"
        ? toast.error
        : m.level === "warning"
          ? toast.warning
          : m.level === "success"
            ? toast.success
            : toast.info; // "info" and "debug"
    fn(m.text);
  }
}

// Resolves when the first navigation finishes. Before that, `route`
// is empty and any attempt to infer the current route from the URL
// is unreliable — the shell just renders a skeleton until ready.
const ready = ref(false);
router.isReady().finally(() => {
  ready.value = true;
  consumeDjangoMessages();
});

const showChrome = computed(() => ready.value && !route.meta.public);
const wide = computed(() => route.meta.wide === true);
</script>

<template>
  <MenuBar v-if="showChrome" />

  <div
    :class="[
      showChrome && 'w-full mx-auto px-4 xl:px-8',
      showChrome && (wide ? 'max-w-360' : 'max-w-7xl'),
    ]"
  >
    <main id="main-content" tabindex="-1" :class="['outline-none', showChrome && 'w-full p-6']">
      <PageSkeleton v-if="!ready" />
      <RouterView v-else />
      <Toaster
        rich-colors
        position="bottom-right"
        :expand="true"
        :visible-toasts="5"
        close-button
        :gap="14"
      />
    </main>
  </div>
</template>

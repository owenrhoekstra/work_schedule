<script setup lang="ts">
import FormAlert from "@/components/Settings/FormAlert.vue";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

defineProps<{
  title: string;
  description: string;
  confirmLabel: string;
  pending?: boolean;
  error?: string;
  destructive?: boolean;
}>();
const open = defineModel<boolean>("open", { required: true });
const emit = defineEmits<{ confirm: [] }>();
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent>
      <DialogHeader>
        <DialogTitle>{{ title }}</DialogTitle>
        <DialogDescription>{{ description }}</DialogDescription>
      </DialogHeader>
      <FormAlert v-if="error">{{ error }}</FormAlert>
      <DialogFooter>
        <Button type="button" variant="outline" :disabled="pending" @click="open = false">
          Cancel
        </Button>
        <Button
          type="button"
          :variant="destructive ? 'destructive' : 'default'"
          :disabled="pending"
          @click="emit('confirm')"
        >
          {{ pending ? "Working…" : confirmLabel }}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

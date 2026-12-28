<script setup lang="ts">
import { Button } from "@/components/ui/button";

// STUB. Stripe lands here. Likely shape when it does: a
// ["billing", companyId] query for plan/status/payment-method summary,
// and "Manage billing" opening a Stripe customer-portal session created
// by the backend (the SPA never touches Stripe secrets).
</script>

<template>
  <section aria-labelledby="billing-heading">
    <header class="mb-4">
      <h3 id="billing-heading" class="text-lg font-semibold">Billing</h3>
      <p class="text-sm text-muted-foreground">Plan, payment method, and invoices.</p>
    </header>

    <dl class="divide-y rounded-lg border">
      <div class="flex items-center justify-between gap-4 p-4">
        <dt class="text-sm font-medium">Plan</dt>
        <dd class="text-sm text-muted-foreground">Not set up yet</dd>
      </div>
      <div class="flex items-center justify-between gap-4 p-4">
        <dt class="text-sm font-medium">Payment method</dt>
        <dd class="text-sm text-muted-foreground">None on file</dd>
      </div>
      <div class="flex items-center justify-between gap-4 p-4">
        <dt class="text-sm font-medium">Invoices</dt>
        <dd class="text-sm text-muted-foreground">No invoices yet</dd>
      </div>
    </dl>

    <div class="mt-4 flex items-center gap-3">
      <Button type="button" variant="outline" disabled>Manage billing</Button>
      <p class="text-xs text-muted-foreground">Billing isn't available yet.</p>
    </div>
  </section>
</template>

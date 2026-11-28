<script setup lang="ts">
import { useQuery } from "@tanstack/vue-query";
import { computed, ref } from "vue";
import ConfirmDialog from "@/components/Settings/ConfirmDialog.vue";
import FormAlert from "@/components/Settings/FormAlert.vue";
import MemberGrantDialog from "@/components/Settings/Members/MemberGrantDialog.vue";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { apiMessage } from "@/composables/Settings/apiErrors";
import { useSettingsAccess } from "@/composables/Settings/useSettingsAccess";
import { formatDateMedium } from "@/lib/format";
import {
  membersQueryOptions,
  useApproveMember,
  useRejectMember,
  useRevokeCompanyAdmin,
} from "@/queries/Settings/members";
import type { CompanyMember } from "@/types/Settings/member";

// Every section receives this; members have no detail view.
defineProps<{ itemId?: string }>();

const { me, companyId } = useSettingsAccess();
const {
  data: members,
  isPending,
  isError,
} = useQuery(computed(() => membersQueryOptions(companyId.value)));

const pending = computed(() => (members.value ?? []).filter((x) => x.status === "pending"));
const admins = computed(() =>
  (members.value ?? []).filter((x) => x.status === "active" && x.role === "admin"),
);
const candidates = computed(() =>
  (members.value ?? []).filter((x) => x.status === "active" && x.role === "member"),
);

const approve = useApproveMember(companyId);
const reject = useRejectMember(companyId);
const revoke = useRevokeCompanyAdmin(companyId);
const busy = computed(
  () => approve.isPending.value || reject.isPending.value || revoke.isPending.value,
);

const isSelf = (x: CompanyMember) => me.value?.id === x.user_id;
const error = ref("");

async function doApprove(x: CompanyMember) {
  error.value = "";
  try {
    await approve.mutateAsync(x.user_id);
  } catch (e) {
    error.value = apiMessage(e);
  }
}

// Reject and revoke are consequential, so they go through a confirm dialog.
// `target` is kept after closing so the dialog text doesn't flicker out.
const grantOpen = ref(false);
const confirmOpen = ref(false);
const target = ref<{ kind: "reject" | "revoke"; member: CompanyMember } | null>(null);
const dialogError = ref("");

function ask(kind: "reject" | "revoke", member: CompanyMember) {
  target.value = { kind, member };
  dialogError.value = "";
  confirmOpen.value = true;
}

const confirmCopy = computed(() => {
  const t = target.value;
  if (!t) return { title: "", description: "", label: "" };
  return t.kind === "reject"
    ? {
        title: "Reject this request?",
        description: `${t.member.name} (${t.member.email}) won't get access to this company.`,
        label: "Reject",
      }
    : {
        title: "Revoke admin?",
        description: `${t.member.name} will stay a member but lose admin access.`,
        label: "Revoke admin",
      };
});

async function confirmAction() {
  const t = target.value;
  if (!t) return;
  dialogError.value = "";
  try {
    if (t.kind === "reject") await reject.mutateAsync(t.member.user_id);
    else await revoke.mutateAsync(t.member.user_id);
    confirmOpen.value = false;
  } catch (e) {
    dialogError.value = apiMessage(e);
  }
}
</script>

<template>
  <div class="max-w-2xl space-y-10">
    <header>
      <h2 class="text-xl font-semibold">Members</h2>
      <p class="text-sm text-muted-foreground">
        People with access to this company, and who can administer it.
      </p>
    </header>

    <FormAlert v-if="error">{{ error }}</FormAlert>

    <div v-if="isPending" class="space-y-3" aria-busy="true">
      <Skeleton class="h-16 w-full" />
      <Skeleton class="h-16 w-full" />
      <Skeleton class="h-16 w-full" />
    </div>

    <FormAlert v-else-if="isError">Couldn't load members. Refresh to try again.</FormAlert>

    <template v-else>
      <section aria-labelledby="pending-heading">
        <h3 id="pending-heading" class="mb-4 text-lg font-semibold">
          Pending requests
          <span v-if="pending.length" class="text-muted-foreground">({{ pending.length }})</span>
        </h3>

        <p v-if="!pending.length" class="rounded-lg border p-6 text-sm text-muted-foreground">
          No pending requests.
        </p>
        <ul v-else class="divide-y rounded-lg border">
          <li v-for="x in pending" :key="x.user_id" class="flex flex-wrap items-center gap-3 p-4">
            <div class="min-w-0 flex-1">
              <p class="truncate font-medium">{{ x.name }}</p>
              <p class="truncate text-sm text-muted-foreground">{{ x.email }}</p>
              <p v-if="x.requested_at" class="text-xs text-muted-foreground">
                Requested {{ formatDateMedium(x.requested_at) }}
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              :disabled="busy"
              :aria-label="`Approve ${x.name}`"
              @click="doApprove(x)"
            >
              Approve
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              :disabled="busy"
              :aria-label="`Reject ${x.name}`"
              @click="ask('reject', x)"
            >
              Reject
            </Button>
          </li>
        </ul>
      </section>

      <section aria-labelledby="admins-heading">
        <header class="mb-4 flex items-start justify-between gap-4">
          <div>
            <h3 id="admins-heading" class="text-lg font-semibold">Admins</h3>
            <p class="text-sm text-muted-foreground">Can manage everything in settings.</p>
          </div>
          <Button type="button" variant="outline" @click="grantOpen = true">Grant admin</Button>
        </header>

        <ul class="divide-y rounded-lg border">
          <li v-for="x in admins" :key="x.user_id" class="flex items-center gap-3 p-4">
            <div class="min-w-0 flex-1">
              <p class="truncate font-medium">
                {{ x.name }}
                <span v-if="isSelf(x)" class="font-normal text-muted-foreground">(you)</span>
              </p>
              <p class="truncate text-sm text-muted-foreground">{{ x.email }}</p>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              :disabled="busy || isSelf(x)"
              :title="isSelf(x) ? 'Ask another admin to change your access' : undefined"
              :aria-label="`Revoke admin from ${x.name}`"
              @click="ask('revoke', x)"
            >
              Revoke
            </Button>
          </li>
        </ul>
      </section>
    </template>

    <MemberGrantDialog v-model:open="grantOpen" :candidates="candidates" />

    <ConfirmDialog
      v-model:open="confirmOpen"
      :title="confirmCopy.title"
      :description="confirmCopy.description"
      :confirm-label="confirmCopy.label"
      destructive
      :pending="reject.isPending.value || revoke.isPending.value"
      :error="dialogError"
      @confirm="confirmAction"
    />
  </div>
</template>

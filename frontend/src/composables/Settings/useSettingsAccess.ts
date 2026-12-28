import { useQuery } from "@tanstack/vue-query";
import { computed } from "vue";
import { canManageTeam, isCompanyAdmin, meQueryOptions } from "@/queries/me";

// UX gating only; the API enforces authz. One place for "who am I here".
export function useSettingsAccess() {
  const { data: me } = useQuery(meQueryOptions());
  const companyId = computed(() => me.value?.current_company_id ?? null);
  const companyAdmin = computed(() => !!me.value && isCompanyAdmin(me.value));
  const canManage = (teamId: string) => !!me.value && canManageTeam(me.value, teamId);
  return { me, companyId, companyAdmin, canManage };
}

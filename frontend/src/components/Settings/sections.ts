import { type Component, defineAsyncComponent } from "vue";
import { type CurrentUser, isAnyAdmin, isCompanyAdmin } from "@/queries/me";

export interface SettingsSection {
  key: string; // URL segment: /settings/<key>/
  label: string;
  component: Component;
  allowed: (me: CurrentUser) => boolean; // UX only; the API enforces authz
}

// Async components keep the router import cheap and code-split each section.
// C4 appends teams, C9 appends profile.
export const sections: SettingsSection[] = [
  {
    key: "company",
    label: "Company",
    component: defineAsyncComponent(() => import("@/components/Settings/SettingsCompany.vue")),
    allowed: isCompanyAdmin,
  },
  {
    key: "teams",
    label: "Teams",
    component: defineAsyncComponent(() => import("@/components/Settings/SettingsTeams.vue")),
    allowed: isAnyAdmin,
  },
  {
    key: "employees",
    label: "Employees",
    component: defineAsyncComponent(() => import("@/components/Settings/SettingsEmployees.vue")),
    allowed: isCompanyAdmin,
  },
  {
    key: "titles",
    label: "Titles",
    component: defineAsyncComponent(() => import("@/components/Settings/SettingsTitles.vue")),
    allowed: isCompanyAdmin,
  },
  {
    key: "access",
    label: "Access",
    component: defineAsyncComponent(() => import("@/components/Settings/SettingsMembers.vue")),
    allowed: isCompanyAdmin,
  },
  {
    key: "profile",
    label: "Profile",
    component: defineAsyncComponent(() => import("@/components/Settings/SettingsProfile.vue")),
    allowed: () => true,
  },
];

// null = user can see no settings section at all
export function landing(me: CurrentUser): string | null {
  return sections.find((s) => s.allowed(me))?.key ?? null;
}

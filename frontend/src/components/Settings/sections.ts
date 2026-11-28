import { type Component, defineAsyncComponent } from "vue";
import { type CurrentUser, isCompanyAdmin } from "@/queries/me";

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
    component: defineAsyncComponent(() => import("./SettingsCompany.vue")),
    allowed: isCompanyAdmin,
  },
];

// null = user can see no settings section at all
export function landing(me: CurrentUser): string | null {
  return sections.find((s) => s.allowed(me))?.key ?? null;
}

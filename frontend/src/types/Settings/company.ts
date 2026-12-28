// The server also returns slug, site_url and app_name. They are
// internal/fixed, so the settings UI neither shows nor sends them.
export interface Company {
  id: string;
  name: string;
  allow_member_view_all: boolean;
}

// What the form is allowed to send.
export type CompanyUpdate = Partial<Omit<Company, "id">>;

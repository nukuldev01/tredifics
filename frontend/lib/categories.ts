// Shared helpers for admin-managed categories (Catalog -> Categories).
// "Show in menu" drives the header + footer links; "Show on homepage"
// drives the Shop by Category tiles. Empty categories are already removed
// by the API.

export type ShopCategory = {
  id?: number;
  name: string;
  slug: string;
  image_url?: string;
  image_alt?: string;
  sort_order?: number;
  show_in_menu?: boolean;
  show_on_homepage?: boolean;
  product_count?: number;
};

// Used only if the API can't be reached, so the site never shows an empty menu.
export const FALLBACK_MENU: ShopCategory[] = [
  { name: "Kurti", slug: "kurti" },
  { name: "Saree", slug: "saree" },
  { name: "Dress", slug: "dress" },
  { name: "Lehenga", slug: "lehenga" },
  { name: "Co-ord", slug: "co-ord-set" },
];

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Accepts either a paginated `{results: [...]}` body or a plain array. */
export function categoryList(data: unknown): ShopCategory[] {
  if (Array.isArray(data)) return data as ShopCategory[];
  const results = (data as { results?: unknown })?.results;
  return Array.isArray(results) ? (results as ShopCategory[]) : [];
}

export function menuCategories(list: ShopCategory[]): ShopCategory[] {
  return list.filter((c) => c.show_in_menu !== false);
}

/** Admin-ticked tiles (max 9). If none are ticked, the 6 biggest categories. */
export function homepageCategories(list: ShopCategory[]): ShopCategory[] {
  const ticked = list.filter((c) => c.show_on_homepage);
  if (ticked.length) return ticked.slice(0, 9);
  return [...list]
    .sort((a, b) => (b.product_count ?? 0) - (a.product_count ?? 0))
    .slice(0, 6);
}

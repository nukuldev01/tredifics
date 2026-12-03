"use client";
import { useEffect, useRef } from "react";
import useSWR from "swr";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import { api, fetcher } from "@/lib/api";
import { useAuth } from "@/lib/auth";

type WishlistRow = {
  id: number;
  product: any;
  created_at: string;
};

/**
 * Guest wishlist: kept in the browser until the customer signs in, then
 * merged into their account. Stores id + slug so the wishlist page can show
 * the products without an account.
 */
type GuestItem = { id: number; slug?: string };
type GuestState = {
  items: GuestItem[];
  toggle: (item: GuestItem) => boolean; // returns new wishlisted state
  clear: () => void;
};

export const useGuestWishlist = create<GuestState>()(
  persist(
    (set, get) => ({
      items: [],
      toggle: (item) => {
        const exists = get().items.some((i) => i.id === item.id);
        set({
          items: exists
            ? get().items.filter((i) => i.id !== item.id)
            : [...get().items, item],
        });
        return !exists;
      },
      clear: () => set({ items: [] }),
    }),
    { name: "tredific-guest-wishlist" }
  )
);

let merging: Promise<void> | null = null;

/** Wishlist hook used by the heart buttons and the wishlist page. */
export function useWishlist() {
  const user = useAuth((s) => s.user);
  const guest = useGuestWishlist();
  const key = user ? "/wishlist/" : null;
  const { data, mutate, isLoading } = useSWR<any>(key, fetcher, {
    revalidateOnFocus: false,
  });
  const rows: WishlistRow[] = Array.isArray(data) ? data : data?.results || [];
  const mergedFor = useRef<number | null>(null);

  // After sign-in, move guest items into the account (once per user).
  useEffect(() => {
    if (!user || mergedFor.current === user.id) return;
    mergedFor.current = user.id;
    const pending = useGuestWishlist.getState().items;
    if (!pending.length) return;
    if (!merging) {
      merging = Promise.all(
        pending.map((i) =>
          api.post("/wishlist/", { product_id: i.id }).catch(() => null)
        )
      )
        .then(() => {
          useGuestWishlist.getState().clear();
        })
        .finally(() => {
          merging = null;
        });
    }
    merging.then(() => mutate());
  }, [user, mutate]);

  const serverIds = new Set(rows.map((r) => r.product?.id));

  const isWishlisted = (productId: number) =>
    user ? serverIds.has(productId) : guest.items.some((i) => i.id === productId);

  /** Instant (optimistic) toggle; rolls back if the server refuses. */
  const toggle = async (productId: number, slug?: string) => {
    if (!user) {
      const wishlisted = guest.toggle({ id: productId, slug });
      return { ok: true, wishlisted, guest: true };
    }
    const was = serverIds.has(productId);
    const optimistic = was
      ? rows.filter((r) => r.product?.id !== productId)
      : [...rows, { id: -productId, product: { id: productId, slug }, created_at: "" }];
    try {
      await mutate(
        async () => {
          await api.post("/wishlist/toggle/", { product_id: productId });
          return undefined; // revalidate from the server afterwards
        },
        {
          optimisticData: optimistic,
          rollbackOnError: true,
          populateCache: false,
          revalidate: true,
        }
      );
      return { ok: true, wishlisted: !was, guest: false };
    } catch {
      // Session expired and refresh failed: the auth store is now signed
      // out, so keep the item as a guest item instead of losing the click.
      if (!useAuth.getState().user) {
        const wishlisted = useGuestWishlist.getState().toggle({ id: productId, slug });
        return { ok: true, wishlisted, guest: true };
      }
      return { ok: false, wishlisted: was, guest: false };
    }
  };

  return {
    rows,
    guestItems: guest.items,
    isLoading: !!user && isLoading,
    toggle,
    isWishlisted,
    refresh: mutate,
    count: user ? rows.length : guest.items.length,
  };
}

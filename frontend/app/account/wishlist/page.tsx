"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useAuth } from "@/lib/auth";
import { useWishlist } from "@/lib/wishlist";
import ProductCard from "@/components/ProductCard";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Loads full product cards for a signed-out visitor's saved items. */
function useGuestProducts(items: { id: number; slug?: string }[]) {
  const [products, setProducts] = useState<any[] | null>(null);
  const slugs = items.map((i) => i.slug).filter(Boolean).join(",");
  useEffect(() => {
    let alive = true;
    const list = slugs ? slugs.split(",") : [];
    if (!list.length) {
      setProducts([]);
      return;
    }
    Promise.all(
      list.map((slug) =>
        fetch(`${API}/api/products/${slug}/`)
          .then((r) => (r.ok ? r.json() : null))
          .catch(() => null)
      )
    ).then((rows) => alive && setProducts(rows.filter(Boolean)));
    return () => {
      alive = false;
    };
  }, [slugs]);
  return products;
}

export default function WishlistPage() {
  const user = useAuth((s) => s.user);
  const { rows, guestItems, isLoading } = useWishlist();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  const guestProducts = useGuestProducts(user ? [] : guestItems);

  const products = user
    ? rows.map((r) => r.product).filter((p) => p && p.images)
    : guestProducts || [];
  const loading = !mounted || (user ? isLoading : guestProducts === null);

  return (
    <div className="max-w-page mx-auto px-4 md:px-8 py-10">
      <div className="mb-6 flex items-end justify-between flex-wrap gap-3">
        <div>
          <p className="text-xs uppercase tracking-widest text-neutral-500">
            Saved for later
          </p>
          <h1 className="font-serif text-3xl md:text-4xl mt-1">Your Wishlist</h1>
        </div>
        {mounted && user ? (
          <Link href="/account" className="text-sm underline">
            Back to account
          </Link>
        ) : null}
      </div>

      {mounted && !user && guestItems.length > 0 && (
        <div className="mb-6 border border-neutral-200 bg-cream/40 p-4 text-sm flex flex-wrap items-center justify-between gap-3">
          <span>These items are saved on this device only. Sign in to keep them on every device.</span>
          <Link
            href={"/account?next=" + encodeURIComponent("/account/wishlist")}
            className="bg-ink text-white px-4 py-2 text-xs uppercase tracking-wider"
          >
            Sign in
          </Link>
        </div>
      )}

      {loading && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-x-3 gap-y-8">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="aspect-[3/4] bg-neutral-100 animate-pulse" />
          ))}
        </div>
      )}

      {!loading && products.length === 0 && (
        <div className="py-20 text-center text-neutral-500">
          <p>Your wishlist is empty. Tap the ♡ on any product to save it here.</p>
          <Link href="/collections/all" className="inline-block mt-5 underline">
            Discover new arrivals →
          </Link>
        </div>
      )}

      {!loading && products.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-x-3 gap-y-8 md:gap-x-5">
          {products.map((p: any) => (
            <ProductCard key={p.id} product={p} />
          ))}
        </div>
      )}
    </div>
  );
}

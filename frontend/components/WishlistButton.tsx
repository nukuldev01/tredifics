"use client";
import { useEffect, useState } from "react";
import { Heart } from "lucide-react";
import { useWishlist } from "@/lib/wishlist";

type Props = {
  productId: number;
  slug?: string;
  className?: string;
  size?: number;
  showLabel?: boolean;
};

export default function WishlistButton({
  productId, slug, className = "", size = 18, showLabel = false,
}: Props) {
  const { isWishlisted, toggle } = useWishlist();
  const [mounted, setMounted] = useState(false);
  const [bouncing, setBouncing] = useState(false);
  const [toast, setToast] = useState("");

  // Wishlist state lives in the browser; render it only after hydration so
  // server and client HTML match.
  useEffect(() => setMounted(true), []);
  const active = mounted && isWishlisted(productId);

  const handle = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setBouncing(true);
    setTimeout(() => setBouncing(false), 400);
    const r = await toggle(productId, slug);
    if (!r.ok) {
      setToast("Couldn't update wishlist — try again");
    } else if (r.wishlisted && r.guest) {
      setToast("Saved — sign in to keep it on all devices");
    } else {
      setToast(r.wishlisted ? "Added to wishlist" : "Removed from wishlist");
    }
    setTimeout(() => setToast(""), 2200);
  };

  return (
    <span className="relative inline-flex">
      <button
        type="button"
        onClick={handle}
        aria-label={active ? "Remove from wishlist" : "Add to wishlist"}
        aria-pressed={active}
        className={`inline-flex items-center gap-1.5 transition-transform ${
          bouncing ? "scale-125" : "scale-100"
        } ${className}`}
      >
        <Heart
          size={size}
          className={
            active
              ? "fill-rust text-rust"
              : "text-ink/70 hover:text-rust transition-colors"
          }
        />
        {showLabel && (
          <span className="text-xs uppercase tracking-wider">
            {active ? "Saved" : "Save"}
          </span>
        )}
      </button>
      {toast && (
        <span
          role="status"
          className="absolute right-0 top-full mt-2 z-30 whitespace-nowrap bg-ink text-white text-[11px] px-2.5 py-1.5 shadow-lg pointer-events-none"
        >
          {toast}
        </span>
      )}
    </span>
  );
}

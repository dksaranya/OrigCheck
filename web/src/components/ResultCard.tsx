import { ExternalLink, ShieldCheck, ShieldAlert, ShieldQuestion, ShoppingBag } from "lucide-react";
import { Link } from "react-router-dom";
import type { SearchResultItem } from "../types";
import { formatPrice, laymanVerdict, platformLabel } from "../utils";

export function ResultCard({ item, rank }: { item: SearchResultItem; rank?: number }) {
  const { listing, authenticity } = item;
  const id = item.listing_id || listing.id;
  const authLabel = authenticity?.authenticity_label;
  const isFake = authLabel === "likely_fake" || authLabel === "suspicious";
  const isSale = authLabel === "likely_authentic_sale";

  return (
    <article
      className={`relative overflow-hidden rounded-2xl border transition hover:shadow-lg ${
        isFake
          ? "border-rose-500/25 bg-gradient-to-br from-rose-950/40 to-surface-800/80"
          : "border-white/10 bg-gradient-to-br from-surface-800/90 to-surface-900/90 hover:border-brand-500/30"
      }`}
    >
      {rank != null && (
        <div className="absolute left-0 top-0 rounded-br-xl bg-brand-600/90 px-3 py-1 text-xs font-bold text-white">
          #{rank} cheapest
        </div>
      )}

      <div className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center">
        <div className="shrink-0">
          {listing.images?.[0] ? (
            <img
              src={listing.images[0]}
              alt=""
              className="h-28 w-28 rounded-xl border border-white/10 bg-white object-contain p-2"
            />
          ) : (
            <div className="flex h-28 w-28 items-center justify-center rounded-xl border border-white/10 bg-surface-700/50">
              <ShoppingBag className="h-10 w-10 text-slate-600" />
            </div>
          )}
        </div>

        <div className="min-w-0 flex-1">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-white/10 px-3 py-0.5 text-xs font-medium text-slate-300">
              {platformLabel(listing.platform)}
            </span>
            {authenticity?.pack_size && (
              <span className="rounded-full bg-brand-500/15 px-3 py-0.5 text-xs text-brand-300">
                {authenticity.pack_size}
              </span>
            )}
          </div>

          <h3 className="text-base font-semibold leading-snug text-white line-clamp-2">{listing.name}</h3>

          <div className="mt-3 flex flex-wrap items-baseline gap-3">
            <span className="text-3xl font-bold tracking-tight text-white">{formatPrice(listing.price)}</span>
            {listing.mrp && listing.mrp > listing.price && (
              <span className="text-sm text-slate-500 line-through">{formatPrice(listing.mrp)}</span>
            )}
            {isSale && (
              <span className="rounded-full bg-cyan-500/15 px-2 py-0.5 text-xs font-medium text-cyan-300">
                On sale
              </span>
            )}
          </div>

          {authenticity?.authenticity_reason && (
            <p className="mt-3 text-sm leading-relaxed text-slate-400 line-clamp-2">
              {laymanVerdict(authenticity.authenticity_reason)}
            </p>
          )}

          <div className="mt-4 flex flex-wrap gap-2">
            {listing.url && (
              <a
                href={listing.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-xl bg-brand-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-brand-500"
              >
                Buy on {platformLabel(listing.platform)}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            )}
            {id && (
              <Link
                to={`/product/${id}`}
                className="rounded-xl border border-white/10 px-4 py-2.5 text-sm text-slate-300 transition hover:bg-white/5"
              >
                Price history
              </Link>
            )}
          </div>
        </div>

        <div className="shrink-0 sm:text-right">
          <VerdictIcon label={authLabel} />
          <p className="mt-1 text-xs font-medium text-slate-500">
            {authenticity?.authenticity_display?.replace(/^Likely /, "") || "Checked"}
          </p>
        </div>
      </div>
    </article>
  );
}

function VerdictIcon({ label }: { label?: string }) {
  if (label === "likely_fake" || label === "suspicious") {
    return <ShieldAlert className="h-8 w-8 text-rose-400" />;
  }
  if (label === "likely_authentic" || label === "likely_authentic_sale" || label === "brand_official") {
    return <ShieldCheck className="h-8 w-8 text-emerald-400" />;
  }
  return <ShieldQuestion className="h-8 w-8 text-amber-400" />;
}

export function OfficialBaselineCard({
  product,
  brandName,
  packSize,
}: {
  product: SearchResultItem["listing"];
  brandName?: string;
  packSize?: string | null;
}) {
  return (
    <div className="rounded-2xl border border-violet-500/30 bg-gradient-to-br from-violet-950/30 to-surface-900/80 p-6">
      <p className="text-xs font-semibold uppercase tracking-widest text-violet-400">Brand official price</p>
      <div className="mt-4 flex flex-col gap-4 sm:flex-row sm:items-center">
        {product.images?.[0] && (
          <img
            src={product.images[0]}
            alt=""
            className="h-24 w-24 rounded-xl border border-white/10 bg-white object-contain p-1"
          />
        )}
        <div className="min-w-0 flex-1">
          <h2 className="text-lg font-semibold text-white">{product.name}</h2>
          <p className="mt-1 text-3xl font-bold text-white">{formatPrice(product.price)}</p>
          <p className="mt-2 text-sm text-violet-200/70">
            This is the real product on {brandName || "the brand"}&apos;s website
            {packSize ? ` · ${packSize} pack` : ""}.
          </p>
          {product.url && (
            <a
              href={product.url}
              target="_blank"
              rel="noreferrer"
              className="mt-3 inline-flex items-center gap-1 text-sm text-violet-300 hover:underline"
            >
              View on official site <ExternalLink className="h-3 w-3" />
            </a>
          )}
        </div>
      </div>
    </div>
  );
}

export function LinkVerdictCard({
  verdict,
  product,
  url,
  brandName,
  packSize,
}: {
  verdict: import("../types").AuthenticityClassification;
  product: SearchResultItem["listing"];
  url: string;
  brandName?: string;
  packSize?: string | null;
}) {
  const label = verdict.authenticity_label;
  const isGood =
    label === "likely_authentic" || label === "likely_authentic_sale" || label === "brand_official";
  const isBad = label === "likely_fake";

  const ring = isBad
    ? "from-rose-600/20 to-surface-900 ring-rose-500/30"
    : isGood
      ? "from-emerald-600/15 to-surface-900 ring-emerald-500/25"
      : "from-amber-600/15 to-surface-900 ring-amber-500/25";

  return (
    <div className={`rounded-3xl bg-gradient-to-br p-px ring-1 ${ring}`}>
      <div className="rounded-[23px] bg-surface-900/95 p-6 sm:p-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start">
          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/5">
            <VerdictIcon label={label} />
          </div>

          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold uppercase tracking-widest text-slate-500">Your link</p>
            <h2 className="mt-1 font-display text-2xl font-bold text-white sm:text-3xl">
              {verdict.authenticity_display}
            </h2>
            <p className="mt-3 max-w-2xl text-base leading-relaxed text-slate-300">
              {laymanVerdict(verdict.authenticity_reason)}
            </p>

            <div className="mt-6 flex flex-wrap gap-4 rounded-xl bg-white/5 p-4">
              <div>
                <p className="text-xs text-slate-500">Store</p>
                <p className="font-medium text-white">{platformLabel(String(product.platform))}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Price</p>
                <p className="font-medium text-white">{formatPrice(product.price)}</p>
              </div>
              {(packSize || verdict.pack_size) && (
                <div>
                  <p className="text-xs text-slate-500">Pack size</p>
                  <p className="font-medium text-brand-300">{packSize || verdict.pack_size}</p>
                </div>
              )}
              {brandName && (
                <div>
                  <p className="text-xs text-slate-500">Compared to</p>
                  <p className="font-medium text-white">{brandName} official</p>
                </div>
              )}
            </div>

            <a
              href={url}
              target="_blank"
              rel="noreferrer"
              className="mt-4 inline-flex items-center gap-1 text-sm text-brand-400 hover:underline"
            >
              Open your link <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}

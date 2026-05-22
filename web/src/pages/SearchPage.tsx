import { AlertTriangle, Link2, Loader2, Package, Shield } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import type { UrlAnalysisResponse } from "../types";
import { LinkVerdictCard, OfficialBaselineCard, ResultCard } from "../components/ResultCard";

export function SearchPage() {
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<UrlAnalysisResponse | null>(null);

  async function handleAnalyze(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const data = await api.analyzeUrl({ url: url.trim() });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  const legit = result?.legit_products ?? [];
  const fake = result?.fake_products ?? [];
  const pack = result?.target_pack_size;

  return (
    <div className="mx-auto max-w-4xl space-y-10 pb-16">
      {/* Hero */}
      <section className="text-center pt-4">
        <div className="mx-auto mb-6 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-500 to-brand-700 shadow-lg shadow-brand-600/25">
          <Shield className="h-7 w-7 text-white" />
        </div>
        <h1 className="font-display text-4xl font-bold tracking-tight text-white sm:text-5xl">
          Is this product real?
        </h1>
        <p className="mx-auto mt-4 max-w-xl text-lg text-slate-400">
          Paste any product link. We check it against the brand&apos;s official website, then find the best prices
          for the <strong className="font-medium text-slate-300">same pack size</strong> on Amazon, Flipkart, Meesho &amp; more.
        </p>
      </section>

      {/* Search */}
      <form
        onSubmit={handleAnalyze}
        className="overflow-hidden rounded-3xl border border-white/10 bg-surface-800/50 shadow-2xl shadow-black/20 backdrop-blur-xl"
      >
        <div className="p-6 sm:p-8">
          <label className="mb-3 block text-sm font-medium text-slate-300">Product link</label>
          <div className="relative">
            <Link2 className="absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-500" />
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Paste link from Amazon, Flipkart, Nykaa, Meesho…"
              className="w-full rounded-2xl border border-white/10 bg-surface-950/80 py-4 pl-12 pr-4 text-base text-white placeholder:text-slate-600 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25"
            />
          </div>
          <button
            type="submit"
            disabled={loading || url.length < 12}
            className="mt-5 w-full rounded-2xl bg-gradient-to-r from-brand-600 to-brand-500 py-4 text-base font-semibold text-white shadow-lg shadow-brand-600/20 transition hover:from-brand-500 hover:to-brand-400 disabled:opacity-50"
          >
            {loading ? (
              <span className="inline-flex items-center gap-2">
                <Loader2 className="h-5 w-5 animate-spin" />
                Checking your product…
              </span>
            ) : (
              "Check authenticity & prices"
            )}
          </button>
        </div>
      </form>

      {error && (
        <div className="flex items-center gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 px-5 py-4 text-rose-200">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-10">
          {result.link_verdict && (
            <LinkVerdictCard
              verdict={result.link_verdict}
              product={result.reference_product}
              url={result.reference_url}
              brandName={result.brand_display || result.scope.brand_display}
              packSize={pack}
            />
          )}

          {result.official_baseline && result.official_baseline.url !== result.reference_url && (
            <OfficialBaselineCard
              product={result.official_baseline}
              brandName={result.brand_display || result.scope.brand_display}
              packSize={pack}
            />
          )}

          {pack && (
            <div className="flex items-start gap-3 rounded-2xl border border-brand-500/25 bg-brand-500/10 px-5 py-4">
              <Package className="mt-0.5 h-5 w-5 shrink-0 text-brand-400" />
              <div>
                <p className="font-medium text-brand-200">
                  Comparing only <span className="text-white">{pack}</span> packs
                </p>
                <p className="mt-1 text-sm text-brand-200/70">
                  {result.pack_size_note ||
                    `We matched the pack size from your link. Other sizes (30g, 50g, etc.) are not included.`}
                </p>
              </div>
            </div>
          )}

          {result.partial_reference && result.reference_note && (
            <p className="text-center text-sm text-amber-300/90">{result.reference_note}</p>
          )}

          {/* Summary pills */}
          <div className="grid grid-cols-3 gap-3">
            <StatPill label="Your link" value={result.summary.link_verdict_display?.split("—")[0].trim() || "Checked"} />
            <StatPill label="Safe options" value={String(legit.length)} accent="emerald" />
            <StatPill label="Avoid" value={String(fake.length)} accent="rose" />
          </div>

          {/* Legit section */}
          <section>
            <header className="mb-5">
              <h2 className="font-display text-2xl font-bold text-white">Best prices — same product &amp; size</h2>
              <p className="mt-1 text-slate-500">Sorted cheapest first. Meesho is always checked for fakes.</p>
            </header>

            {legit.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-white/10 bg-surface-800/30 px-6 py-12 text-center">
                <Package className="mx-auto h-10 w-10 text-slate-600" />
                <p className="mt-4 font-medium text-slate-300">
                  {pack
                    ? `${pack} pack not found on other stores right now`
                    : "No other matching listings found"}
                </p>
                <p className="mt-2 text-sm text-slate-500">
                  Your link was still verified against the brand website above.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                {legit.map((item, i) => (
                  <ResultCard key={item.listing_id || `legit-${i}`} item={item} rank={i + 1} />
                ))}
              </div>
            )}
          </section>

          {/* Fake section */}
          {fake.length > 0 && (
            <section>
              <header className="mb-5">
                <h2 className="font-display text-2xl font-bold text-rose-300">Products to avoid</h2>
                <p className="mt-1 text-slate-500">Wrong variant, suspicious price, or unreliable seller.</p>
              </header>
              <div className="space-y-4">
                {fake.map((item, i) => (
                  <ResultCard key={item.listing_id || `fake-${i}`} item={item} />
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

function StatPill({
  label,
  value,
  accent,
}: {
  label: string;
  value: string;
  accent?: "emerald" | "rose";
}) {
  const valueColor =
    accent === "emerald" ? "text-emerald-400" : accent === "rose" ? "text-rose-400" : "text-white";
  return (
    <div className="rounded-2xl border border-white/8 bg-surface-800/40 px-4 py-4 text-center">
      <p className={`text-lg font-bold leading-tight ${valueColor}`}>{value}</p>
      <p className="mt-1 text-xs text-slate-500">{label}</p>
    </div>
  );
}

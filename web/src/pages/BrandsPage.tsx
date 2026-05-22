import { ExternalLink, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import type { Brand } from "../types";
import { formatPrice, platformLabel, riskColor } from "../utils";

export function BrandsPage() {
  const [brands, setBrands] = useState<Brand[]>([]);
  const [selected, setSelected] = useState("");
  const [minRisk, setMinRisk] = useState(50);
  const [loading, setLoading] = useState(false);
  const [flagged, setFlagged] = useState<Awaited<ReturnType<typeof api.getBrandFlagged>> | null>(null);

  useEffect(() => {
    api.getBrands().then((r) => {
      setBrands(r.brands);
      if (r.brands.length) setSelected(r.brands[0].id);
    });
  }, []);

  useEffect(() => {
    if (!selected) return;
    setLoading(true);
    api
      .getBrandFlagged(selected, minRisk)
      .then(setFlagged)
      .catch(() => setFlagged(null))
      .finally(() => setLoading(false));
  }, [selected, minRisk]);

  const brand = brands.find((b) => b.id === selected);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl font-bold text-white">Brand Dashboard</h1>
        <p className="mt-2 text-slate-400">Monitor flagged listings across platforms for each brand.</p>
      </div>

      <div className="flex flex-wrap gap-4 rounded-2xl border border-white/10 bg-surface-800/80 p-5">
        <select
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
          className="min-w-[200px] rounded-lg border border-white/10 bg-surface-900 px-4 py-2.5 text-sm text-white"
        >
          {brands.map((b) => (
            <option key={b.id} value={b.id}>{b.display_name}</option>
          ))}
        </select>
        <div className="flex items-center gap-3">
          <label className="text-sm text-slate-400">Min risk</label>
          <input
            type="range"
            min={0}
            max={100}
            value={minRisk}
            onChange={(e) => setMinRisk(Number(e.target.value))}
            className="accent-brand-500"
          />
          <span className="w-8 text-sm font-medium text-white">{minRisk}</span>
        </div>
        {brand && (
          <a
            href={brand.official_url}
            target="_blank"
            rel="noreferrer"
            className="ml-auto inline-flex items-center gap-1 text-sm text-brand-400 hover:underline"
          >
            Official site <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>

      {loading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
        </div>
      ) : flagged ? (
        <>
          <div className="text-sm text-slate-400">
            {flagged.flagged_count} flagged listing{flagged.flagged_count !== 1 ? "s" : ""}
          </div>
          <div className="grid gap-3">
            {flagged.listings.map((l) => (
              <div
                key={l.id}
                className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-white/8 bg-surface-800/60 p-4"
              >
                <div className="min-w-0">
                  <p className="font-medium text-white truncate">{l.name}</p>
                  <p className="text-sm text-slate-500">
                    {platformLabel(l.platform)} · {formatPrice(l.price)}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${riskColor(l.risk_label)}`}>
                    {l.risk_label} · {Math.round(l.risk_score)}
                  </span>
                  <Link to={`/product/${l.id}`} className="text-sm text-brand-400 hover:underline">
                    Report
                  </Link>
                </div>
              </div>
            ))}
            {flagged.listings.length === 0 && (
              <p className="py-12 text-center text-slate-500">No flagged listings at this threshold.</p>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}

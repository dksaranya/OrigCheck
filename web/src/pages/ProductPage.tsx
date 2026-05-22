import { ArrowLeft, ExternalLink, Loader2, TrendingDown, TrendingUp } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import type { ProductReport } from "../types";
import { formatPrice, laymanVerdict, platformLabel, simpleRiskLabel } from "../utils";

export function ProductPage() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<ProductReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    api
      .getProduct(id)
      .then(setReport)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [id]);

  const chartData = useMemo(() => {
    if (!report?.price_history?.length) return [];
    return report.price_history.map((p) => ({
      label: p.week_label || new Date(p.recorded_at).toLocaleDateString("en-IN", { month: "short", day: "numeric" }),
      price: p.price,
    }));
  }, [report]);

  const priceTrend = useMemo(() => {
    if (chartData.length < 2) return null;
    const first = chartData[0].price;
    const last = chartData[chartData.length - 1].price;
    const change = ((last - first) / first) * 100;
    return { change, down: change < 0 };
  }, [chartData]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-32">
        <Loader2 className="h-8 w-8 animate-spin text-brand-400" />
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="py-24 text-center">
        <p className="text-rose-400">{error || "Product not found"}</p>
        <Link to="/" className="mt-4 inline-block text-brand-400 hover:underline">
          ← Back
        </Link>
      </div>
    );
  }

  const { listing, risk, verdict, authentic_reference } = report;
  const summary =
    verdict?.recommended_action ||
    verdict?.verdict_text ||
    (risk ? `This listing was rated: ${simpleRiskLabel(risk.risk_label)}.` : "No extra details available.");

  return (
    <div className="mx-auto max-w-3xl space-y-8 pb-16">
      <Link to="/" className="inline-flex items-center gap-2 text-sm text-slate-400 hover:text-white">
        <ArrowLeft className="h-4 w-4" /> Back to results
      </Link>

      {/* Product header */}
      <div className="overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-surface-800/80 to-surface-900">
        <div className="p-6 sm:p-8">
          <span className="rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-slate-300">
            {platformLabel(listing.platform)}
          </span>
          <h1 className="mt-4 font-display text-2xl font-bold leading-tight text-white">{listing.name}</h1>
          <p className="mt-3 text-4xl font-bold tracking-tight text-white">{formatPrice(listing.price)}</p>
          {listing.mrp && listing.mrp > listing.price && (
            <p className="mt-1 text-slate-500 line-through">MRP {formatPrice(listing.mrp)}</p>
          )}
          {listing.url && (
            <a
              href={listing.url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-5 inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-3 text-sm font-medium text-white hover:bg-brand-500"
            >
              View on {platformLabel(listing.platform)} <ExternalLink className="h-4 w-4" />
            </a>
          )}
        </div>
      </div>

      {/* Plain-language summary */}
      <div className="rounded-2xl border border-white/10 bg-surface-800/50 p-6">
        <h2 className="text-sm font-semibold uppercase tracking-widest text-slate-500">What we found</h2>
        <p className="mt-3 text-lg leading-relaxed text-slate-200">{laymanVerdict(summary)}</p>
        {authentic_reference && (
          <div className="mt-5 rounded-xl bg-emerald-500/10 p-4">
            <p className="text-sm text-emerald-300/80">Official brand price</p>
            <p className="mt-1 font-medium text-white">{authentic_reference.name}</p>
            <p className="text-emerald-400">{formatPrice(authentic_reference.price)}</p>
          </div>
        )}
      </div>

      {/* 6-month price chart */}
      <div className="rounded-2xl border border-white/10 bg-surface-800/50 p-6">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2 className="font-display text-xl font-semibold text-white">Price over last 6 months</h2>
            <p className="mt-1 text-sm text-slate-500">
              {report.price_history_estimated
                ? "Trend based on official price & recent checks"
                : "Based on recorded price checks"}
            </p>
          </div>
          {priceTrend && (
            <div
              className={`flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium ${
                priceTrend.down ? "bg-emerald-500/15 text-emerald-400" : "bg-amber-500/15 text-amber-400"
              }`}
            >
              {priceTrend.down ? <TrendingDown className="h-4 w-4" /> : <TrendingUp className="h-4 w-4" />}
              {Math.abs(priceTrend.change).toFixed(0)}% {priceTrend.down ? "cheaper" : "pricier"} than 6 months ago
            </div>
          )}
        </div>

        {chartData.length > 0 ? (
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="priceGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#339dff" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#339dff" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
              <XAxis
                dataKey="label"
                stroke="#64748b"
                fontSize={11}
                tickLine={false}
                axisLine={false}
                interval="preserveStartEnd"
              />
              <YAxis
                stroke="#64748b"
                fontSize={11}
                tickLine={false}
                axisLine={false}
                tickFormatter={(v) => `₹${v}`}
                width={52}
              />
              <Tooltip
                contentStyle={{
                  background: "#0f1520",
                  border: "1px solid rgba(255,255,255,0.1)",
                  borderRadius: 12,
                  fontSize: 13,
                }}
                formatter={(v: number) => [formatPrice(v), "Price"]}
                labelStyle={{ color: "#94a3b8" }}
              />
              <Area
                type="monotone"
                dataKey="price"
                stroke="#339dff"
                strokeWidth={2.5}
                fill="url(#priceGrad)"
                dot={false}
                activeDot={{ r: 5, fill: "#339dff" }}
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <p className="py-12 text-center text-slate-500">Price history will appear after more checks.</p>
        )}
      </div>
    </div>
  );
}

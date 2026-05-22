import { type RiskScore } from "./types";

export function platformLabel(id: string): string {
  const map: Record<string, string> = {
    amazon: "Amazon",
    flipkart: "Flipkart",
    nykaa: "Nykaa",
    meesho: "Meesho",
    myntra: "Myntra",
    ajio: "AJIO",
    snapdeal: "Snapdeal",
    tatacliq: "Tata CLiQ",
    jiomart: "JioMart",
    blinkit: "Blinkit",
    zepto: "Zepto",
  };
  if (id.startsWith("official_")) {
    const slug = id.replace("official_", "");
    const names: Record<string, string> = {
      the_derma_co: "The Derma Co Official",
    };
    return names[slug] || slug.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()) + " Official";
  }
  return map[id] || id;
}

export function authenticityColor(label?: string): string {
  switch (label) {
    case "reference":
      return "text-brand-300 bg-brand-500/15 border-brand-400/40";
    case "brand_official":
      return "text-violet-300 bg-violet-500/15 border-violet-400/40";
    case "likely_authentic":
      return "text-emerald-400 bg-emerald-400/10 border-emerald-400/30";
    case "likely_authentic_sale":
      return "text-cyan-400 bg-cyan-400/10 border-cyan-400/30";
    case "suspicious":
      return "text-amber-400 bg-amber-400/10 border-amber-400/30";
    case "likely_fake":
      return "text-rose-400 bg-rose-400/10 border-rose-400/30";
    case "unverified":
      return "text-amber-300 bg-amber-500/10 border-amber-400/30";
    default:
      return "text-slate-400 bg-slate-400/10 border-slate-400/30";
  }
}

export function riskColor(label?: string): string {
  switch (label) {
    case "Low":
      return "text-emerald-400 bg-emerald-400/10 border-emerald-400/30";
    case "Medium":
      return "text-amber-400 bg-amber-400/10 border-amber-400/30";
    case "High":
      return "text-orange-400 bg-orange-400/10 border-orange-400/30";
    case "Critical":
      return "text-rose-400 bg-rose-400/10 border-rose-400/30";
    default:
      return "text-slate-400 bg-slate-400/10 border-slate-400/30";
  }
}

export function riskBarColor(label?: string): string {
  switch (label) {
    case "Low":
      return "bg-emerald-500";
    case "Medium":
      return "bg-amber-500";
    case "High":
      return "bg-orange-500";
    case "Critical":
      return "bg-rose-500";
    default:
      return "bg-slate-500";
  }
}

export function formatPrice(n?: number): string {
  if (n == null || n <= 0) return "—";
  return `₹${n.toLocaleString("en-IN")}`;
}

export function signalLabel(name: string): string {
  const labels: Record<string, string> = {
    price_deviation: "Price Deviation",
    seller_trust: "Seller Trust",
    name_manipulation: "Name Manipulation",
    listing_completeness: "Listing Completeness",
    review_authenticity: "Review Authenticity",
  };
  return labels[name] || name;
}

export function topSignals(risk?: RiskScore): { name: string; score: number }[] {
  if (!risk?.signals) return [];
  return [...risk.signals]
    .sort((a, b) => b.score - a.score)
    .slice(0, 5)
    .map((s) => ({ name: signalLabel(s.signal_name), score: s.score }));
}

/** Strip technical jargon for everyday users. */
export function laymanVerdict(text: string): string {
  return text
    .replace(/risk score \d+\/100\.?/gi, "")
    .replace(/\(\d+% name similarity\)/gi, "")
    .replace(/name similarity[^.]*\./gi, "")
    .replace(/anomaly score[^.]*\./gi, "")
    .replace(/Flags?:[^.]*\./gi, "")
    .replace(/Anomaly flags:[^.]*\./gi, "")
    .replace(/per-unit/gi, "per gram")
    .replace(/price_\d+pct_below_reference/gi, "")
    .replace(/seller_not_loaded|zero_for_o|thin_description/gi, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export function simpleRiskLabel(label?: string): string {
  switch (label) {
    case "Low":
      return "Looks fine";
    case "Medium":
      return "Be careful";
    case "High":
    case "Critical":
      return "High risk";
    default:
      return "Checked";
  }
}

import type {
  Brand,
  Category,
  ProductReport,
  SearchResponse,
  SearchScope,
  UrlAnalysisResponse,
} from "./types";

const API = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(typeof err.detail === "string" ? err.detail : JSON.stringify(err.detail) || "Request failed");
  }
  return res.json();
}

export const api = {
  getCategories: () =>
    request<{ categories: Category[] }>("/categories"),

  getBrands: () =>
    request<{ brands: Brand[] }>("/brands"),

  previewScope: (body: {
    query: string;
    category?: string | null;
    brand?: string | null;
  }) =>
    request<SearchScope>("/search/scope", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  search: (body: {
    query: string;
    category?: string | null;
    brand?: string | null;
    limit_per_source?: number;
  }) =>
    request<SearchResponse>("/search", {
      method: "POST",
      body: JSON.stringify({ ...body, limit_per_source: body.limit_per_source ?? 8 }),
    }),

  analyzeUrl: (body: { url: string; limit_per_source?: number }) =>
    request<UrlAnalysisResponse>("/analyze-url", {
      method: "POST",
      body: JSON.stringify({ ...body, limit_per_source: body.limit_per_source ?? 8 }),
      signal: AbortSignal.timeout(180_000),
    }),

  previewUrl: (url: string) =>
    request<{ valid: boolean; parsed?: Record<string, unknown>; error?: string }>(
      "/analyze-url/preview",
      { method: "POST", body: JSON.stringify({ url }) }
    ),

  getProduct: (id: string) =>
    request<ProductReport>(`/product/${id}`),

  getBrandFlagged: (brandId: string, minRisk = 50) =>
    request<{
      brand: Brand;
      flagged_count: number;
      listings: Array<{
        id: string;
        name: string;
        price: number;
        platform: string;
        url: string;
        risk_score: number;
        risk_label: string;
      }>;
    }>(`/brand/${brandId}?min_risk=${minRisk}`),
};

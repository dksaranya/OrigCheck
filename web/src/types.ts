export interface Category {
  id: string;
  display_name: string;
  description: string;
  subcategories: string[];
  platform_count: number;
  brand_count: number;
  platforms: string[];
  brands: string[];
}

export interface Brand {
  id: string;
  display_name: string;
  category: string;
  subcategory?: string;
  also_categories?: string[];
  official_url: string;
}

export interface SearchScope {
  query: string;
  category: string;
  brand: string | null;
  platforms: string[];
  brands: string[];
}

export interface Listing {
  id?: string;
  name: string;
  price: number;
  mrp?: number;
  platform: string;
  url: string;
  seller_name?: string;
  seller_rating?: number;
  review_count?: number;
  images?: string[];
  brand?: string;
  category?: string;
  is_official?: boolean;
}

export interface RiskScore {
  overall_score: number;
  risk_label: string;
  signals?: SignalScore[];
  triggered_flags: string[];
}

export interface SignalScore {
  signal_name: string;
  score: number;
  weight: number;
  flags: string[];
  details: Record<string, unknown>;
}

export interface Verdict {
  verdict_text: string;
  verdict_label: string;
  confidence?: number;
  evidence_points?: string[];
  recommended_action?: string;
}

export interface SearchResultItem {
  listing_id?: string;
  listing: Listing;
  match?: {
    matched_authentic_id?: string;
    matched_authentic_name?: string;
    text_similarity?: number;
    is_likely_match?: boolean;
  };
  risk?: RiskScore;
  verdict?: Verdict;
  authenticity?: AuthenticityClassification;
}

export interface AuthenticityClassification {
  authenticity_label: string;
  authenticity_display: string;
  authenticity_reason: string;
  is_likely_sale: boolean;
  sale_confidence?: number;
  sale_flags?: string[];
  price_vs_reference_pct: number;
  price_compare_mode?: string;
  pack_size?: string | null;
  text_similarity?: number;
}

export interface UrlAnalysisResponse {
  mode: "url_analysis";
  reference_url: string;
  reference_product: Listing & { metadata?: Record<string, unknown> };
  partial_reference?: boolean;
  reference_note?: string;
  official_baseline?: Listing & { metadata?: Record<string, unknown> };
  link_verdict?: AuthenticityClassification;
  target_pack_size?: string | null;
  pack_size_note?: string | null;
  brand_id?: string | null;
  brand_display?: string;
  search_query: string;
  scope: SearchScope & { category_info?: { display_name: string }; brand_display?: string };
  result_count: number;
  scrape_stats?: Record<string, { count: number; error: string | null; url?: string }>;
  legit_products: SearchResultItem[];
  fake_products: SearchResultItem[];
  results: SearchResultItem[];
  summary: {
    total: number;
    by_label: Record<string, number>;
    likely_fake: number;
    likely_authentic: number;
    on_sale: number;
    suspicious: number;
    link_verdict?: string;
    link_verdict_display?: string;
  };
  message?: string | null;
}

export interface SearchResponse {
  query: string;
  scope: SearchScope & { category_info?: { display_name: string }; brand_display?: string };
  result_count: number;
  cached?: boolean;
  scrape_stats?: Record<string, { count: number; error: string | null }>;
  median_price?: number;
  message?: string | null;
  results: SearchResultItem[];
}

export interface ProductReport {
  listing: Listing & { id: string; description?: string; ingredients?: string };
  risk?: RiskScore & {
    price_score?: number;
    seller_score?: number;
    name_score?: number;
    listing_score?: number;
    review_score?: number;
    signal_details?: Record<string, unknown>;
  };
  verdict?: Verdict;
  authentic_reference?: {
    name: string;
    price: number;
    mrp: number;
    official_url: string;
    ingredients?: string;
  };
  price_history?: { price: number; mrp?: number; recorded_at: string; week_label?: string }[];
  price_history_estimated?: boolean;
  price_history_months?: number;
}

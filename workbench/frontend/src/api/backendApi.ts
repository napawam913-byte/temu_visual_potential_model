import type { CompetitionAnalysis, Product } from '../types/product';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

export type BackendProduct = {
  id: string;
  source_product_id: string;
  title: string;
  title_cn?: string | null;
  title_en?: string | null;
  main_image_url?: string | null;
  gallery_image_urls: string[];
  video_url?: string | null;
  source_url?: string | null;
  category_path?: string | null;
  category_level1?: string | null;
  category_level2?: string | null;
  tags: string[];
  price_usd: number;
  gmv_usd: number;
  weekly_sales: number;
  monthly_sales: number;
  review_count: number;
  listing_time?: string | null;
  status: 'active' | 'deleted' | 'sourced';
  source_row_index: number;
  potential_score?: number;
  search_keyword?: string;
  recommendation?: 'recommend' | 'caution' | 'reject';
  competition_analysis?: BackendCompetitionAnalysis | null;
};

export type BackendCompetitionAnalysis = {
  source_product_id?: string;
  reviewed_at?: string;
  search_terms?: string;
  terms_searched?: number;
  temu_cards_captured?: number;
  assistant_panels_captured?: number;
  avg_assistant_data_completeness_score?: number;
  low_completeness_panel_count?: number;
  unbound_or_low_binding_panel_count?: number;
  avg_panel_binding_score?: number;
  avg_analysis_confidence?: number;
  assistant_missing_field_summary?: string;
  relevant_competitor_count?: number;
  strong_competitor_count?: number;
  full_managed_relevant_competitor_count?: number;
  full_managed_strong_competitor_count?: number;
  full_managed_relevant_ratio?: number;
  full_managed_total_sold_estimate?: number;
  full_managed_total_gmv_usd_estimate?: number;
  relevant_total_sold_estimate?: number;
  relevant_weekly_sales_estimate?: number;
  relevant_total_gmv_usd_estimate?: number;
  max_sold_estimate?: number;
  median_price_usd?: number | null;
  top_competitor_examples?: string;
  full_managed_competitor_examples?: string;
  blocked_by_security?: boolean;
  analysis_method?: string;
  recommendation?: string;
  potential_score?: number;
  competition_level?: string;
  reason?: string;
  risk_notes?: string;
};

export type ProductListResponse = {
  items: BackendProduct[];
  total: number;
  page: number;
  page_size: number;
};

export type ProductListParams = {
  page: number;
  pageSize: number;
  keyword?: string;
  period?: Product['period'] | string;
  category?: string;
  potential?: 'all' | '80+' | '60-79' | '<60';
  priceRange?: string;
  salesRange?: string;
  gmvRange?: string;
};

export type ProductStats = {
  active_count: number;
  recent_7_count: number;
  recent_30_count: number;
  deleted_count: number;
  verified_count?: number;
  pending_count?: number;
  recommended_count?: number;
  cautious_count?: number;
  validation_queue_count?: number;
};

export type ProductCategoryOption = {
  value: string;
  label: string;
  count: number;
  level: 1 | 2;
  children?: ProductCategoryOption[];
};

export type Captured1688Sku = {
  sku_id?: string;
  specs: Record<string, string>;
  price?: number;
  stock?: number;
  image_url?: string;
  weight_kg?: number;
};

export type Captured1688Candidate = {
  id: string;
  temu_product_id: string;
  offer_id?: string | null;
  product_url: string;
  title: string;
  main_image_url?: string | null;
  gallery_image_urls?: string[];
  price?: number | null;
  price_range?: string | null;
  moq?: number | null;
  shop_name?: string | null;
  shop_url?: string | null;
  sku_list: Captured1688Sku[];
  raw_data: Record<string, unknown>;
  captured_at: string;
  created_at: string;
  updated_at: string;
};

export type YunqiImportResponse = {
  batch_id: string;
  source_filename: string;
  file_type: string;
  total_rows: number;
  imported_count: number;
  failed_count: number;
  errors: string[];
};

export type ValidationQueueResponse = {
  queued_count: number;
  missing_ids: string[];
  items: Array<{
    product_id: string;
    title: string;
    main_image_url?: string | null;
    queued_at: string;
  }>;
};

export type RpaControlStatus = 'running' | 'paused';

export type RpaControlState = {
  status: RpaControlStatus;
  source: string;
  updated_at: string;
  note?: string;
  pause_prompt?: string;
  pause_prompt_at?: string;
  pause_prompt_checkpoint?: string;
  human_mouse_move_count?: string | number;
};

export type TemuAnalysisState = {
  status: 'idle' | 'running' | 'finished' | 'failed';
  pid?: number | null;
  started_at?: string;
  finished_at?: string;
  output_prefix?: string;
  candidates_path?: string;
  latest_output?: string;
  message?: string;
};

export async function uploadYunqiFile(file: File): Promise<YunqiImportResponse> {
  return uploadImportFile(file, 'yunqi');
}

export async function uploadImportFile(file: File, source: 'yunqi' | '1688' = 'yunqi'): Promise<YunqiImportResponse> {
  const formData = new FormData();
  formData.append('file', file);

  const response = await fetch(`${API_BASE_URL}/api/uploads/${source}`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function fetchProducts(params: ProductListParams): Promise<ProductListResponse> {
  const search = new URLSearchParams();
  search.set('page', String(params.page));
  search.set('page_size', String(params.pageSize));
  if (params.keyword) search.set('keyword', params.keyword);
  if (params.period) search.set('period', params.period);
  if (params.category) search.set('category', params.category);
  if (params.potential && params.potential !== 'all') search.set('potential', params.potential);
  appendRangeParams(search, 'price', params.priceRange);
  appendRangeParams(search, 'sales', params.salesRange);
  appendRangeParams(search, 'gmv', params.gmvRange);

  const response = await fetch(`${API_BASE_URL}/api/products?${search.toString()}`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function fetchProductStats(): Promise<ProductStats> {
  const response = await fetch(`${API_BASE_URL}/api/products/stats`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function fetchProductCategories(): Promise<ProductCategoryOption[]> {
  const response = await fetch(`${API_BASE_URL}/api/products/categories`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function addProductsToValidationQueue(productIds: string[]): Promise<ValidationQueueResponse> {
  const response = await fetch(`${API_BASE_URL}/api/products/validation-queue`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ product_ids: productIds }),
  });

  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function setActive1688CaptureSession(temuProductId: string) {
  const response = await fetch(`${API_BASE_URL}/api/sourcing/1688/active-session`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ temu_product_id: temuProductId }),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function fetchCaptured1688Candidates(temuProductId: string): Promise<Captured1688Candidate[]> {
  const search = new URLSearchParams({ temu_product_id: temuProductId });
  const response = await fetch(`${API_BASE_URL}/api/sourcing/1688/candidates?${search.toString()}`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  const body = await response.json();
  return body.items;
}

export async function deleteProduct(productId: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/api/products/${productId}`, {
    method: 'DELETE',
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }
}

export async function fetchRpaControlState(): Promise<RpaControlState> {
  const response = await fetch(`${API_BASE_URL}/api/rpa/control`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function updateRpaControlState(status: RpaControlStatus, source = 'frontend'): Promise<RpaControlState> {
  const response = await fetch(`${API_BASE_URL}/api/rpa/control`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ status, source }),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function fetchTemuAnalysisState(): Promise<TemuAnalysisState> {
  const response = await fetch(`${API_BASE_URL}/api/rpa/temu-analysis`);
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export async function startTemuAnalysis(): Promise<TemuAnalysisState> {
  const response = await fetch(`${API_BASE_URL}/api/rpa/temu-analysis/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      limit: 7,
      terms_per_product: 1,
      clicks: 1,
      html_scrolls: 5,
      visual_human: true,
    }),
  });
  if (!response.ok) {
    throw new Error(await readErrorMessage(response));
  }

  return response.json();
}

export function mapBackendProduct(product: BackendProduct): Product {
  const competitionAnalysis = mapCompetitionAnalysis(product.competition_analysis);
  return {
    id: product.id,
    title: product.title,
    titleEn: product.title_en || undefined,
    category: product.category_path || product.category_level1 || product.category_level2 || '未分类',
    categoryLevel1: product.category_level1 || undefined,
    categoryLevel2: product.category_level2 || undefined,
    categoryPath: product.category_path || undefined,
    price: product.price_usd,
    sales: product.weekly_sales || product.monthly_sales,
    gmv: product.gmv_usd,
    reviewCount: product.review_count,
    listedAt: product.listing_time ? product.listing_time.slice(0, 10) : '',
    growthRate: 0,
    sourceRow: product.source_row_index,
    period: product.weekly_sales > 0 ? ('近7天' as Product['period']) : ('近30天' as Product['period']),
    status: product.status,
    imageTone: pickImageTone(product.category_level1 || product.category_path || ''),
    mainImageUrl: product.main_image_url || undefined,
    sourceUrl: product.source_url || undefined,
    potentialScore: competitionAnalysis?.potentialScore ?? product.potential_score,
    searchKeyword: competitionAnalysis?.searchTerms?.split('|')[0]?.trim() || product.search_keyword,
    recommendation: product.recommendation,
    competitionAnalysis,
  };
}

function mapCompetitionAnalysis(analysis?: BackendCompetitionAnalysis | null): CompetitionAnalysis | undefined {
  if (!analysis) return undefined;
  return {
    sourceProductId: analysis.source_product_id,
    reviewedAt: analysis.reviewed_at,
    searchTerms: analysis.search_terms,
    termsSearched: analysis.terms_searched,
    temuCardsCaptured: analysis.temu_cards_captured,
    assistantPanelsCaptured: analysis.assistant_panels_captured,
    avgAssistantDataCompletenessScore: analysis.avg_assistant_data_completeness_score,
    lowCompletenessPanelCount: analysis.low_completeness_panel_count,
    unboundOrLowBindingPanelCount: analysis.unbound_or_low_binding_panel_count,
    avgPanelBindingScore: analysis.avg_panel_binding_score,
    avgAnalysisConfidence: analysis.avg_analysis_confidence,
    assistantMissingFieldSummary: analysis.assistant_missing_field_summary,
    relevantCompetitorCount: analysis.relevant_competitor_count,
    strongCompetitorCount: analysis.strong_competitor_count,
    fullManagedRelevantCompetitorCount: analysis.full_managed_relevant_competitor_count,
    fullManagedStrongCompetitorCount: analysis.full_managed_strong_competitor_count,
    fullManagedRelevantRatio: analysis.full_managed_relevant_ratio,
    fullManagedTotalSoldEstimate: analysis.full_managed_total_sold_estimate,
    fullManagedTotalGmvUsdEstimate: analysis.full_managed_total_gmv_usd_estimate,
    relevantTotalSoldEstimate: analysis.relevant_total_sold_estimate,
    relevantWeeklySalesEstimate: analysis.relevant_weekly_sales_estimate,
    relevantTotalGmvUsdEstimate: analysis.relevant_total_gmv_usd_estimate,
    maxSoldEstimate: analysis.max_sold_estimate,
    medianPriceUsd: analysis.median_price_usd,
    topCompetitorExamples: analysis.top_competitor_examples,
    fullManagedCompetitorExamples: analysis.full_managed_competitor_examples,
    blockedBySecurity: analysis.blocked_by_security,
    analysisMethod: analysis.analysis_method,
    recommendation: analysis.recommendation,
    potentialScore: analysis.potential_score,
    competitionLevel: analysis.competition_level,
    reason: analysis.reason,
    riskNotes: analysis.risk_notes,
  };
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    return body.detail || response.statusText;
  } catch {
    return response.statusText;
  }
}

function pickImageTone(category: string): Product['imageTone'] {
  if (category.includes('厨房') || category.includes('家居')) return 'red';
  if (category.includes('宠物') || category.toLowerCase().includes('pet')) return 'green';
  return 'blue';
}

function appendRangeParams(search: URLSearchParams, key: string, value?: string) {
  const range = parseRangeText(value);
  if (range.min !== undefined) search.set(`${key}_min`, String(range.min));
  if (range.max !== undefined) search.set(`${key}_max`, String(range.max));
}

function parseRangeText(value?: string): { min?: number; max?: number } {
  if (!value) return {};

  const normalized = value
    .replace(/[,$，¥]/g, '')
    .replace(/\s+/g, '')
    .replace(/[~～—至到]/g, '-');

  if (!normalized || normalized === '不限') return {};

  if (normalized.startsWith('>=')) return numberRange(normalized.slice(2), undefined);
  if (normalized.startsWith('>')) return numberRange(normalized.slice(1), undefined);
  if (normalized.startsWith('<=')) return numberRange(undefined, normalized.slice(2));
  if (normalized.startsWith('<')) return numberRange(undefined, normalized.slice(1));

  const [rawMin, rawMax] = normalized.split('-', 2);
  if (rawMax !== undefined) return numberRange(rawMin, rawMax);
  return numberRange(rawMin, undefined);
}

function numberRange(rawMin?: string, rawMax?: string): { min?: number; max?: number } {
  const min = toOptionalNumber(rawMin);
  const max = toOptionalNumber(rawMax);
  if (min !== undefined && max !== undefined && min > max) {
    return { min: max, max: min };
  }
  return { min, max };
}

function toOptionalNumber(value?: string): number | undefined {
  if (!value) return undefined;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : undefined;
}

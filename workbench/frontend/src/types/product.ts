export type ProductStatus = 'active' | 'deleted' | 'sourced';

export type CompetitionAnalysis = {
  sourceProductId?: string;
  reviewedAt?: string;
  searchTerms?: string;
  termsSearched?: number;
  temuCardsCaptured?: number;
  assistantPanelsCaptured?: number;
  avgAssistantDataCompletenessScore?: number;
  lowCompletenessPanelCount?: number;
  unboundOrLowBindingPanelCount?: number;
  avgPanelBindingScore?: number;
  avgAnalysisConfidence?: number;
  assistantMissingFieldSummary?: string;
  relevantCompetitorCount?: number;
  strongCompetitorCount?: number;
  fullManagedRelevantCompetitorCount?: number;
  fullManagedStrongCompetitorCount?: number;
  fullManagedRelevantRatio?: number;
  fullManagedTotalSoldEstimate?: number;
  fullManagedTotalGmvUsdEstimate?: number;
  relevantTotalSoldEstimate?: number;
  relevantWeeklySalesEstimate?: number;
  relevantTotalGmvUsdEstimate?: number;
  maxSoldEstimate?: number;
  medianPriceUsd?: number | null;
  topCompetitorExamples?: string;
  fullManagedCompetitorExamples?: string;
  blockedBySecurity?: boolean;
  analysisMethod?: string;
  recommendation?: string;
  potentialScore?: number;
  competitionLevel?: string;
  reason?: string;
  riskNotes?: string;
};

export type Product = {
  id: string;
  title: string;
  titleEn?: string;
  category: string;
  categoryLevel1?: string;
  categoryLevel2?: string;
  categoryPath?: string;
  price: number;
  sales: number;
  gmv: number;
  reviewCount: number;
  listedAt: string;
  growthRate: number;
  sourceRow: number;
  period: '近7天' | '近30天';
  status: ProductStatus;
  imageTone: 'blue' | 'red' | 'green';
  mainImageUrl?: string;
  sourceUrl?: string;
  potentialScore?: number;
  searchKeyword?: string;
  recommendation?: 'recommend' | 'caution' | 'reject';
  competitionAnalysis?: CompetitionAnalysis;
};

export type SourcingCandidate = {
  id: string;
  title: string;
  price: number;
  matchRate: number;
  tag: '同款' | '相似款';
  moq: number;
  shippingFee: number;
  weightKg: number;
  shopName: string;
  selected?: boolean;
};

export type ImportSource = 'yunqi' | 'temu' | '1688' | 'custom';

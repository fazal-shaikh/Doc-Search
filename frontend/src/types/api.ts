export interface ApiErrorDetail {
  field?: string;
  message?: string;
  type?: string;
}

export interface ApiErrorPayload {
  error: {
    code: string;
    message: string;
    details?: {
      hint?: string;
      fields?: ApiErrorDetail[];
      [key: string]: unknown;
    };
  };
}

export interface DocumentItem {
  id: number;
  name: string;
  category: string;
  description: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentPayload {
  name: string;
  category: string;
  description: string;
  content: string;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CategoryCount {
  category: string;
  count: number;
}

export interface CategoriesResponse {
  categories: CategoryCount[];
  total_documents: number;
}

export interface HealthResponse {
  status: string;
  database: string;
  semantic_model_loaded: boolean;
  semantic_model_name: string;
  document_count: number;
}

export interface KeywordSearchResult {
  id: number;
  name: string;
  category: string;
  short_description: string;
  relevance_score: number;
  matched_terms: string[];
  matched_fields: string[];
  snippet: string;
}

export interface KeywordSearchResponse {
  query: string;
  normalized_query_terms: string[];
  total_results: number;
  took_ms: number;
  search_mode: string;
  results: KeywordSearchResult[];
  message: string | null;
  suggestion: string | null;
}

export interface ScoreBreakdown {
  keyword_score: number;
  semantic_score: number;
  category_boost: number;
  final_score: number;
}

export interface NaturalLanguageResult {
  id: number;
  name: string;
  category: string;
  short_description: string;
  relevance_score: number;
  confidence: "High" | "Medium" | "Low";
  why_relevant: string;
  score_breakdown: ScoreBreakdown;
  matched_terms: string[];
  matched_fields: string[];
  snippet: string;
}

export interface NaturalLanguageQueryResponse {
  original_query: string;
  interpreted_terms: string[];
  detected_category: string | null;
  detected_intent: string;
  search_mode: string;
  total_results: number;
  took_ms: number;
  results: NaturalLanguageResult[];
  message: string | null;
  suggestion: string | null;
}

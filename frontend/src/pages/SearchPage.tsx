import { useState } from "react";
import { AlertCircle, Loader2, Search, SearchX, Sparkles } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import { ResultCard } from "../components/ResultCard";
import type {
  CategoryCount,
  KeywordSearchResponse,
  NaturalLanguageQueryResponse,
} from "../types/api";

type SearchMode = "keyword" | "nl";

interface ExampleChip {
  label: string;
  query: string;
  mode: SearchMode;
}

const EXAMPLE_CHIPS: ExampleChip[] = [
  { label: "password reset procedure", query: "password reset procedure", mode: "keyword" },
  { label: "database design", query: "database design", mode: "keyword" },
  { label: "db indexing (synonym)", query: "db indexing", mode: "keyword" },
  {
    label: "Where can I find information about database design?",
    query: "Where can I find information about database design?",
    mode: "nl",
  },
  {
    label: "how do we keep customer data safe (semantic)",
    query: "how do we keep customer data safe",
    mode: "nl",
  },
  { label: "chocolate cake recipe (no match)", query: "chocolate cake recipe", mode: "keyword" },
];

interface SearchPageProps {
  categories: CategoryCount[];
  onOpenDocument: (docId: number, highlightTerms: string[]) => void;
}

export function SearchPage({ categories, onOpenDocument }: SearchPageProps) {
  const [mode, setMode] = useState<SearchMode>("keyword");
  const [query, setQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ message: string; hint?: string } | null>(null);
  const [kwResponse, setKwResponse] = useState<KeywordSearchResponse | null>(null);
  const [nlResponse, setNlResponse] = useState<NaturalLanguageQueryResponse | null>(null);

  async function runSearch(targetQuery: string, targetMode: SearchMode, targetCategory: string) {
    setLoading(true);
    setError(null);
    try {
      if (targetMode === "keyword") {
        const res = await api.keywordSearch({
          query: targetQuery,
          limit: 10,
          category: targetCategory || undefined,
        });
        setKwResponse(res);
        setNlResponse(null);
      } else {
        const res = await api.naturalLanguageQuery({
          query: targetQuery,
          limit: 5,
          category: targetCategory || undefined,
        });
        setNlResponse(res);
        setKwResponse(null);
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, hint: err.hint });
      } else {
        setError({ message: "Unable to reach the search API. Make sure the backend is running." });
      }
      setKwResponse(null);
      setNlResponse(null);
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    void runSearch(query, mode, categoryFilter);
  }

  function handleChipClick(chip: ExampleChip) {
    setQuery(chip.query);
    setMode(chip.mode);
    void runSearch(chip.query, chip.mode, categoryFilter);
  }

  const activeResponse = mode === "nl" ? nlResponse : kwResponse;
  const results = activeResponse?.results ?? [];
  const highlightTerms =
    nlResponse?.interpreted_terms ?? kwResponse?.normalized_query_terms ?? [];

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-slate-900 sm:text-2xl">
              Search Knowledge Base
            </h1>
            <p className="mt-0.5 text-sm text-slate-500">
              Switch between exact BM25F keyword ranking and hybrid AI question answering.
            </p>
          </div>

          <div
            className="inline-flex rounded-xl border border-slate-200 bg-slate-100 p-1"
            role="group"
            aria-label="Search mode"
          >
            <button
              type="button"
              onClick={() => setMode("keyword")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
                mode === "keyword"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Search className="h-4 w-4" />
              Keyword
            </button>
            <button
              type="button"
              onClick={() => setMode("nl")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
                mode === "nl"
                  ? "bg-indigo-600 text-white shadow-xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Sparkles className="h-4 w-4" />
              Ask a question (AI)
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3.5 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              aria-label="Search query"
              placeholder={
                mode === "keyword"
                  ? "Search keywords (e.g., database design, db indexing, password reset)..."
                  : "Ask a natural-language question (e.g., How do we keep customer data safe?)..."
              }
              className="w-full rounded-xl border border-slate-300 bg-white py-3 pl-11 pr-4 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 sm:text-base"
            />
          </div>

          <select
            aria-label="Filter by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-3 text-sm text-slate-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.category} value={cat.category}>
                {cat.category} ({cat.count})
              </option>
            ))}
          </select>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Searching...
              </>
            ) : (
              "Search"
            )}
          </button>
        </form>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-slate-500">Try scenarios:</span>
          {EXAMPLE_CHIPS.map((chip) => (
            <button
              key={chip.label}
              type="button"
              onClick={() => handleChipClick(chip)}
              className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700"
            >
              {chip.label}
            </button>
          ))}
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-900"
        >
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
          <div>
            <p className="font-semibold">{error.message}</p>
            {error.hint && <p className="mt-1 text-rose-700">{error.hint}</p>}
          </div>
        </div>
      )}

      {activeResponse && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-sm text-slate-600">
            <p>
              <span className="font-semibold text-slate-900">
                {activeResponse.total_results}{" "}
                {activeResponse.total_results === 1 ? "result" : "results"}
              </span>{" "}
              in {activeResponse.took_ms.toFixed(1)} ms · mode:{" "}
              <span className="rounded bg-slate-200/70 px-2 py-0.5 font-mono text-xs text-slate-800">
                {activeResponse.search_mode}
              </span>
            </p>

            {nlResponse && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                {nlResponse.detected_category && (
                  <span className="rounded-full bg-indigo-50 px-2.5 py-1 font-medium text-indigo-700">
                    Topic hint: {nlResponse.detected_category}
                  </span>
                )}
                {nlResponse.interpreted_terms.length > 0 && (
                  <span className="text-slate-500">
                    Terms: {nlResponse.interpreted_terms.join(", ")}
                  </span>
                )}
              </div>
            )}

            {kwResponse && kwResponse.normalized_query_terms.length > 0 && (
              <span className="text-xs text-slate-500">
                Normalized terms: {kwResponse.normalized_query_terms.join(", ")}
              </span>
            )}
          </div>

          {results.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
              <SearchX className="mx-auto h-10 w-10 text-slate-400" />
              <h2 className="mt-3 text-base font-semibold text-slate-900">
                {activeResponse.message || "No relevant documents found"}
              </h2>
              {activeResponse.suggestion && (
                <p className="mx-auto mt-1.5 max-w-lg text-sm text-slate-500">
                  {activeResponse.suggestion}
                </p>
              )}
            </div>
          ) : (
            <div className="space-y-3.5">
              {results.map((res, idx) => (
                <ResultCard
                  key={res.id}
                  rank={idx + 1}
                  result={res}
                  isNlMode={Boolean(nlResponse)}
                  onSelect={(id) => onOpenDocument(id, highlightTerms)}
                />
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}

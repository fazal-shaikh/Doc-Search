import { useState } from "react";
import { ChevronDown, ChevronUp, Sparkles } from "lucide-react";
import type { KeywordSearchResult, NaturalLanguageResult } from "../types/api";
import { renderMarkedSnippet } from "../utils/highlight";

type AnyResult = KeywordSearchResult | NaturalLanguageResult;

interface ResultCardProps {
  rank: number;
  result: AnyResult;
  isNlMode: boolean;
  onSelect: (id: number) => void;
}

function isNlResult(res: AnyResult): res is NaturalLanguageResult {
  return "why_relevant" in res;
}

function scoreBarColor(score: number): string {
  if (score >= 68) return "bg-emerald-500";
  if (score >= 42) return "bg-amber-500";
  return "bg-slate-400";
}

function confidenceBadgeStyle(confidence: "High" | "Medium" | "Low"): string {
  if (confidence === "High") return "bg-emerald-50 text-emerald-700 border-emerald-200";
  if (confidence === "Medium") return "bg-amber-50 text-amber-700 border-amber-200";
  return "bg-slate-100 text-slate-700 border-slate-200";
}

export function ResultCard({ rank, result, isNlMode, onSelect }: ResultCardProps) {
  const [whyOpen, setWhyOpen] = useState(false);
  const nl = isNlMode && isNlResult(result) ? result : null;

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-300 hover:shadow-md">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 flex-1">
          <div className="mb-1.5 flex flex-wrap items-center gap-2">
            <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-md bg-slate-900 px-1.5 text-xs font-bold text-white">
              #{rank}
            </span>
            <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
              {result.category}
            </span>
            {nl && (
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${confidenceBadgeStyle(
                  nl.confidence
                )}`}
              >
                {nl.confidence} confidence
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => onSelect(result.id)}
            className="text-left text-lg font-semibold text-slate-900 hover:text-indigo-600 focus:outline-none focus:underline"
          >
            {result.name}
          </button>

          <p className="mt-1 text-sm text-slate-600">{result.short_description}</p>
        </div>

        <div className="w-full shrink-0 sm:w-36">
          <div className="flex items-baseline justify-between text-xs font-medium text-slate-600">
            <span>Relevance</span>
            <span className="text-sm font-bold text-slate-900">
              {result.relevance_score.toFixed(1)}
            </span>
          </div>
          <div
            className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-100"
            aria-label={`Relevance score ${result.relevance_score} out of 100`}
          >
            <div
              className={`h-full rounded-full transition-all ${scoreBarColor(result.relevance_score)}`}
              style={{ width: `${Math.min(100, Math.max(4, result.relevance_score))}%` }}
            />
          </div>
        </div>
      </div>

      <div className="mt-3 rounded-xl bg-slate-50 px-3.5 py-2.5 text-sm leading-relaxed text-slate-700">
        {renderMarkedSnippet(result.snippet)}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
        <div className="flex flex-wrap items-center gap-1.5">
          {result.matched_terms.length > 0 && (
            <>
              <span className="font-medium text-slate-600">Matched:</span>
              {result.matched_terms.map((term) => (
                <span
                  key={term}
                  className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700"
                >
                  {term}
                </span>
              ))}
            </>
          )}
          {result.matched_fields.length > 0 && (
            <span className="ml-1 text-slate-400">
              in {result.matched_fields.join(", ")}
            </span>
          )}
        </div>

        <div className="flex items-center gap-3">
          {nl && (
            <button
              type="button"
              onClick={() => setWhyOpen((prev) => !prev)}
              aria-expanded={whyOpen}
              className="inline-flex items-center gap-1 font-semibold text-indigo-600 hover:text-indigo-800"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Why this result?
              {whyOpen ? (
                <ChevronUp className="h-3.5 w-3.5" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" />
              )}
            </button>
          )}
          <button
            type="button"
            onClick={() => onSelect(result.id)}
            className="font-medium text-slate-600 hover:text-indigo-600"
          >
            Read full doc →
          </button>
        </div>
      </div>

      {nl && whyOpen && (
        <div className="mt-3 rounded-xl border border-indigo-100 bg-indigo-50/60 p-3.5 text-xs text-slate-700">
          <p className="font-medium text-slate-800">{nl.why_relevant}</p>
          <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <div className="rounded-lg bg-white px-2.5 py-2 shadow-xs">
              <div className="text-[11px] text-slate-500">Keyword (BM25F)</div>
              <div className="mt-0.5 font-semibold text-slate-900">
                {nl.score_breakdown.keyword_score.toFixed(1)}
              </div>
            </div>
            <div className="rounded-lg bg-white px-2.5 py-2 shadow-xs">
              <div className="text-[11px] text-slate-500">Semantic</div>
              <div className="mt-0.5 font-semibold text-slate-900">
                {nl.score_breakdown.semantic_score.toFixed(1)}
              </div>
            </div>
            <div className="rounded-lg bg-white px-2.5 py-2 shadow-xs">
              <div className="text-[11px] text-slate-500">Category Boost</div>
              <div className="mt-0.5 font-semibold text-slate-900">
                +{nl.score_breakdown.category_boost.toFixed(1)}
              </div>
            </div>
            <div className="rounded-lg bg-white px-2.5 py-2 shadow-xs">
              <div className="text-[11px] text-slate-500">Final Score</div>
              <div className="mt-0.5 font-bold text-indigo-700">
                {nl.score_breakdown.final_score.toFixed(1)}
              </div>
            </div>
          </div>
        </div>
      )}
    </article>
  );
}

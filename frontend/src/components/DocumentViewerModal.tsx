import { useEffect } from "react";
import { Calendar, Tag, X } from "lucide-react";
import type { DocumentItem } from "../types/api";
import { highlightTextWithTerms } from "../utils/highlight";

interface DocumentViewerModalProps {
  document: DocumentItem | null;
  isLoading: boolean;
  highlightTerms: string[];
  onClose: () => void;
}

function formatDate(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function DocumentViewerModal({
  document,
  isLoading,
  highlightTerms,
  onClose,
}: DocumentViewerModalProps) {
  useEffect(() => {
    if (!document && !isLoading) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [document, isLoading, onClose]);

  if (!document && !isLoading) return null;

  return (
    <div
      className="fixed inset-0 z-40 flex justify-end bg-slate-900/40 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={document ? document.name : "Document viewer"}
    >
      <div
        className="relative flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between border-b border-slate-200 px-6 py-5">
          {isLoading || !document ? (
            <div className="space-y-2">
              <div className="h-5 w-48 animate-pulse rounded bg-slate-200" />
              <div className="h-4 w-32 animate-pulse rounded bg-slate-100" />
            </div>
          ) : (
            <div className="pr-4">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                  <Tag className="h-3 w-3" />
                  {document.category}
                </span>
                <span className="text-xs text-slate-400">ID #{document.id}</span>
              </div>
              <h2 className="text-xl font-bold text-slate-900">{document.name}</h2>
            </div>
          )}

          <button
            type="button"
            onClick={onClose}
            aria-label="Close document viewer"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5">
          {isLoading || !document ? (
            <div className="space-y-3">
              <div className="h-4 w-full animate-pulse rounded bg-slate-100" />
              <div className="h-4 w-5/6 animate-pulse rounded bg-slate-100" />
              <div className="h-4 w-4/6 animate-pulse rounded bg-slate-100" />
            </div>
          ) : (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Summary
                </p>
                <p className="mt-1 text-sm leading-relaxed text-slate-700">
                  {highlightTextWithTerms(document.description, highlightTerms)}
                </p>
              </div>

              <div className="flex flex-wrap gap-4 text-xs text-slate-500">
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-3.5 w-3.5" />
                  Created: {formatDate(document.created_at)}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-3.5 w-3.5" />
                  Updated: {formatDate(document.updated_at)}
                </span>
              </div>

              <div className="space-y-4 border-t border-slate-200 pt-5">
                {document.content.split(/\n\s*\n/).map((paragraph, idx) => (
                  <p key={idx} className="whitespace-pre-line text-sm leading-7 text-slate-800">
                    {highlightTextWithTerms(paragraph, highlightTerms)}
                  </p>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

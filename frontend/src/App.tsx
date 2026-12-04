import { useCallback, useEffect, useState } from "react";
import { BookOpen, FileText, Search } from "lucide-react";
import { api, ApiClientError } from "./api/client";
import { DocumentViewerModal } from "./components/DocumentViewerModal";
import { Toast, type ToastState } from "./components/Toast";
import { DocumentsPage } from "./pages/DocumentsPage";
import { SearchPage } from "./pages/SearchPage";
import type { CategoryCount, DocumentItem, HealthResponse } from "./types/api";

type ActiveTab = "search" | "documents";

export function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("search");
  const [categories, setCategories] = useState<CategoryCount[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [toast, setToast] = useState<ToastState | null>(null);

  const [viewerDoc, setViewerDoc] = useState<DocumentItem | null>(null);
  const [viewerLoading, setViewerLoading] = useState(false);
  const [viewerHighlightTerms, setViewerHighlightTerms] = useState<string[]>([]);

  const notify = useCallback((type: "success" | "error", message: string) => {
    const id = Date.now();
    setToast({ id, type, message });
    setTimeout(() => {
      setToast((curr) => (curr?.id === id ? null : curr));
    }, 4500);
  }, []);

  const refreshMetadata = useCallback(async () => {
    try {
      const [catData, healthData] = await Promise.all([
        api.getCategories(),
        api.getHealth(),
      ]);
      setCategories(catData.categories);
      setHealth(healthData);
    } catch {
      // Handled silently; search/documents views display connection errors explicitly
    }
  }, []);

  useEffect(() => {
    void refreshMetadata();
  }, [refreshMetadata]);

  async function openDocumentViewer(docId: number, highlightTerms: string[]) {
    setViewerLoading(true);
    setViewerHighlightTerms(highlightTerms);
    try {
      const fullDoc = await api.getDocument(docId);
      setViewerDoc(fullDoc);
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Could not load document.";
      notify("error", msg);
    } finally {
      setViewerLoading(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-xs">
                <BookOpen className="h-5 w-5" />
              </div>
              <span className="text-lg font-bold tracking-tight text-slate-900">
                DocSearch
              </span>
            </div>

            <nav aria-label="Primary navigation" className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setActiveTab("search")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  activeTab === "search"
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Search className="h-4 w-4" />
                Search
              </button>
              <button
                type="button"
                onClick={() => setActiveTab("documents")}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  activeTab === "documents"
                    ? "bg-indigo-50 text-indigo-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <FileText className="h-4 w-4" />
                Documents
              </button>
            </nav>
          </div>

          {health && (
            <div className="hidden items-center gap-2 text-xs text-slate-500 sm:flex">
              <span
                className={`h-2 w-2 rounded-full ${
                  health.semantic_model_loaded ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              <span>
                {health.semantic_model_loaded ? "Hybrid AI Ready" : "Keyword Fallback"} ·{" "}
                {health.document_count} docs
              </span>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
        {activeTab === "search" ? (
          <SearchPage categories={categories} onOpenDocument={openDocumentViewer} />
        ) : (
          <DocumentsPage
            categories={categories}
            onRefreshGlobal={refreshMetadata}
            onNotify={notify}
            onOpenDocument={openDocumentViewer}
          />
        )}
      </main>

      <DocumentViewerModal
        document={viewerDoc}
        isLoading={viewerLoading}
        highlightTerms={viewerHighlightTerms}
        onClose={() => {
          setViewerDoc(null);
          setViewerLoading(false);
        }}
      />

      <Toast toast={toast} onDismiss={() => setToast(null)} />
    </div>
  );
}

export default App;

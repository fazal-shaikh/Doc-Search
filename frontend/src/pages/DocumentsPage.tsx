import { useCallback, useEffect, useState } from "react";
import { Edit2, Eye, Plus, Trash2 } from "lucide-react";
import { api, ApiClientError } from "../api/client";
import { DeleteConfirmModal } from "../components/DeleteConfirmModal";
import { DocumentFormModal } from "../components/DocumentFormModal";
import type { CategoryCount, DocumentItem, DocumentPayload } from "../types/api";

interface DocumentsPageProps {
  categories: CategoryCount[];
  onRefreshGlobal: () => void;
  onNotify: (type: "success" | "error", message: string) => void;
  onOpenDocument: (docId: number, highlightTerms: string[]) => void;
}

export function DocumentsPage({
  categories,
  onRefreshGlobal,
  onNotify,
  onOpenDocument,
}: DocumentsPageProps) {
  const [items, setItems] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const [formOpen, setFormOpen] = useState(false);
  const [editingDoc, setEditingDoc] = useState<DocumentItem | null>(null);
  const [deletingDoc, setDeletingDoc] = useState<DocumentItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchDocuments = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.listDocuments({
        category: categoryFilter || undefined,
        page,
        pageSize: 20,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Failed to load documents.";
      onNotify("error", msg);
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, page, onNotify]);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  async function handleSave(payload: DocumentPayload, editingId?: number) {
    if (editingId !== undefined) {
      await api.updateDocument(editingId, payload);
      onNotify("success", `Updated "${payload.name}".`);
    } else {
      await api.createDocument(payload);
      onNotify("success", `Created "${payload.name}".`);
    }
    await fetchDocuments();
    onRefreshGlobal();
  }

  async function handleDeleteConfirm() {
    if (!deletingDoc) return;
    setDeleting(true);
    try {
      await api.deleteDocument(deletingDoc.id);
      onNotify("success", `Deleted "${deletingDoc.name}".`);
      setDeletingDoc(null);
      await fetchDocuments();
      onRefreshGlobal();
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Failed to delete document.";
      onNotify("error", msg);
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Document Repository</h1>
          <p className="mt-0.5 text-sm text-slate-500">
            {total} {total === 1 ? "document" : "documents"} stored in SQLite and indexed in BM25F.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Filter documents by category"
            value={categoryFilter}
            onChange={(e) => {
              setCategoryFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-sm text-slate-700 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
          >
            <option value="">All Categories</option>
            {categories.map((cat) => (
              <option key={cat.category} value={cat.category}>
                {cat.category} ({cat.count})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => {
              setEditingDoc(null);
              setFormOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
          >
            <Plus className="h-4 w-4" />
            Add Document
          </button>
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                <th className="px-5 py-3.5">Document</th>
                <th className="px-4 py-3.5">Category</th>
                <th className="px-4 py-3.5">Updated</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={4} className="px-5 py-10 text-center text-slate-500">
                    Loading documents...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-10 text-center text-slate-500">
                    No documents found for the selected filter.
                  </td>
                </tr>
              ) : (
                items.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70">
                    <td className="max-w-md px-5 py-4">
                      <button
                        type="button"
                        onClick={() => onOpenDocument(doc.id, [])}
                        className="text-left font-semibold text-slate-900 hover:text-indigo-600"
                      >
                        {doc.name}
                      </button>
                      <p className="mt-0.5 line-clamp-2 text-xs text-slate-500">
                        {doc.description}
                      </p>
                    </td>
                    <td className="px-4 py-4 align-top">
                      <span className="inline-flex rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-700">
                        {doc.category}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-4 align-top text-xs text-slate-500">
                      {new Date(doc.updated_at).toLocaleDateString()}
                    </td>
                    <td className="whitespace-nowrap px-5 py-4 text-right align-top">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => onOpenDocument(doc.id, [])}
                          aria-label={`View ${doc.name}`}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                        >
                          <Eye className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setEditingDoc(doc);
                            setFormOpen(true);
                          }}
                          aria-label={`Edit ${doc.name}`}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-indigo-50 hover:text-indigo-700"
                        >
                          <Edit2 className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeletingDoc(doc)}
                          aria-label={`Delete ${doc.name}`}
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-700"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 text-xs text-slate-600">
            <span>
              Page {page} of {totalPages}
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium hover:bg-slate-50 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium hover:bg-slate-50 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      <DocumentFormModal
        isOpen={formOpen}
        editingDoc={editingDoc}
        existingCategories={categories.map((c) => c.category)}
        onClose={() => setFormOpen(false)}
        onSubmit={handleSave}
      />

      <DeleteConfirmModal
        document={deletingDoc}
        deleting={deleting}
        onCancel={() => setDeletingDoc(null)}
        onConfirm={handleDeleteConfirm}
      />
    </div>
  );
}

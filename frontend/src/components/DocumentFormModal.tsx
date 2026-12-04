import { useEffect, useState } from "react";
import { AlertCircle, X } from "lucide-react";
import { ApiClientError } from "../api/client";
import type { DocumentItem, DocumentPayload } from "../types/api";

interface DocumentFormModalProps {
  isOpen: boolean;
  editingDoc: DocumentItem | null;
  existingCategories: string[];
  onClose: () => void;
  onSubmit: (payload: DocumentPayload, editingId?: number) => Promise<void>;
}

interface FormErrors {
  name?: string;
  category?: string;
  description?: string;
  content?: string;
}

export function DocumentFormModal({
  isOpen,
  editingDoc,
  existingCategories,
  onClose,
  onSubmit,
}: DocumentFormModalProps) {
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [description, setDescription] = useState("");
  const [content, setContent] = useState("");
  const [fieldErrors, setFieldErrors] = useState<FormErrors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isOpen) return;
    setName(editingDoc?.name ?? "");
    setCategory(editingDoc?.category ?? "");
    setDescription(editingDoc?.description ?? "");
    setContent(editingDoc?.content ?? "");
    setFieldErrors({});
    setServerError(null);
    setSubmitting(false);
  }, [isOpen, editingDoc]);

  if (!isOpen) return null;

  function validate(): boolean {
    const errs: FormErrors = {};
    const trimmedName = name.trim();
    const trimmedCat = category.trim();
    const trimmedDesc = description.trim();
    const trimmedContent = content.trim();

    if (trimmedName.length < 3 || trimmedName.length > 200) {
      errs.name = "Name must be between 3 and 200 characters.";
    }
    if (trimmedCat.length < 2 || trimmedCat.length > 50) {
      errs.category = "Category must be between 2 and 50 characters.";
    }
    if (trimmedDesc.length < 10 || trimmedDesc.length > 500) {
      errs.description = "Description must be between 10 and 500 characters.";
    }
    if (trimmedContent.length < 50) {
      errs.content = "Content must be at least 50 characters.";
    }
    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setServerError(null);
    if (!validate()) return;

    setSubmitting(true);
    try {
      await onSubmit(
        {
          name: name.trim(),
          category: category.trim(),
          description: description.trim(),
          content: content.trim(),
        },
        editingDoc?.id
      );
      onClose();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setServerError(err.message);
        if (err.fieldErrors.length > 0) {
          const next: FormErrors = {};
          for (const fe of err.fieldErrors) {
            if (fe.field === "name") next.name = fe.message;
            if (fe.field === "category") next.category = fe.message;
            if (fe.field === "description") next.description = fe.message;
            if (fe.field === "content") next.content = fe.message;
          }
          setFieldErrors(next);
        }
      } else {
        setServerError("Unexpected error saving document.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={editingDoc ? "Edit document" : "Add document"}
    >
      <div
        className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-5 flex items-center justify-between border-b border-slate-200 pb-3">
          <h2 className="text-lg font-bold text-slate-900">
            {editingDoc ? "Edit Document" : "Add New Document"}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {serverError && (
          <div className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-3 text-sm text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
            <span>{serverError}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <div>
            <label htmlFor="doc-name" className="block text-sm font-medium text-slate-700">
              Document Name <span className="text-rose-500">*</span>
            </label>
            <input
              id="doc-name"
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g., Incident Response Playbook"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {fieldErrors.name && (
              <p className="mt-1 text-xs text-rose-600">{fieldErrors.name}</p>
            )}
          </div>

          <div>
            <label htmlFor="doc-category" className="block text-sm font-medium text-slate-700">
              Category <span className="text-rose-500">*</span>
            </label>
            <input
              id="doc-category"
              list="category-suggestions"
              type="text"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="e.g., Database, Security, Engineering"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            <datalist id="category-suggestions">
              {existingCategories.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
            {fieldErrors.category && (
              <p className="mt-1 text-xs text-rose-600">{fieldErrors.category}</p>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="doc-description" className="block text-sm font-medium text-slate-700">
                Description <span className="text-rose-500">*</span>
              </label>
              <span className="text-xs text-slate-400">{description.trim().length} / 500</span>
            </div>
            <textarea
              id="doc-description"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Short summary (10–500 characters)"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {fieldErrors.description && (
              <p className="mt-1 text-xs text-rose-600">{fieldErrors.description}</p>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="doc-content" className="block text-sm font-medium text-slate-700">
                Full Content <span className="text-rose-500">*</span>
              </label>
              <span className="text-xs text-slate-400">
                {content.trim().length} chars (min 50)
              </span>
            </div>
            <textarea
              id="doc-content"
              rows={7}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Full document text (at least 50 characters)..."
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            />
            {fieldErrors.content && (
              <p className="mt-1 text-xs text-rose-600">{fieldErrors.content}</p>
            )}
          </div>

          <div className="flex justify-end gap-3 border-t border-slate-200 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {submitting ? "Saving..." : editingDoc ? "Save Changes" : "Create Document"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

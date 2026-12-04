import type {
  ApiErrorPayload,
  CategoriesResponse,
  DocumentItem,
  DocumentListResponse,
  DocumentPayload,
  HealthResponse,
  KeywordSearchResponse,
  NaturalLanguageQueryResponse,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api";

export class ApiClientError extends Error {
  public readonly code: string;
  public readonly status: number;
  public readonly hint?: string;
  public readonly fieldErrors: Array<{ field: string; message: string }>;

  constructor(
    message: string,
    code: string,
    status: number,
    hint?: string,
    fieldErrors: Array<{ field: string; message: string }> = []
  ) {
    super(message);
    this.name = "ApiClientError";
    this.code = code;
    this.status = status;
    this.hint = hint;
    this.fieldErrors = fieldErrors;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    // Non-JSON response fallback
  }

  if (!response.ok) {
    const errPayload = data as ApiErrorPayload | null;
    if (errPayload?.error) {
      const details = errPayload.error.details ?? {};
      const fieldErrors = Array.isArray(details.fields)
        ? details.fields.map((f) => ({
            field: f.field ?? "field",
            message: f.message ?? "Invalid value",
          }))
        : [];
      throw new ApiClientError(
        errPayload.error.message,
        errPayload.error.code,
        response.status,
        typeof details.hint === "string" ? details.hint : undefined,
        fieldErrors
      );
    }
    throw new ApiClientError(
      `Request failed with status ${response.status}`,
      "HTTP_ERROR",
      response.status
    );
  }

  return data as T;
}

export const api = {
  getHealth: (): Promise<HealthResponse> => request("/health"),

  getCategories: (): Promise<CategoriesResponse> => request("/categories"),

  listDocuments: (params: {
    category?: string;
    page?: number;
    pageSize?: number;
  }): Promise<DocumentListResponse> => {
    const qs = new URLSearchParams();
    if (params.category) qs.set("category", params.category);
    if (params.page) qs.set("page", String(params.page));
    if (params.pageSize) qs.set("page_size", String(params.pageSize));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request(`/documents${suffix}`);
  },

  getDocument: (id: number): Promise<DocumentItem> => request(`/documents/${id}`),

  createDocument: (payload: DocumentPayload): Promise<DocumentItem> =>
    request("/documents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateDocument: (id: number, payload: DocumentPayload): Promise<DocumentItem> =>
    request(`/documents/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteDocument: (id: number): Promise<void> =>
    request(`/documents/${id}`, {
      method: "DELETE",
    }),

  keywordSearch: (params: {
    query: string;
    limit?: number;
    category?: string;
  }): Promise<KeywordSearchResponse> => {
    const qs = new URLSearchParams({ q: params.query });
    if (params.limit) qs.set("limit", String(params.limit));
    if (params.category) qs.set("category", params.category);
    return request(`/documents/search?${qs.toString()}`);
  },

  naturalLanguageQuery: (params: {
    query: string;
    limit?: number;
    category?: string;
  }): Promise<NaturalLanguageQueryResponse> =>
    request("/query", {
      method: "POST",
      body: JSON.stringify({
        query: params.query,
        limit: params.limit ?? 5,
        category: params.category || null,
      }),
    }),
};

import React from "react";

function decodeBasicEntities(input: string): string {
  return input
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#x27;/g, "'")
    .replace(/&#39;/g, "'");
}

/**
 * Safely render backend-generated snippets containing `<mark>...</mark>` tags
 * without using dangerouslySetInnerHTML.
 */
export function renderMarkedSnippet(snippet: string): React.ReactNode {
  const parts = snippet.split(/(<mark>.*?<\/mark>)/gi);
  return parts.map((part, idx) => {
    const match = part.match(/^<mark>(.*?)<\/mark>$/i);
    if (match) {
      return <mark key={idx}>{decodeBasicEntities(match[1])}</mark>;
    }
    return <React.Fragment key={idx}>{decodeBasicEntities(part)}</React.Fragment>;
  });
}

/**
 * Highlight matched query terms inside plain document text in the viewer modal.
 */
export function highlightTextWithTerms(text: string, terms: string[]): React.ReactNode {
  const cleanTerms = Array.from(
    new Set(
      terms
        .map((t) => t.trim().toLowerCase())
        .filter((t) => t.length >= 2)
    )
  );
  if (cleanTerms.length === 0) {
    return text;
  }

  // Match whole words or prefix stems (e.g. 'index' highlights 'indexing', 'indexes')
  const escaped = cleanTerms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const regex = new RegExp(`(\\b(?:${escaped.join("|")})[a-z0-9]*)`, "gi");
  const segments = text.split(regex);

  return segments.map((seg, idx) => {
    if (idx % 2 === 1) {
      return <mark key={idx}>{seg}</mark>;
    }
    return <React.Fragment key={idx}>{seg}</React.Fragment>;
  });
}

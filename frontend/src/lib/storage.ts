import type { AnalysisCreated } from "./api";

/**
 * Keeps the latest results in this browser tab only (sessionStorage), so the Results page can
 * open straight after an analysis. It holds evidence snippets, never the resume itself, and
 * it disappears when the tab closes. Phase B adds loading by link from the API.
 */

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export const isAnalysisId = (id: string): boolean => UUID.test(id);

export const analysisStorageKey = (id: string): string => `skillbridge:analysis:${id}`;

export function saveAnalysis(analysis: AnalysisCreated): void {
  try {
    sessionStorage.setItem(analysisStorageKey(analysis.id), JSON.stringify(analysis));
  } catch {
    // Storage can be blocked (private mode, quota): the result just will not survive a reload.
  }
}

export function loadAnalysis(id: string): AnalysisCreated | null {
  if (!isAnalysisId(id)) return null;
  try {
    const raw = sessionStorage.getItem(analysisStorageKey(id));
    if (raw === null) return null;
    const parsed: unknown = JSON.parse(raw);
    const candidate = parsed as Partial<AnalysisCreated> | null;
    if (!candidate || candidate.id !== id || !Array.isArray(candidate.skills)) return null;
    return candidate as AnalysisCreated;
  } catch {
    return null;
  }
}

export function removeAnalysis(id: string): void {
  if (!isAnalysisId(id)) return;
  try {
    sessionStorage.removeItem(analysisStorageKey(id));
  } catch {
    // Nothing to forget if storage is blocked.
  }
}

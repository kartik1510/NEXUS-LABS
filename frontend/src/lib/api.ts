/**
 * The one typed API client. Types come from `api-types.ts`, which is generated from the
 * backend's OpenAPI document (`npm run gen:api`), so the UI cannot drift from the API.
 */

import type { components } from "./api-types";
import { type ClientErrorCode, friendlyMessage, isErrorCode } from "./errors";
import { getToken } from "./token";

export type Analysis = components["schemas"]["AnalysisOut"];
/** What `POST /analyses` returns: the analysis, plus the tips that need the resume text. */
export type AnalysisCreated = components["schemas"]["AnalysisCreatedOut"];
export type AnalysisSummary = components["schemas"]["AnalysisSummaryOut"];
export type SkillResult = components["schemas"]["SkillResultOut"];
export type Evidence = components["schemas"]["EvidenceOut"];
export type Gap = components["schemas"]["GapOut"];
export type Resource = components["schemas"]["ResourceOut"];
export type JobSummary = components["schemas"]["JobSummaryOut"];
export type JobDetail = components["schemas"]["JobDetailOut"];
export type Status = SkillResult["status"];
export type RoadmapStep = components["schemas"]["RoadmapStepOut"];
export type Tip = components["schemas"]["TipOut"];
export type WhatIf = components["schemas"]["WhatIfOut"];
export type RoleRank = components["schemas"]["RoleRankOut"];

export const API_BASE = (
  process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/+$/, "");

export class ApiRequestError extends Error {
  readonly code: ClientErrorCode;
  readonly status: number;

  constructor(code: ClientErrorCode, status: number) {
    super(friendlyMessage(code));
    this.name = "ApiRequestError";
    this.code = code;
    this.status = status;
  }
}

async function toApiError(response: Response): Promise<ApiRequestError> {
  let code: ClientErrorCode = "internal_error";
  try {
    const body: unknown = await response.json();
    const candidate = (body as { code?: unknown } | null)?.code;
    if (isErrorCode(candidate)) code = candidate;
  } catch {
    // Not JSON (for example a proxy error page): keep the generic code.
  }
  return new ApiRequestError(code, response.status);
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiRequestError("network_error", 0);
  }
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** The one request function every call goes through, so the token is never forgotten. */
const request = apiRequest;

export function listJobs(): Promise<JobSummary[]> {
  return request<JobSummary[]>("/jobs");
}

/** A resume plus exactly one way of saying which role: a curated role id or a pasted posting. */
export type AnalysisInput = { resume: File } & (
  | { jobId: string; jobText?: undefined }
  | { jobText: string; jobId?: undefined }
);

export function createAnalysis(input: AnalysisInput): Promise<AnalysisCreated> {
  const form = new FormData();
  form.append("resume", input.resume);
  if (input.jobText !== undefined) form.append("job_text", input.jobText);
  else form.append("job_id", input.jobId);
  // No Content-Type header: the browser adds the multipart boundary itself.
  return request<AnalysisCreated>("/analyses", { method: "POST", body: form });
}

/** What the coverage would be if one more skill were matched. */
export function whatIf(analysisId: string, add: string): Promise<WhatIf> {
  const query = `?add=${encodeURIComponent(add)}`;
  return request<WhatIf>(
    `/analyses/${encodeURIComponent(analysisId)}/what-if${query}`,
  );
}

/** How well every curated role fits this resume, best first. A preview: nothing is stored. */
export function rankRoles(resume: File): Promise<RoleRank[]> {
  const form = new FormData();
  form.append("resume", resume);
  return request<RoleRank[]>("/analyses/rank-roles", { method: "POST", body: form });
}

/** The URL of the downloadable PDF of one result. */
export function analysisPdfUrl(analysisId: string): string {
  return `${API_BASE}/analyses/${encodeURIComponent(analysisId)}/pdf`;
}

/** The caller's own results, newest first. Needs accounts. */
export function listAnalyses(): Promise<AnalysisSummary[]> {
  return request<AnalysisSummary[]>("/analyses");
}

export function getAnalysis(id: string): Promise<Analysis> {
  return request<Analysis>(`/analyses/${encodeURIComponent(id)}`);
}

export function deleteAnalysis(id: string): Promise<void> {
  return request<void>(`/analyses/${encodeURIComponent(id)}`, { method: "DELETE" });
}

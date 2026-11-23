/** Stable error codes from the API, and the plain-language text the UI shows for each. */

export const ERROR_CODES = [
  "unsupported_format",
  "file_too_large",
  "too_many_pages",
  "no_text_layer",
  "corrupt_file",
  "unknown_job",
  "model_unavailable",
  "not_found",
  "expired",
  "invalid_request",
  "internal_error",
  "not_ready",
  "unauthorized",
  "forbidden",
  "conflict",
  "too_many_attempts",
] as const;

export type ErrorCode = (typeof ERROR_CODES)[number];
export type ClientErrorCode = ErrorCode | "network_error";

const MESSAGES: Record<ClientErrorCode, string> = {
  unsupported_format:
    "That file type is not supported. Please upload your resume as a PDF or a Word (.docx) file.",
  file_too_large: "That file is larger than 10 MB. Try a smaller or compressed version.",
  too_many_pages:
    "That PDF has more than 40 pages. Upload just your resume, which should be much shorter.",
  no_text_layer:
    "This PDF looks scanned; export a text version and upload that instead. A scan, or a picture of a resume saved as a PDF, has no text for us to read: if you cannot select the words with your mouse, that is the case.",
  corrupt_file:
    "We could not read that file. It may be damaged or password-protected. Try exporting it again.",
  unknown_job: "That role is not available. Please choose one from the list.",
  model_unavailable:
    "The language model used for deeper matching is not available right now. Please try again later.",
  not_found: "We could not find that analysis. It may have been deleted.",
  expired: "That analysis has expired and was deleted. Upload your resume again to get a new one.",
  invalid_request: "Something was missing from your request. Choose a resume and a role, then try again.",
  internal_error: "Something went wrong on our side. Please try again.",
  not_ready: "The service is still starting or is missing its data. Please try again in a moment.",
  unauthorized: "Please sign in to do that.",
  forbidden: "You are not allowed to do that.",
  conflict: "That name is already taken.",
  too_many_attempts: "Too many attempts. Wait a few minutes and try again.",
  network_error: "We could not reach the server. Check that the API is running, then try again.",
};

export function isErrorCode(value: unknown): value is ErrorCode {
  return typeof value === "string" && (ERROR_CODES as readonly string[]).includes(value);
}

/** Plain-language text for a code; unknown codes get the generic message. */
export function friendlyMessage(code: ClientErrorCode): string {
  return MESSAGES[code] ?? MESSAGES.internal_error;
}

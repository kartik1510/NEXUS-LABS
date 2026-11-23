import { describe, expect, it, vi } from "vitest";

import {
  API_BASE,
  ApiRequestError,
  createAnalysis,
  deleteAnalysis,
  getAnalysis,
  listJobs,
  rankRoles,
  whatIf,
} from "@/lib/api";

import { sampleAnalysis } from "./fixtures";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const resume = new File(["%PDF-1.4 demo"], "resume.pdf", { type: "application/pdf" });

describe("API client", () => {
  it("defaults to the loopback API and strips a trailing slash", () => {
    expect(API_BASE).toBe("http://127.0.0.1:8000/api/v1");
  });

  it("posts the resume and role as multipart and returns the analysis", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(sampleAnalysis));
    vi.stubGlobal("fetch", fetchMock);

    const result = await createAnalysis({ resume, jobId: "junior-backend-engineer" });

    expect(result).toEqual(sampleAnalysis);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/analyses`);
    expect(init.method).toBe("POST");
    const body = init.body as FormData;
    expect(body).toBeInstanceOf(FormData);
    expect(body.get("job_id")).toBe("junior-backend-engineer");
    expect((body.get("resume") as File).name).toBe("resume.pdf");
    // The browser must set the multipart boundary itself.
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("throws an ApiRequestError carrying the backend error code and status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse({ code: "file_too_large", message: "The file is too large." }, 413),
      ),
    );

    const failure = createAnalysis({ resume, jobId: "x" });

    await expect(failure).rejects.toBeInstanceOf(ApiRequestError);
    await expect(failure).rejects.toMatchObject({ code: "file_too_large", status: 413 });
  });

  it("maps a code it does not know to internal_error", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ code: "from_the_future", message: "?" }, 400)),
    );

    await expect(createAnalysis({ resume, jobId: "x" })).rejects.toMatchObject({
      code: "internal_error",
      status: 400,
    });
  });

  it("copes with a non-JSON error page such as a proxy 502", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("<html>Bad gateway</html>", { status: 502 })),
    );

    await expect(createAnalysis({ resume, jobId: "x" })).rejects.toMatchObject({
      code: "internal_error",
      status: 502,
    });
  });

  it("reports an unreachable server as network_error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(listJobs()).rejects.toMatchObject({ code: "network_error", status: 0 });
  });

  it("lists jobs with a plain GET", async () => {
    const jobs = [{ id: "data-analyst", title: "Data Analyst", skill_count: 8 }];
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(jobs));
    vi.stubGlobal("fetch", fetchMock);

    await expect(listJobs()).resolves.toEqual(jobs);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit | undefined];
    expect(url).toBe(`${API_BASE}/jobs`);
    expect(init?.method ?? "GET").toBe("GET");
  });

  it("never puts the resume's content or filename into the URL", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(sampleAnalysis));
    vi.stubGlobal("fetch", fetchMock);

    await createAnalysis({ resume, jobId: "junior-backend-engineer" });

    expect(String(fetchMock.mock.calls[0][0])).not.toMatch(/resume\.pdf|%PDF/);
  });

  it("sends a pasted job description instead of a role id", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(sampleAnalysis));
    vi.stubGlobal("fetch", fetchMock);

    await createAnalysis({ resume, jobText: "We need Python and SQL." });

    const body = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData;
    expect(body.get("job_text")).toBe("We need Python and SQL.");
    expect(body.has("job_id")).toBe(false);
  });

  it("loads an analysis by id", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(sampleAnalysis));
    vi.stubGlobal("fetch", fetchMock);

    await expect(getAnalysis(sampleAnalysis.id)).resolves.toEqual(sampleAnalysis);

    expect(String(fetchMock.mock.calls[0][0])).toBe(`${API_BASE}/analyses/${sampleAnalysis.id}`);
  });

  it("maps 404 and 410 on a reload to not_found and expired", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(jsonResponse({ code: "not_found", message: "x" }, 404))
        .mockResolvedValueOnce(jsonResponse({ code: "expired", message: "x" }, 410)),
    );

    await expect(getAnalysis("a")).rejects.toMatchObject({ code: "not_found", status: 404 });
    await expect(getAnalysis("b")).rejects.toMatchObject({ code: "expired", status: 410 });
  });

  it("deletes with DELETE and accepts an empty 204 answer", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(deleteAnalysis(sampleAnalysis.id)).resolves.toBeUndefined();

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/analyses/${sampleAnalysis.id}`);
    expect(init.method).toBe("DELETE");
  });

  it("surfaces a failed delete as an ApiRequestError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(jsonResponse({ code: "not_found", message: "x" }, 404)),
    );

    await expect(deleteAnalysis("zzz")).rejects.toMatchObject({ code: "not_found" });
  });

  it("encodes the id so it cannot change the path", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(sampleAnalysis));
    vi.stubGlobal("fetch", fetchMock);

    await getAnalysis("../jobs");

    expect(String(fetchMock.mock.calls[0][0])).toBe(`${API_BASE}/analyses/..%2Fjobs`);
  });

  it("asks what the score would be with one more skill", async () => {
    const outcome = { added_skill_id: "linux", before: 85, after: 90, delta: 5 };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(outcome));
    vi.stubGlobal("fetch", fetchMock);

    await expect(whatIf(sampleAnalysis.id, "linux")).resolves.toEqual(outcome);

    expect(String(fetchMock.mock.calls[0][0])).toBe(
      `${API_BASE}/analyses/${sampleAnalysis.id}/what-if?add=linux`,
    );
  });

  it("encodes the skill id in the what-if query", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ added_skill_id: "a", before: 0, after: 0, delta: 0 }));
    vi.stubGlobal("fetch", fetchMock);

    await whatIf(sampleAnalysis.id, "c++ & co");

    expect(String(fetchMock.mock.calls[0][0])).toContain("add=c%2B%2B%20%26%20co");
  });

  it("ranks the roles for a resume without sending a role id", async () => {
    const roles = [{ job_id: "junior-backend-engineer", title: "Junior Backend Engineer", score: 85 }];
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(roles));
    vi.stubGlobal("fetch", fetchMock);

    await expect(rankRoles(resume)).resolves.toEqual(roles);

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/analyses/rank-roles`);
    expect(init.method).toBe("POST");
    const body = init.body as FormData;
    expect((body.get("resume") as File).name).toBe("resume.pdf");
    expect(body.has("job_id")).toBe(false);
  });
});

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AnalyzePage from "@/app/analyze/page";
import { ApiRequestError, type Analysis, createAnalysis, listJobs } from "@/lib/api";
import { loadAnalysis } from "@/lib/storage";

import { sampleAnalysis } from "./fixtures";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, listJobs: vi.fn(), createAnalysis: vi.fn() };
});

const jobs = [
  { id: "junior-backend-engineer", title: "Junior Backend Engineer", skill_count: 10 },
  { id: "data-analyst", title: "Data Analyst", skill_count: 8 },
];
const pdf = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => (resolve = r));
  return { promise, resolve };
}

async function fillForm(user: ReturnType<typeof userEvent.setup>) {
  await screen.findByRole("option", { name: "Data Analyst" });
  await user.upload(screen.getByLabelText(/resume file/i), pdf);
  await user.selectOptions(screen.getByLabelText(/^role/i), "junior-backend-engineer");
}

beforeEach(() => {
  push.mockReset();
  sessionStorage.clear();
  vi.mocked(listJobs).mockReset().mockResolvedValue(jobs);
  vi.mocked(createAnalysis).mockReset();
});

describe("Analyze page", () => {
  it("shows a loading state, then the roles", async () => {
    render(<AnalyzePage />);

    expect(screen.getByText(/loading roles/i)).toBeInTheDocument();
    expect(await screen.findByRole("option", { name: "Junior Backend Engineer" })).toBeInTheDocument();
    expect(screen.queryByText(/loading roles/i)).not.toBeInTheDocument();
  });

  it("keeps the button disabled until a resume and a role are chosen", async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<AnalyzePage />);
    const button = screen.getByRole("button", { name: /analyze resume/i });
    expect(button).toBeDisabled();

    await screen.findByRole("option", { name: "Data Analyst" });
    await user.upload(screen.getByLabelText(/resume file/i), pdf);
    expect(button).toBeDisabled();

    await user.selectOptions(screen.getByLabelText(/^role/i), "data-analyst");
    expect(button).toBeEnabled();
  });

  it("submits the resume and role, shows progress, saves the result and opens it", async () => {
    const user = userEvent.setup({ applyAccept: false });
    const pending = deferred<Analysis>();
    vi.mocked(createAnalysis).mockReturnValue(pending.promise);
    render(<AnalyzePage />);
    await fillForm(user);

    await user.click(screen.getByRole("button", { name: /analyze resume/i }));

    expect(createAnalysis).toHaveBeenCalledWith({ resume: pdf, jobId: "junior-backend-engineer" });
    const busy = screen.getByRole("button", { name: /analyzing/i });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");

    pending.resolve(sampleAnalysis);

    await waitFor(() => expect(push).toHaveBeenCalledWith(`/results/${sampleAnalysis.id}`));
    expect(loadAnalysis(sampleAnalysis.id)).toEqual(sampleAnalysis);
  });

  it("shows a plain-language error for a scanned PDF and lets the user try again", async () => {
    const user = userEvent.setup({ applyAccept: false });
    vi.mocked(createAnalysis).mockRejectedValue(new ApiRequestError("no_text_layer", 422));
    render(<AnalyzePage />);
    await fillForm(user);

    await user.click(screen.getByRole("button", { name: /analyze resume/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "This PDF looks scanned; export a text version",
    );
    expect(screen.getByRole("button", { name: /analyze resume/i })).toBeEnabled();
    expect(push).not.toHaveBeenCalled();
  });

  it("explains an unreachable server", async () => {
    const user = userEvent.setup({ applyAccept: false });
    vi.mocked(createAnalysis).mockRejectedValue(new ApiRequestError("network_error", 0));
    render(<AnalyzePage />);
    await fillForm(user);

    await user.click(screen.getByRole("button", { name: /analyze resume/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not reach the server/i);
  });

  it("recovers when the role list fails to load", async () => {
    const user = userEvent.setup();
    vi.mocked(listJobs)
      .mockReset()
      .mockRejectedValueOnce(new ApiRequestError("network_error", 0))
      .mockResolvedValueOnce(jobs);
    render(<AnalyzePage />);

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not reach the server/i);
    await user.click(screen.getByRole("button", { name: /try again/i }));

    expect(await screen.findByRole("option", { name: "Data Analyst" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("rejects an unsupported file in the browser and clears the message on a good file", async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<AnalyzePage />);
    await screen.findByRole("option", { name: "Data Analyst" });
    const zone = screen.getByRole("button", { name: /choose a (different )?file/i });

    fireEvent.drop(zone, { dataTransfer: { files: [new File(["x"], "photo.png", { type: "image/png" })] } });

    expect(await screen.findByRole("alert")).toHaveTextContent(/not supported/i);
    expect(createAnalysis).not.toHaveBeenCalled();

    await user.upload(screen.getByLabelText(/resume file/i), pdf);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("tells the user what happens to their resume", () => {
    render(<AnalyzePage />);

    expect(screen.getByText(/only the sentences that back a result are kept/i)).toBeInTheDocument();
  });

  it("offers two ways to say which role: choose one, or paste a job description", async () => {
    const user = userEvent.setup({ applyAccept: false });
    render(<AnalyzePage />);
    await screen.findByRole("option", { name: "Data Analyst" });

    const choose = screen.getByRole("tab", { name: /choose a role/i });
    const paste = screen.getByRole("tab", { name: /paste a job description/i });
    expect(choose).toHaveAttribute("aria-selected", "true");
    expect(screen.queryByLabelText("Job description")).not.toBeInTheDocument();

    await user.click(paste);

    expect(paste).toHaveAttribute("aria-selected", "true");
    expect(screen.getByLabelText("Job description")).toBeInTheDocument();
    expect(screen.queryByLabelText(/^role/i)).not.toBeInTheDocument();
  });

  it("submits a pasted job description instead of a role id", async () => {
    const user = userEvent.setup({ applyAccept: false });
    vi.mocked(createAnalysis).mockResolvedValue(sampleAnalysis);
    render(<AnalyzePage />);
    await screen.findByRole("option", { name: "Data Analyst" });
    await user.upload(screen.getByLabelText(/resume file/i), pdf);
    await user.click(screen.getByRole("tab", { name: /paste a job description/i }));
    const button = screen.getByRole("button", { name: /analyze resume/i });
    expect(button).toBeDisabled();

    await user.type(screen.getByLabelText("Job description"), "We need Python and SQL experience.");
    expect(button).toBeEnabled();
    await user.click(button);

    expect(createAnalysis).toHaveBeenCalledWith({
      resume: pdf,
      jobText: "We need Python and SQL experience.",
    });
    await waitFor(() => expect(push).toHaveBeenCalledWith(`/results/${sampleAnalysis.id}`));
  });

  it("explains a job description with no known skills", async () => {
    const user = userEvent.setup({ applyAccept: false });
    vi.mocked(createAnalysis).mockRejectedValue(new ApiRequestError("unknown_job", 422));
    render(<AnalyzePage />);
    await screen.findByRole("option", { name: "Data Analyst" });
    await user.upload(screen.getByLabelText(/resume file/i), pdf);
    await user.click(screen.getByRole("tab", { name: /paste a job description/i }));
    await user.type(screen.getByLabelText("Job description"), "We want someone friendly and kind.");

    await user.click(screen.getByRole("button", { name: /analyze resume/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/role/i);
  });
});

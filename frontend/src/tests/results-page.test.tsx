import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import ResultsPage from "@/app/results/[id]/page";
import { ApiRequestError, deleteAnalysis, getAnalysis } from "@/lib/api";
import { loadAnalysis, saveAnalysis } from "@/lib/storage";

import { hybridAnalysis, sampleAnalysis } from "./fixtures";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, getAnalysis: vi.fn(), deleteAnalysis: vi.fn() };
});

const UNSEEN = "11111111-1111-4111-8111-111111111111";

beforeEach(() => {
  push.mockReset();
  sessionStorage.clear();
  vi.mocked(getAnalysis).mockReset().mockRejectedValue(new ApiRequestError("not_found", 404));
  vi.mocked(deleteAnalysis).mockReset().mockResolvedValue(undefined);
});

describe("Results page", () => {
  it("shows the role, the coverage score and both disclaimers", async () => {
    saveAnalysis(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);

    expect(
      await screen.findByRole("heading", { level: 1, name: "Junior Backend Engineer" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /coverage 80 percent/i })).toBeInTheDocument();
    expect(screen.getByText("A missing keyword does not prove a missing skill.")).toBeInTheDocument();
    expect(screen.getByText("A present keyword does not prove proficiency.")).toBeInTheDocument();
    expect(getAnalysis).not.toHaveBeenCalled(); // already in this tab: no request needed
  });

  it("groups skills, lists the biggest gaps first and recommends resources", async () => {
    saveAnalysis(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);

    const matched = await screen.findByRole("region", { name: /^matched/i });
    expect(within(matched).getByRole("heading", { name: "Python" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: /^potentially missing/i })).toHaveTextContent("Linux");
    expect(screen.getByRole("heading", { name: /biggest gaps/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /linux command line/i })).toBeInTheDocument();
  });

  it("keeps the formula collapsed until asked", async () => {
    const user = userEvent.setup();
    saveAnalysis(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);

    const toggle = await screen.findByRole("button", { name: /how is coverage calculated/i });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
  });

  it("shows keyword coverage and the potential estimate side by side in hybrid mode", async () => {
    saveAnalysis(hybridAnalysis);
    render(<ResultsPage params={{ id: hybridAnalysis.id }} />);

    expect(await screen.findByRole("img", { name: /^coverage 80 percent/i })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /potential coverage 84 percent/i })).toBeInTheDocument();
    expect(screen.getByText(/estimate/i)).toBeInTheDocument();
    const uncertain = screen.getByRole("region", { name: /^uncertain/i });
    expect(within(uncertain).getByRole("heading", { name: "Docker" })).toBeInTheDocument();
  });

  it("does not show a potential gauge in keyword mode", async () => {
    saveAnalysis(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);

    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("img", { name: /potential coverage/i })).not.toBeInTheDocument();
  });
});

describe("Results page: opened by link", () => {
  it("loads a result from the API when this tab has not seen it, and keeps it for a refresh", async () => {
    vi.mocked(getAnalysis).mockResolvedValue(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);

    expect(await screen.findByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeInTheDocument();
    expect(getAnalysis).toHaveBeenCalledWith(sampleAnalysis.id);
    expect(loadAnalysis(sampleAnalysis.id)).toEqual(sampleAnalysis);
  });

  it.each([UNSEEN, "not-a-uuid", "../../secret"])(
    "says it cannot find %s and points back to Analyze",
    async (id) => {
      render(<ResultsPage params={{ id }} />);

      expect(await screen.findByText(/can.t find this result/i)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /analyze a resume/i })).toHaveAttribute("href", "/analyze");
    },
  );

  it("does not even ask the API about an id that is not a UUID", async () => {
    render(<ResultsPage params={{ id: "not-a-uuid" }} />);

    await screen.findByText(/can.t find this result/i);
    expect(getAnalysis).not.toHaveBeenCalled();
  });

  it("explains an expired result", async () => {
    vi.mocked(getAnalysis).mockRejectedValue(new ApiRequestError("expired", 410));
    render(<ResultsPage params={{ id: UNSEEN }} />);

    expect(await screen.findByText(/has expired and was deleted/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /analyze a resume/i })).toBeInTheDocument();
  });

  it("offers a retry when the server cannot be reached", async () => {
    const user = userEvent.setup();
    vi.mocked(getAnalysis)
      .mockRejectedValueOnce(new ApiRequestError("network_error", 0))
      .mockResolvedValueOnce(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not reach the server/i);
    await user.click(screen.getByRole("button", { name: /try again/i }));

    expect(await screen.findByRole("heading", { level: 1, name: "Junior Backend Engineer" })).toBeInTheDocument();
  });
});

describe("Results page: delete", () => {
  async function openResult() {
    saveAnalysis(sampleAnalysis);
    render(<ResultsPage params={{ id: sampleAnalysis.id }} />);
    return screen.findByRole("button", { name: /delete this result/i });
  }

  it("asks for confirmation before deleting anything", async () => {
    const user = userEvent.setup();
    await user.click(await openResult());

    expect(screen.getByText(/cannot be undone/i)).toBeInTheDocument();
    expect(deleteAnalysis).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: /keep it/i }));
    expect(screen.queryByText(/cannot be undone/i)).not.toBeInTheDocument();
    expect(deleteAnalysis).not.toHaveBeenCalled();
  });

  it("deletes on the server, forgets the local copy and returns to Analyze", async () => {
    const user = userEvent.setup();
    await user.click(await openResult());

    await user.click(screen.getByRole("button", { name: /yes, delete it/i }));

    await waitFor(() => expect(push).toHaveBeenCalledWith("/analyze"));
    expect(deleteAnalysis).toHaveBeenCalledWith(sampleAnalysis.id);
    expect(loadAnalysis(sampleAnalysis.id)).toBeNull();
  });

  it("keeps the result and says why when the delete fails", async () => {
    const user = userEvent.setup();
    vi.mocked(deleteAnalysis).mockRejectedValue(new ApiRequestError("network_error", 0));
    await user.click(await openResult());

    await user.click(screen.getByRole("button", { name: /yes, delete it/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not reach the server/i);
    expect(push).not.toHaveBeenCalled();
    expect(loadAnalysis(sampleAnalysis.id)).toEqual(sampleAnalysis);
  });
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CategoryRadar } from "@/components/CategoryRadar";
import { ResumeTips } from "@/components/ResumeTips";
import { ResultsTabs } from "@/components/ResultsTabs";
import { ResultsView } from "@/components/ResultsView";
import { RoleCompare } from "@/components/RoleCompare";
import { RoleRanking } from "@/components/RoleRanking";
import { Roadmap } from "@/components/Roadmap";
import { WhatIf } from "@/components/WhatIf";
import {
  type AnalysisCreated,
  type WhatIf as WhatIfResult,
  analysisPdfUrl,
  rankRoles,
  whatIf,
} from "@/lib/api";

import { sampleAnalysis } from "./fixtures";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, whatIf: vi.fn(), rankRoles: vi.fn() };
});

const steps = [
  { skill_id: "sql", name: "SQL", weight: 0.15, required: true },
  { skill_id: "postgresql", name: "PostgreSQL", weight: 0.1, required: true },
  { skill_id: "linux", name: "Linux", weight: 0, required: false },
];

const gaps = [
  { skill_id: "linux", name: "Linux", weight: 0.05 },
  { skill_id: "ci-cd", name: "CI/CD", weight: 0.05 },
];

beforeEach(() => {
  vi.mocked(whatIf).mockReset();
  vi.mocked(rankRoles).mockReset();
});

describe("Roadmap", () => {
  it("lists the steps in the order they should be learned", () => {
    render(<Roadmap steps={steps} />);

    const items = screen.getAllByRole("listitem").map((li) => li.textContent ?? "");
    expect(items[0]).toContain("SQL");
    expect(items[1]).toContain("PostgreSQL");
    expect(items[2]).toContain("Linux");
  });

  it("says which skills the role asks for and which are only prerequisites", () => {
    render(<Roadmap steps={steps} />);

    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent(/this role asks for/i);
    expect(items[2]).toHaveTextContent(/prerequisite/i);
  });

  it("shows the weight of a skill the role asks for", () => {
    render(<Roadmap steps={steps} />);

    expect(screen.getAllByRole("listitem")[0]).toHaveTextContent("15%");
  });

  it("says so when there is nothing to learn", () => {
    render(<Roadmap steps={[]} />);

    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
    expect(screen.getByText(/nothing to learn/i)).toBeInTheDocument();
  });
});

describe("ResumeTips", () => {
  it("shows every tip", () => {
    render(
      <ResumeTips
        tips={[
          { code: "too_short", message: "This resume is only 40 words." },
          { code: "missing_contact", message: "There is no email address in the resume." },
        ]}
      />,
    );

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("This resume is only 40 words.");
    expect(items[1]).toHaveTextContent("There is no email address in the resume.");
  });

  it("explains why there are no tips after a reload", () => {
    render(<ResumeTips tips={undefined} />);

    expect(screen.getByText(/only available right after/i)).toBeInTheDocument();
  });

  it("says so when the resume raised no tips", () => {
    render(<ResumeTips tips={[]} />);

    expect(screen.getByText(/nothing to flag/i)).toBeInTheDocument();
  });
});

describe("CategoryRadar labels", () => {
  it("keeps every axis label inside the drawing", () => {
    const coverage = { language: 100, data: 100, devops: 0, practices: 45.5, web: 100 };
    const { container } = render(<CategoryRadar coverage={coverage} />);
    const svg = container.querySelector("svg") as SVGSVGElement;
    const width = Number(svg.getAttribute("viewBox")?.split(" ")[2]);
    const charWidth = 6.5; // generous for 11px type

    for (const text of Array.from(svg.querySelectorAll("text"))) {
      const x = Number(text.getAttribute("x"));
      const extent = (text.textContent ?? "").length * charWidth;
      const anchor = text.getAttribute("text-anchor");
      const left = anchor === "end" ? x - extent : anchor === "middle" ? x - extent / 2 : x;
      const right = anchor === "end" ? x : anchor === "middle" ? x + extent / 2 : x + extent;
      expect(left, text.textContent ?? "").toBeGreaterThanOrEqual(0);
      expect(right, text.textContent ?? "").toBeLessThanOrEqual(width);
    }
  });
});

describe("CategoryRadar", () => {
  const coverage = { language: 100, devops: 44.444444, practices: 77.272727 };

  it("draws one axis per category with a polygon over them", () => {
    const { container } = render(<CategoryRadar coverage={coverage} />);

    const chart = screen.getByRole("img", { name: /coverage by category/i });
    expect(chart).toBeInTheDocument();
    const polygon = container.querySelector("polygon[data-series]");
    expect(polygon).not.toBeNull();
    expect((polygon?.getAttribute("points") ?? "").trim().split(/\s+/)).toHaveLength(3);
  });

  it("shows the percentage for every category", () => {
    render(<CategoryRadar coverage={coverage} />);

    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("44.4%")).toBeInTheDocument();
    expect(screen.getAllByText("Language").length).toBeGreaterThan(0);
  });

  it("falls back to bars when there are too few categories for a radar", () => {
    const { container } = render(<CategoryRadar coverage={{ language: 100, data: 50 }} />);

    expect(screen.queryByRole("img", { name: /coverage by category/i })).not.toBeInTheDocument();
    expect(container.querySelector("svg")).toBeNull();
    expect(screen.getByText("100%")).toBeInTheDocument();
    expect(screen.getByText("50%")).toBeInTheDocument();
  });

  it("renders nothing when there are no categories", () => {
    const { container } = render(<CategoryRadar coverage={{}} />);

    expect(container).toBeEmptyDOMElement();
  });
});

describe("RoleRanking", () => {
  it("lists the roles with their score", () => {
    render(
      <RoleRanking
        roles={[
          { job_id: "junior-backend-engineer", title: "Junior Backend Engineer", score: 85 },
          { job_id: "data-analyst", title: "Data Analyst", score: 50 },
        ]}
      />,
    );

    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Junior Backend Engineer");
    expect(items[0]).toHaveTextContent("85");
    expect(items[1]).toHaveTextContent("Data Analyst");
  });

  it("says so when no role fits", () => {
    render(<RoleRanking roles={[]} />);

    expect(screen.getByText(/no role/i)).toBeInTheDocument();
  });
});

describe("WhatIf", () => {
  it("asks the API what one more skill would give and shows the new score", async () => {
    const user = userEvent.setup();
    vi.mocked(whatIf).mockResolvedValue({
      added_skill_id: "linux",
      before: 85,
      after: 90,
      delta: 5,
    } as WhatIfResult);
    render(<WhatIf analysisId="abc" gaps={gaps} />);

    await user.selectOptions(screen.getByLabelText(/what if i add/i), "linux");
    await user.click(screen.getByRole("button", { name: /show the new score/i }));

    expect(await screen.findByText(/add linux/i)).toBeInTheDocument();    expect(screen.getByText(/85/)).toBeInTheDocument();
    expect(screen.getByText(/90/)).toBeInTheDocument();
    expect(screen.getByText(/\+5/)).toBeInTheDocument();
    expect(whatIf).toHaveBeenCalledWith("abc", "linux");
  });

  it("keeps the button disabled until a skill is chosen", () => {
    render(<WhatIf analysisId="abc" gaps={gaps} />);

    expect(screen.getByRole("button", { name: /show the new score/i })).toBeDisabled();
  });

  it("explains that a skill the role does not ask for changes nothing", async () => {
    const user = userEvent.setup();
    vi.mocked(whatIf).mockResolvedValue({
      added_skill_id: "kubernetes",
      before: 85,
      after: 85,
      delta: 0,
    } as WhatIfResult);
    render(<WhatIf analysisId="abc" gaps={gaps} />);

    await user.selectOptions(screen.getByLabelText(/what if i add/i), "linux");
    await user.click(screen.getByRole("button", { name: /show the new score/i }));

    expect(await screen.findByText(/changes nothing/i)).toBeInTheDocument();
  });

  it("shows a plain message when the request fails", async () => {
    const user = userEvent.setup();
    vi.mocked(whatIf).mockRejectedValue(new Error("boom"));
    render(<WhatIf analysisId="abc" gaps={gaps} />);

    await user.selectOptions(screen.getByLabelText(/what if i add/i), "linux");
    await user.click(screen.getByRole("button", { name: /show the new score/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not|couldn/i);
  });

  it("is not shown when there are no gaps to try", () => {
    const { container } = render(<WhatIf analysisId="abc" gaps={[]} />);

    expect(container).toBeEmptyDOMElement();
  });
});

describe("ResultsTabs", () => {
  const analysis = {
    ...sampleAnalysis,
    roadmap: [{ skill_id: "sql", name: "SQL", weight: 0.15, required: true }],
    tips: [{ code: "too_short", message: "This resume is only 40 words." }],
  } as AnalysisCreated;

  it("opens on the roadmap and switches to the resume tips", async () => {
    const user = userEvent.setup();
    render(<ResultsTabs analysis={analysis} />);

    expect(screen.getByRole("tab", { name: /roadmap/i })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText("SQL")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /resume tips/i }));

    expect(screen.getByRole("tab", { name: /resume tips/i })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(screen.getByText("This resume is only 40 words.")).toBeInTheDocument();
  });

  it("moves between the tabs with the arrow keys", async () => {
    const user = userEvent.setup();
    render(<ResultsTabs analysis={analysis} />);

    await user.click(screen.getByRole("tab", { name: /roadmap/i }));
    await user.keyboard("{ArrowRight}");

    expect(screen.getByRole("tab", { name: /resume tips/i })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });
});

describe("RoleCompare", () => {
  const pdf = new File(["%PDF-1.4"], "resume.pdf", { type: "application/pdf" });

  it("asks the API which roles fit and lists them best first", async () => {
    const user = userEvent.setup();
    vi.mocked(rankRoles).mockResolvedValue([
      { job_id: "junior-backend-engineer", title: "Junior Backend Engineer", score: 85 },
      { job_id: "data-analyst", title: "Data Analyst", score: 50 },
    ]);
    render(<RoleCompare file={pdf} />);

    await user.click(screen.getByRole("button", { name: /compare with every role/i }));

    expect(await screen.findByText("Junior Backend Engineer")).toBeInTheDocument();
    expect(screen.getByText("Data Analyst")).toBeInTheDocument();
    expect(rankRoles).toHaveBeenCalledWith(pdf);
  });

  it("does nothing until the button is pressed", () => {
    render(<RoleCompare file={pdf} />);

    expect(screen.queryByText("Junior Backend Engineer")).not.toBeInTheDocument();
    expect(rankRoles).not.toHaveBeenCalled();
  });

  it("explains a failed request", async () => {
    const user = userEvent.setup();
    vi.mocked(rankRoles).mockRejectedValue(new Error("boom"));
    render(<RoleCompare file={pdf} />);

    await user.click(screen.getByRole("button", { name: /compare with every role/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(/could not|couldn/i);
  });
});

describe("ResultsView", () => {
  it("offers the result as a PDF to send to a mentor", () => {
    render(<ResultsView analysis={sampleAnalysis} />);

    const link = screen.getByRole("link", { name: /download pdf/i });
    expect(link).toHaveAttribute("href", analysisPdfUrl(sampleAnalysis.id));
    expect(link).toHaveAttribute("download");
  });
});

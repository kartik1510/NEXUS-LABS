import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { DisclaimerStrip } from "@/components/DisclaimerStrip";
import { EvidenceSnippet } from "@/components/EvidenceSnippet";
import { FormulaPanel } from "@/components/FormulaPanel";
import { GapList } from "@/components/GapList";
import { ResourceCard } from "@/components/ResourceCard";
import { ScoreGauge } from "@/components/ScoreGauge";
import { SkillBoard } from "@/components/SkillBoard";
import { SkillCard } from "@/components/SkillCard";

import { hybridAnalysis, sampleAnalysis, uncertainSkill } from "./fixtures";

const [python, , linux] = sampleAnalysis.skills;

describe("ScoreGauge", () => {
  it("calls the number coverage, never a probability", () => {
    const { container } = render(<ScoreGauge label="Coverage" value={85} />);

    expect(screen.getByRole("img", { name: /coverage 85 percent/i })).toBeInTheDocument();
    expect(container).toHaveTextContent(/coverage/i);
    expect(container.textContent).not.toMatch(/probab|chance|likel/i);
  });

  it("labels an estimate as an estimate", () => {
    render(<ScoreGauge label="Potential coverage" value={72} estimate />);

    expect(screen.getByText(/estimate/i)).toBeInTheDocument();
  });

  it("clamps out-of-range values so the ring never overdraws", () => {
    render(<ScoreGauge label="Coverage" value={140} />);

    expect(screen.getByRole("img", { name: /coverage 100 percent/i })).toBeInTheDocument();
  });
});

describe("DisclaimerStrip", () => {
  it("states both disclaimers every time", () => {
    render(<DisclaimerStrip />);

    expect(screen.getByText("A missing keyword does not prove a missing skill.")).toBeInTheDocument();
    expect(screen.getByText("A present keyword does not prove proficiency.")).toBeInTheDocument();
  });
});

describe("EvidenceSnippet", () => {
  it("highlights exactly the matched span", () => {
    const { container } = render(
      <EvidenceSnippet snippet="Built APIs in Python daily" start={14} end={20} />,
    );

    expect(container.querySelector("mark")).toHaveTextContent(/^Python$/);
    expect(container).toHaveTextContent("Built APIs in Python daily");
  });

  it.each([
    [-1, 4],
    [10, 5],
    [3, 99],
    [4, 4],
  ])("shows the plain sentence without a highlight for bad offsets (%i, %i)", (start, end) => {
    const { container } = render(<EvidenceSnippet snippet="Short text" start={start} end={end} />);

    expect(container.querySelector("mark")).toBeNull();
    expect(container).toHaveTextContent("Short text");
  });

  it("renders resume text as text, never as markup", () => {
    const { container } = render(
      <EvidenceSnippet snippet={'<img src=x onerror="alert(1)"> Python'} start={30} end={36} />,
    );

    expect(container.querySelector("img")).toBeNull();
    expect(container).toHaveTextContent('<img src=x onerror="alert(1)"> Python');
  });
});

describe("SkillCard", () => {
  it("shows a matched skill with its weight, status and highlighted evidence", () => {
    const { container } = render(<SkillCard skill={python} />);

    expect(screen.getByRole("heading", { name: "Python" })).toBeInTheDocument();
    expect(screen.getByText(/25%/)).toBeInTheDocument();
    expect(screen.getByText("Matched")).toBeInTheDocument();
    expect(container.querySelector("mark")).toHaveTextContent(/^Python$/);
  });

  it("explains a missing skill instead of implying it is absent", () => {
    const { container } = render(<SkillCard skill={linux} />);

    expect(screen.getByRole("heading", { name: "Linux" })).toBeInTheDocument();
    expect(screen.getByText("Potentially missing")).toBeInTheDocument();
    expect(container.querySelector("mark")).toBeNull();
    expect(container).toHaveTextContent(/no keyword found/i);
  });

  it("shows the closest sentence and similarity for an uncertain skill", () => {
    const { container } = render(<SkillCard skill={uncertainSkill} />);

    expect(screen.getByText("Uncertain")).toBeInTheDocument();
    expect(container).toHaveTextContent("Packaged the service so it runs the same on every laptop.");
    expect(container).toHaveTextContent(/similarity 0\.81/i);
    expect(container.querySelector("mark")).toBeNull();
  });
});

describe("SkillBoard", () => {
  it("groups skills into Matched, Uncertain and Potentially missing", () => {
    render(<SkillBoard skills={hybridAnalysis.skills} matcherMode="hybrid" />);

    const matched = screen.getByRole("region", { name: /^matched/i });
    const uncertain = screen.getByRole("region", { name: /^uncertain/i });
    const missing = screen.getByRole("region", { name: /^potentially missing/i });
    expect(within(matched).getByRole("heading", { name: "Python" })).toBeInTheDocument();
    expect(within(matched).getByRole("heading", { name: "SQL" })).toBeInTheDocument();
    expect(within(uncertain).getByRole("heading", { name: "Docker" })).toBeInTheDocument();
    expect(within(missing).getByRole("heading", { name: "Linux" })).toBeInTheDocument();
    expect(within(missing).getByRole("heading", { name: "CI/CD" })).toBeInTheDocument();
  });

  it("shows the count of skills in each column", () => {
    render(<SkillBoard skills={sampleAnalysis.skills} matcherMode="keyword" />);

    expect(screen.getByRole("region", { name: /^matched.*2/i })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: /^potentially missing.*2/i })).toBeInTheDocument();
  });

  it("explains why the Uncertain column is empty in keyword mode", () => {
    render(<SkillBoard skills={sampleAnalysis.skills} matcherMode="keyword" />);

    const uncertain = screen.getByRole("region", { name: /^uncertain/i });
    expect(uncertain).toHaveTextContent(/semantic matching is off/i);
  });

  it("says so when hybrid mode found nothing uncertain", () => {
    render(<SkillBoard skills={sampleAnalysis.skills} matcherMode="hybrid" />);

    expect(screen.getByRole("region", { name: /^uncertain/i })).toHaveTextContent(
      /no uncertain skills/i,
    );
  });
});

describe("GapList", () => {
  const gaps = [
    { skill_id: "linux", name: "Linux", weight: 0.05 },
    { skill_id: "git", name: "Git", weight: 0.1 },
    { skill_id: "docker", name: "Docker", weight: 0.08 },
  ];

  it("puts the biggest gap first", () => {
    render(<GapList gaps={gaps} />);

    const names = screen.getAllByRole("listitem").map((li) => li.textContent ?? "");
    expect(names[0]).toContain("Git");
    expect(names[1]).toContain("Docker");
    expect(names[2]).toContain("Linux");
    expect(names[0]).toContain("10%");
  });

  it("does not reorder the caller's array", () => {
    const input = [...gaps];
    render(<GapList gaps={input} />);

    expect(input.map((g) => g.skill_id)).toEqual(["linux", "git", "docker"]);
  });

  it("congratulates instead of showing an empty list", () => {
    render(<GapList gaps={[]} />);

    expect(screen.queryAllByRole("listitem")).toHaveLength(0);
    expect(screen.getByText(/no gaps/i)).toBeInTheDocument();
  });
});

describe("ResourceCard", () => {
  const [resource] = sampleAnalysis.resources;

  it("links out safely and shows where the link goes", () => {
    render(<ResourceCard resource={resource} skillNames={{ linux: "Linux" }} />);

    const link = screen.getByRole("link", { name: /linux command line/i });
    expect(link).toHaveAttribute("href", resource.url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toMatch(/noopener/);
    expect(link.getAttribute("rel")).toMatch(/noreferrer/);
    expect(screen.getByText("ubuntu.com")).toBeInTheDocument();
  });

  it("shows the type, level and the gap skills it covers", () => {
    const { container } = render(
      <ResourceCard resource={resource} skillNames={{ linux: "Linux" }} />,
    );

    expect(container).toHaveTextContent(/course/i);
    expect(container).toHaveTextContent(/beginner/i);
    expect(container).toHaveTextContent("Linux");
    expect(container).toHaveTextContent(/5%/);
  });
});

describe("FormulaPanel", () => {
  it("is collapsed by default and opens on demand", async () => {
    const user = userEvent.setup();
    render(<FormulaPanel analysis={sampleAnalysis} />);
    const toggle = screen.getByRole("button", { name: /how is coverage calculated/i });

    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByTestId("formula-body")).not.toBeVisible();

    await user.click(toggle);

    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByTestId("formula-body")).toBeVisible();
  });

  it("shows the formula with this result's own numbers", async () => {
    const user = userEvent.setup();
    render(<FormulaPanel analysis={sampleAnalysis} />);
    await user.click(screen.getByRole("button", { name: /how is coverage calculated/i }));

    const body = screen.getByTestId("formula-body");
    expect(body).toHaveTextContent(/100/);
    expect(body).toHaveTextContent("0.40"); // matched weight: python 0.25 + sql 0.15
    expect(body).toHaveTextContent("0.50"); // total weight of the skills in the fixture
    expect(body).toHaveTextContent("80");
  });

  it("says so when the gauge rounds the number it shows", async () => {
    const user = userEvent.setup();
    const [first, second] = sampleAnalysis.skills;
    const analysis = {
      ...sampleAnalysis,
      skills: [
        { ...first, weight: 0.3, status: "matched" as const },
        { ...second, weight: 0.4, status: "potentially_missing" as const, evidence: null },
      ],
    };
    render(<FormulaPanel analysis={analysis} />);
    await user.click(screen.getByRole("button", { name: /how is coverage calculated/i }));

    // 100 x 0.30 / 0.70 = 42.857..., which the gauge shows as 43%.
    expect(screen.getByTestId("formula-body")).toHaveTextContent("= 42.9, shown as 43%");
  });

  it("adds no rounding note when the number is whole", async () => {
    const user = userEvent.setup();
    render(<FormulaPanel analysis={sampleAnalysis} />);
    await user.click(screen.getByRole("button", { name: /how is coverage calculated/i }));

    expect(screen.getByTestId("formula-body")).not.toHaveTextContent("shown as");
  });
});

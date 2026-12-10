import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { GapList } from "@/components/GapList";
import { Roadmap } from "@/components/Roadmap";

// "Nothing missing" includes skills the AI only found a close sentence for, so the page must not
// say each one has a keyword.
describe("when nothing is missing", () => {
  it("says so in the gap list without claiming every skill has a keyword", () => {
    render(<GapList gaps={[]} />);

    expect(screen.getByText(/a keyword or a close sentence in your resume/)).toBeInTheDocument();
  });

  it("says so in the roadmap without claiming every skill has a keyword", () => {
    render(<Roadmap steps={[]} />);

    expect(screen.getByText(/a keyword or a close sentence in your resume/)).toBeInTheDocument();
  });
});

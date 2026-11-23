import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import Home from "@/app/page";

describe("Home page", () => {
  it("leads with one headline and a clear call to action", () => {
    render(<Home />);

    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    const cta = screen.getByRole("link", { name: /analyze my resume/i });
    expect(cta).toHaveAttribute("href", "/analyze");
  });

  it("explains how it works as a sequence of three steps", () => {
    render(<Home />);

    const steps = screen.getByRole("list", { name: /how it works/i });
    expect(within(steps).getAllByRole("listitem")).toHaveLength(3);
  });

  it("states its alignment with SDG 8 and SDG 9", () => {
    const { container } = render(<Home />);

    expect(container).toHaveTextContent(/SDG 8/);
    expect(container).toHaveTextContent(/SDG 9/);
  });

  it("is honest about what it cannot tell you", () => {
    render(<Home />);

    const note = screen.getByRole("note", { name: /what this cannot tell you/i });
    expect(note).toHaveTextContent(/keyword/i);
    expect(note).toHaveTextContent(/proficiency|hiring/i);
  });

  it("shows an example of an evidence-backed skill", () => {
    const { container } = render(<Home />);

    expect(container.querySelector("mark")).not.toBeNull();
  });
});

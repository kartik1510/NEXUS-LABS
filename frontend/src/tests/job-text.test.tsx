import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { JobTextArea, MAX_JOB_TEXT, MIN_JOB_TEXT } from "@/components/JobTextArea";

function Harness({ initial = "" }: { initial?: string }) {
  const [value, setValue] = useState(initial);
  return <JobTextArea value={value} onChange={setValue} />;
}

describe("JobTextArea", () => {
  it("is a labelled text area that explains what happens to the text", () => {
    render(<Harness />);

    expect(screen.getByLabelText("Job description")).toBeInstanceOf(HTMLTextAreaElement);
    expect(screen.getByText(/weigh them equally/i)).toBeInTheDocument();
  });

  it("passes typed text up and shows a running count", async () => {
    const user = userEvent.setup();
    render(<Harness />);

    await user.type(screen.getByLabelText("Job description"), "Python and SQL");

    expect(screen.getByLabelText("Job description")).toHaveValue("Python and SQL");
    expect(screen.getByText(`14 / ${MAX_JOB_TEXT}`)).toBeInTheDocument();
  });

  it("asks for a little more text until there is enough to read", () => {
    const { rerender } = render(<JobTextArea value="Python" onChange={() => {}} />);
    expect(screen.getByText(new RegExp(`at least ${MIN_JOB_TEXT} characters`, "i"))).toBeInTheDocument();

    rerender(<JobTextArea value={"x".repeat(MIN_JOB_TEXT)} onChange={() => {}} />);
    expect(screen.queryByText(new RegExp(`at least ${MIN_JOB_TEXT} characters`, "i"))).not.toBeInTheDocument();
  });

  it("stops accepting text at the server's limit", () => {
    render(<Harness />);

    expect(screen.getByLabelText("Job description")).toHaveAttribute("maxlength", String(MAX_JOB_TEXT));
  });
});

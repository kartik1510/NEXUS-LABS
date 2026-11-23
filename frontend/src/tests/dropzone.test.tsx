import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { Dropzone } from "@/components/Dropzone";

const MB = 1024 * 1024;

function fileOf(name: string, type: string, size = 1024): File {
  const file = new File(["x"], name, { type });
  Object.defineProperty(file, "size", { value: size });
  return file;
}

function setup(file: File | null = null) {
  const handlers = { onFile: vi.fn(), onClear: vi.fn(), onError: vi.fn() };
  render(<Dropzone file={file} {...handlers} />);
  const zone = screen.getByRole("button", { name: /choose a (different )?file/i });
  return { ...handlers, zone, user: userEvent.setup({ applyAccept: false }) };
}

function drop(zone: HTMLElement, file: File) {
  fireEvent.drop(zone, { dataTransfer: { files: [file] } });
}

describe("Dropzone", () => {
  it("accepts a 1 MB PDF chosen through the file picker", async () => {
    const { onFile, onError, user } = setup();
    const pdf = fileOf("cv.pdf", "application/pdf", 1 * MB);

    await user.upload(screen.getByLabelText(/resume file/i), pdf);

    expect(onFile).toHaveBeenCalledWith(pdf);
    expect(onError).not.toHaveBeenCalled();
  });

  it("accepts a dropped DOCX even when the browser reports no MIME type", () => {
    const { onFile, onError, zone } = setup();
    const docx = fileOf("cv.DOCX", "");

    drop(zone, docx);

    expect(onFile).toHaveBeenCalledWith(docx);
    expect(onError).not.toHaveBeenCalled();
  });

  it("rejects a file over 10 MB before upload", () => {
    const { onFile, onError, zone } = setup();

    drop(zone, fileOf("big.pdf", "application/pdf", 10 * MB + 1));

    expect(onError).toHaveBeenCalledWith("file_too_large");
    expect(onFile).not.toHaveBeenCalled();
  });

  it("accepts a file of exactly 10 MB", () => {
    const { onFile, zone } = setup();

    drop(zone, fileOf("edge.pdf", "application/pdf", 10 * MB));

    expect(onFile).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["photo.png", "image/png"],
    ["notes.txt", "text/plain"],
    ["resume.pdf.exe", "application/octet-stream"],
    ["resume.pdf", "image/png"],
  ])("rejects %s (%s) as an unsupported format", (name, type) => {
    const { onFile, onError, zone } = setup();

    drop(zone, fileOf(name, type));

    expect(onError).toHaveBeenCalledWith("unsupported_format");
    expect(onFile).not.toHaveBeenCalled();
  });

  it("uses only the first file when several are dropped", () => {
    const { onFile, zone } = setup();
    const first = fileOf("a.pdf", "application/pdf");

    fireEvent.drop(zone, { dataTransfer: { files: [first, fileOf("b.pdf", "application/pdf")] } });

    expect(onFile).toHaveBeenCalledTimes(1);
    expect(onFile).toHaveBeenCalledWith(first);
  });

  it.each(["{Enter}", " "])("opens the file picker from the keyboard (%j)", async (key) => {
    const click = vi.spyOn(HTMLInputElement.prototype, "click").mockImplementation(() => {});
    const { zone, user } = setup();

    zone.focus();
    await user.keyboard(key);

    expect(click).toHaveBeenCalledTimes(1);
  });

  it("is reachable by keyboard and describes its limits", () => {
    const { zone } = setup();

    expect(zone).toHaveAttribute("tabindex", "0");
    expect(zone).toHaveTextContent(/PDF or Word/i);
    expect(zone).toHaveTextContent(/10 MB/);
  });

  it("shows the chosen file and lets the user remove it", async () => {
    const { onClear, user } = setup(fileOf("my-resume.pdf", "application/pdf", 2 * MB));

    expect(screen.getByText("my-resume.pdf")).toBeInTheDocument();
    expect(screen.getByText(/2(\.0)? MB/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /remove/i }));

    expect(onClear).toHaveBeenCalledTimes(1);
  });
});

describe("Dropzone accessible name", () => {
  it("is exactly what the user can see (WCAG label in name), not a different phrase", () => {
    const { zone } = setup();

    // Voice-control users say the visible words, so the name must contain them.
    expect(zone).toHaveAccessibleName(/^Drop your resume here, or choose a file/);
    expect(zone).not.toHaveAttribute("aria-label");
  });

  it("keeps matching its visible text once a file has been chosen", () => {
    const { zone } = setup(fileOf("cv.pdf", "application/pdf"));

    expect(zone).toHaveAccessibleName(/^Choose a different file/);
  });
});

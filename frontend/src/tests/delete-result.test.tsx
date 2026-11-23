import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DeleteResult } from "@/components/DeleteResult";
import { ApiRequestError, deleteAnalysis } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return { ...actual, deleteAnalysis: vi.fn() };
});

async function confirmDelete(onDeleted: () => void) {
  const user = userEvent.setup();
  render(<DeleteResult analysisId="abc" onDeleted={onDeleted} />);
  await user.click(screen.getByRole("button", { name: "Delete this result" }));
  await user.click(screen.getByRole("button", { name: "Yes, delete it" }));
}

describe("DeleteResult", () => {
  beforeEach(() => {
    vi.mocked(deleteAnalysis).mockReset();
  });

  it("reports the result as deleted once the server confirms", async () => {
    vi.mocked(deleteAnalysis).mockResolvedValue(undefined);
    const onDeleted = vi.fn();

    await confirmDelete(onDeleted);

    expect(onDeleted).toHaveBeenCalledTimes(1);
  });

  it("treats a result that is already gone as deleted", async () => {
    // Deleted in another tab, expired and cleaned up, or deleted by an earlier click whose
    // answer got lost: the person wanted it gone, and it is.
    vi.mocked(deleteAnalysis).mockRejectedValue(new ApiRequestError("not_found", 404));
    const onDeleted = vi.fn();

    await confirmDelete(onDeleted);

    expect(onDeleted).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("keeps the prompt and explains when the delete really failed", async () => {
    vi.mocked(deleteAnalysis).mockRejectedValue(new ApiRequestError("internal_error", 500));
    const onDeleted = vi.fn();

    await confirmDelete(onDeleted);

    expect(onDeleted).not.toHaveBeenCalled();
    expect(await screen.findByRole("alert")).toHaveTextContent(/went wrong/i);
  });
});

import type { Tip } from "@/lib/api";

/**
 * Rule-based tips about the resume itself. They need the resume text, which is never stored, so
 * they are only there on the result that was just created: `tips` is undefined after a reload.
 */
export function ResumeTips({ tips }: { tips: Tip[] | undefined }) {
  if (tips === undefined) {
    return (
      <p className="m-0 text-ink-soft">
        Resume tips are only available right after you upload a resume, because the text is never stored.
      </p>
    );
  }
  if (tips.length === 0) {
    return <p className="m-0">Nothing to flag: this resume is well organised.</p>;
  }
  return (
    <ul className="m-0 list-none divide-y divide-rule border-y border-rule p-0">
      {tips.map((tip) => (
        <li key={tip.code} className="py-3">
          {tip.message}
        </li>
      ))}
    </ul>
  );
}

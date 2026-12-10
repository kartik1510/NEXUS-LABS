/** Said plainly on the Home page, and repeated per result by DisclaimerStrip. */
export function LimitationsNote() {
  return (
    <aside role="note" aria-labelledby="limits-heading" className="border-l-4 border-dashed border-uncertain bg-uncertain-wash p-6">
      <h2 id="limits-heading" className="m-0 font-document text-2xl">
        What this cannot tell you
      </h2>
      <p className="m-0 mt-3 max-w-prose">
        The score counts keywords. An AI model also looks for skills you describe in other words and marks them
        uncertain, but that is an estimate and it can still miss some. The score can also count a keyword that sits in a
        hobby line. A present keyword does not show how well you know a skill, so the score does not measure proficiency,
        and it says nothing about hiring decisions.
      </p>
    </aside>
  );
}

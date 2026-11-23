/** Shown on every result: what a keyword match can and cannot tell you. */
export function DisclaimerStrip() {
  return (
    <div className="border-y border-rule py-4">
      <ul className="m-0 grid list-none gap-1 p-0 text-sm sm:grid-cols-2 sm:gap-6">
        <li>A missing keyword does not prove a missing skill.</li>
        <li>A present keyword does not prove proficiency.</li>
      </ul>
    </div>
  );
}

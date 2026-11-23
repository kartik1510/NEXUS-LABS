const STEPS = [
  {
    title: "Upload your resume",
    body: "A PDF or Word file, up to 10 MB. It is read on this machine and the file itself is never stored.",
  },
  {
    title: "Choose a role",
    body: "Each role lists the skills it asks for and how much each one counts toward the score.",
  },
  {
    title: "Read the evidence",
    body: "Every skill shows the sentence it was found in. Skills with no keyword come with free resources.",
  },
];

/** A real sequence, so it is numbered. */
export function HowItWorks() {
  return (
    <section aria-labelledby="how-heading" className="border-t border-rule py-12">
      <h2 id="how-heading" className="m-0 mb-8 font-document text-3xl">
        How it works
      </h2>
      <ol role="list" aria-label="How it works" className="m-0 grid list-none gap-8 p-0 md:grid-cols-3">
        {STEPS.map((step, index) => (
          <li key={step.title} className="grid grid-cols-[auto_1fr] gap-4">
            <span aria-hidden="true" className="font-document text-5xl leading-none text-ink/30">
              {index + 1}
            </span>
            <div>
              <h3 className="m-0 text-lg font-semibold">{step.title}</h3>
              <p className="m-0 mt-1 text-ink-soft">{step.body}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

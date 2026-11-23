import Link from "next/link";

import { EvidenceSnippet } from "./EvidenceSnippet";

/**
 * The page opens with the product's one idea, shown rather than described: a resume sentence,
 * the word that earned the skill, and the weight that skill carries.
 */
export function Hero() {
  const matchedLine = "Built REST endpoints in Python and tested them with pytest.";
  const missingLine = "Packaged the app so it runs the same on any laptop.";
  const start = matchedLine.indexOf("Python");

  return (
    <section className="grid items-center gap-12 py-12 md:grid-cols-[1.1fr_1fr] md:py-20">
      <div>
        <h1 className="m-0 max-w-[16ch] font-document text-5xl font-medium leading-[1.05] tracking-tight md:text-6xl">
          See which skills your resume shows for the role you want
        </h1>
        <p className="mt-6 max-w-[52ch] text-lg text-ink-soft">
          Upload your resume and pick a role. You get a coverage score where every skill points to the sentence that
          earned it, plus free resources for the skills it could not find.
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3">
          <Link
            href="/analyze"
            className="inline-block rounded-sm bg-ink px-6 py-3 text-base font-semibold text-white hover:bg-ink-soft"
          >
            Analyze my resume
          </Link>
          <p className="m-0 text-sm text-ink-soft">No account needed. Your resume is read on this machine.</p>
        </div>
      </div>

      <figure className="m-0 grid gap-4" aria-label="Example of how skills are matched">
        <div className="border-l-4 border-solid border-matched bg-white p-5 shadow-[6px_6px_0_0_#c5d2dd]">
          <p className="m-0 font-document text-xl leading-snug">
            <EvidenceSnippet snippet={matchedLine} start={start} end={start + "Python".length} sweep />
          </p>
          <p className="m-0 mt-3 text-sm">
            <b className="font-semibold">Python is matched.</b> It carries 25% of the weight for a Junior Backend Engineer.
          </p>
        </div>
        <div className="ml-6 border-l-4 border-dotted border-missing bg-white p-5">
          <p className="m-0 font-document text-xl leading-snug">{missingLine}</p>
          <p className="m-0 mt-3 text-sm">
            <b className="font-semibold">Docker is potentially missing.</b> No keyword was found, so nothing is assumed
            either way.
          </p>
        </div>
      </figure>
    </section>
  );
}

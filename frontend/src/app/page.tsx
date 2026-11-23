import { Hero } from "@/components/Hero";
import { HowItWorks } from "@/components/HowItWorks";
import { LimitationsNote } from "@/components/LimitationsNote";

export default function Home() {
  return (
    <>
      <Hero />
      <HowItWorks />
      <section aria-labelledby="sdg-heading" className="border-t border-rule py-12">
        <h2 id="sdg-heading" className="m-0 mb-4 font-document text-3xl">
          Why it exists
        </h2>
        <p className="m-0 max-w-prose">
          SkillBridge supports SDG 8, decent work and economic growth, by helping students see what to learn to be ready
          for work. It supports SDG 9, industry, innovation and infrastructure, by being an open tool that runs locally
          and whose every result can be checked against the resume sentence behind it.
        </p>
      </section>
      <section className="pb-16">
        <LimitationsNote />
      </section>
    </>
  );
}

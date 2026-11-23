import type { Resource } from "@/lib/api";
import { formatWeight, hostnameOf } from "@/lib/format";

type Props = {
  resource: Resource;
  /** Skill id to display name, so the card can say what it helps with. */
  skillNames: Record<string, string>;
};

export function ResourceCard({ resource, skillNames }: Props) {
  const covered = resource.covered_skill_ids.map((id) => skillNames[id] ?? id);
  return (
    <article className="border-b border-rule py-4 first:pt-0 last:border-b-0">
      <h3 className="m-0 text-lg font-semibold leading-snug">
        <a
          href={resource.url}
          target="_blank"
          rel="noopener noreferrer"
          className="underline decoration-ink/40 underline-offset-4 hover:decoration-ink"
        >
          {resource.title}
        </a>
      </h3>
      <p className="m-0 mt-1 text-sm text-ink-soft">
        <span>{resource.type}</span>, <span>{resource.level}</span>, on <span>{hostnameOf(resource.url)}</span>
      </p>
      <p className="m-0 mt-2 text-sm">
        Helps with <strong className="font-semibold">{covered.join(", ")}</strong>, {formatWeight(resource.gap_weight)} of this role&apos;s weight.
      </p>
    </article>
  );
}

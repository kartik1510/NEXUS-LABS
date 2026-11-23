import { formatWeight } from "@/lib/format";

const SIZE = 320; // wide enough that the longest axis label ("Practices", "DevOps") is not clipped
const CENTRE = SIZE / 2;
const RADIUS = 92;
/** How far the axis labels sit from the centre. */
const LABEL_RADIUS = RADIUS + 18;

const LABELS: Record<string, string> = {
  language: "Language",
  framework: "Framework",
  data: "Data",
  devops: "DevOps",
  web: "Web",
  practices: "Practices",
};

function labelFor(category: string): string {
  return LABELS[category] ?? category.charAt(0).toUpperCase() + category.slice(1);
}

function pointAt(index: number, count: number, scale: number): [number, number] {
  const angle = ((-90 + (360 / count) * index) * Math.PI) / 180;
  const radius = RADIUS * scale;
  return [CENTRE + radius * Math.cos(angle), CENTRE + radius * Math.sin(angle)];
}

function polygonPoints(entries: [string, number][]): string {
  return entries
    .map(([, value], index) => {
      const [x, y] = pointAt(index, entries.length, Math.max(0, Math.min(1, value / 100)));
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
}

/**
 * The weighted coverage of each skill category, as a radar.
 *
 * Hand-drawn SVG: no chart library, like the rest of the app. With fewer than three categories
 * a radar would be a flat shape, so it falls back to plain bars.
 */
export function CategoryRadar({ coverage }: { coverage: Record<string, number> }) {
  const entries = Object.entries(coverage);
  if (entries.length === 0) return null;

  if (entries.length < 3) {
    return (
      <ul className="m-0 list-none divide-y divide-rule border-y border-rule p-0">
        {entries.map(([category, value]) => (
          <li key={category} className="flex items-baseline justify-between gap-4 py-2">
            <span className="font-semibold">{labelFor(category)}</span>
            <span className="text-sm text-ink-soft">{formatWeight(value / 100)}</span>
          </li>
        ))}
      </ul>
    );
  }

  return (
    <div className="grid gap-4">
      <svg
        role="img"
        aria-label="Coverage by category"
        viewBox={`0 0 ${SIZE} ${SIZE}`}
        className="mx-auto h-auto w-full max-w-xs"
      >
        <polygon
          points={polygonPoints(entries.map(([name]) => [name, 100]))}
          className="fill-none stroke-rule"
          strokeWidth={1}
        />
        {entries.map(([category], index) => {
          const [x, y] = pointAt(index, entries.length, 1);
          return (
            <line
              key={category}
              x1={CENTRE}
              y1={CENTRE}
              x2={x}
              y2={y}
              className="stroke-rule"
              strokeWidth={1}
            />
          );
        })}
        {entries.map(([category], index) => {
          const angle = ((-90 + (360 / entries.length) * index) * Math.PI) / 180;
          const x = CENTRE + LABEL_RADIUS * Math.cos(angle);
          const y = CENTRE + LABEL_RADIUS * Math.sin(angle);
          const anchor = Math.abs(x - CENTRE) < 4 ? "middle" : x > CENTRE ? "start" : "end";
          return (
            <text
              key={category}
              x={x}
              y={y}
              textAnchor={anchor}
              dominantBaseline="middle"
              className="fill-ink-soft text-[11px]"
            >
              {labelFor(category)}
            </text>
          );
        })}
        <polygon
          data-series
          points={polygonPoints(entries)}
          className="fill-matched/20 stroke-matched"
          strokeWidth={2}
        />
      </svg>
      <dl className="m-0 grid gap-1">
        {entries.map(([category, value]) => (
          <div key={category} className="flex items-baseline justify-between gap-4">
            <dt className="font-semibold">{labelFor(category)}</dt>
            <dd className="m-0 text-sm text-ink-soft">{formatWeight(value / 100)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

import { clampPercent } from "@/lib/format";

type Props = {
  label: string;
  value: number;
  /** Marks a number that is a guess rather than a count (the hybrid "potential" score). */
  estimate?: boolean;
};

const RADIUS = 52;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export function ScoreGauge({ label, value, estimate = false }: Props) {
  const percent = clampPercent(value);
  return (
    <figure className="m-0 inline-flex flex-col items-start">
      <div className="relative h-36 w-36">
        <svg viewBox="0 0 120 120" role="img" aria-label={`${label} ${percent} percent`} className="h-full w-full -rotate-90">
          <circle cx="60" cy="60" r={RADIUS} fill="none" stroke="#d3dfe9" strokeWidth="9" />
          <circle
            cx="60"
            cy="60"
            r={RADIUS}
            fill="none"
            stroke={estimate ? "#9a5b00" : "#0f766e"}
            strokeWidth="9"
            strokeLinecap="butt"
            strokeDasharray={`${(CIRCUMFERENCE * percent) / 100} ${CIRCUMFERENCE}`}
            strokeDashoffset={0}
          />
        </svg>
        <div aria-hidden="true" className="absolute inset-0 flex items-center justify-center font-document text-4xl font-medium">
          {percent}
          <span className="text-xl">%</span>
        </div>
      </div>
      <figcaption className="mt-2 font-semibold">
        {label}
        {estimate ? <span className="ml-2 rounded-sm bg-uncertain-wash px-1.5 py-0.5 text-sm font-semibold text-uncertain">estimate</span> : null}
      </figcaption>
    </figure>
  );
}

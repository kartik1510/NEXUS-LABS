/** A resume sentence with the matched words highlighted. Always rendered as text, never markup. */

type Props = {
  snippet: string;
  /** Character offsets of the match within `snippet`. */
  start: number;
  end: number;
  /** Play the highlighter sweep once (Home page example only). */
  sweep?: boolean;
};

function isValidSpan(snippet: string, start: number, end: number): boolean {
  return Number.isInteger(start) && Number.isInteger(end) && start >= 0 && start < end && end <= snippet.length;
}

export function EvidenceSnippet({ snippet, start, end, sweep = false }: Props) {
  if (!isValidSpan(snippet, start, end)) return <span>{snippet}</span>;
  return (
    <span>
      {snippet.slice(0, start)}
      <mark className={sweep ? "highlight highlight-sweep" : "highlight"}>{snippet.slice(start, end)}</mark>
      {snippet.slice(end)}
    </span>
  );
}

import type { Result, SimilarDocument, Source } from "@/lib/types";

const SOURCE_NAMES: Record<Source, string> = { arxiv: "arXiv", reddit: "Reddit" };

function similarityLabel(score: number) {
  if (score >= 0.65) return { text: "Very high", className: "badge-success" };
  if (score >= 0.5) return { text: "High", className: "badge-info" };
  return { text: "Medium", className: "badge-secondary" };
}

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { dateStyle: "medium", timeZone: "UTC" });

function SourceBadge({ source }: { source: Source }) {
  return <span className={`source source-${source}`}>{SOURCE_NAMES[source]}</span>;
}

function SimilarCard({ document }: { document: SimilarDocument }) {
  const label = similarityLabel(document.score);
  return (
    <li>
      <a className="card" href={document.url} target="_blank" rel="noreferrer">
        <SourceBadge source={document.source} />
        <span className="card-title">{document.title}</span>
        <span className="muted">
          Similarity <span className={`badge ${label.className}`}>{label.text}</span>
        </span>
      </a>
    </li>
  );
}

export function Results({ results }: { results: Result[] }) {
  return (
    <div className="accordion">
      {results.map((result, index) => (
        <details key={result.id} name="results" open={index === 0}>
          <summary>
            <SourceBadge source={result.source} />
            <span className="result-title">{result.title}</span>
            <span className="muted result-date">{formatDate(result.published_at)}</span>
          </summary>
          <article>
            {result.text && <p className="result-text">{result.text}</p>}
            <p className="muted">
              {result.author && <>By {result.author} · </>}
              Relevance {Math.round(result.score * 100)}% ·{" "}
              <a href={result.url} target="_blank" rel="noreferrer">
                Article link
              </a>
            </p>
            <h3>Similar content</h3>
            {result.similar.length > 0 ? (
              <ul className="cards">
                {result.similar.map((document) => (
                  <SimilarCard key={document.id} document={document} />
                ))}
              </ul>
            ) : (
              <p className="muted">No similar content</p>
            )}
          </article>
        </details>
      ))}
    </div>
  );
}

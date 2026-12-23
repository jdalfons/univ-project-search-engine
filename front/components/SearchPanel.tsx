"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";

import type { Subject } from "@/lib/types";

type Props = {
  q: string;
  subject: string | null;
  subjects: Subject[];
  maxLength: number;
  chart: React.ReactNode;
  children: React.ReactNode;
};

/** Holds the controls. The search itself lives in the URL and is rendered by the server. */
export function SearchPanel({ q, subject, subjects, maxLength, chart, children }: Props) {
  const router = useRouter();
  const [isPending, startTransition] = useTransition();
  const [text, setText] = useState(q);

  // Follow the URL when it changes from outside the input (back and forward buttons).
  const [previousQ, setPreviousQ] = useState(q);
  if (q !== previousQ) {
    setPreviousQ(q);
    setText(q);
  }

  // On the very first start the API is still indexing: refresh until everything is there.
  const isIndexing = subjects.length === 0 || subjects.some((s) => s.documents === 0);
  useEffect(() => {
    if (!isIndexing) return;
    const timer = setInterval(() => router.refresh(), 3000);
    return () => clearInterval(timer);
  }, [isIndexing, router]);

  function navigate(nextSubject: string | null) {
    const params = new URLSearchParams();
    if (text.trim()) params.set("q", text.trim());
    if (nextSubject) params.set("subject", nextSubject);
    startTransition(() => router.push(`/?${params}`, { scroll: false }));
  }

  const total = subjects.reduce((sum, s) => sum + s.documents, 0);
  const options = [{ slug: null, name: "All subjects", documents: total }, ...subjects];

  return (
    <>
      <div className="panel">
        <section aria-labelledby="subject-title">
          <h2 id="subject-title">Subject</h2>
          <ul className="subjects">
            {options.map((option) => (
              <li key={option.slug ?? "all"}>
                <button
                  type="button"
                  aria-pressed={option.slug === subject}
                  onClick={() => navigate(option.slug)}
                >
                  {option.name}
                  <span className="count">{option.documents}</span>
                </button>
              </li>
            ))}
          </ul>
          {isIndexing && (
            <p className="muted" role="status">
              Indexing documents, more will appear shortly…
            </p>
          )}
        </section>

        <form
          role="search"
          onSubmit={(event) => {
            event.preventDefault();
            navigate(subject);
          }}
        >
          <h2>
            <label htmlFor="q">Keywords</label>
          </h2>
          <input
            id="q"
            name="q"
            type="search"
            required
            autoComplete="off"
            maxLength={maxLength}
            placeholder="Enter keywords"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <p className="muted">
            Search by meaning, for example “predicting the future from past data”
          </p>
          <button type="submit" className="primary" disabled={isPending}>
            {isPending && <span className="spinner" aria-hidden />}
            {isPending ? "Searching…" : "Submit"}
          </button>
        </form>

        <section className="chart" aria-label="Evolution of word usage">
          {chart}
        </section>
      </div>
      <section aria-busy={isPending} className="results">
        {children}
      </section>
    </>
  );
}

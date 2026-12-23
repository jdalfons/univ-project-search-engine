import { Alert } from "@/components/Alert";
import { Results } from "@/components/Results";
import { SearchPanel } from "@/components/SearchPanel";
import { TrendChart } from "@/components/TrendChart";
import { getSubjects, search } from "@/lib/api";

const MAX_QUERY_LENGTH = 200;

type Props = {
  searchParams: Promise<{ q?: string | string[]; subject?: string | string[] }>;
};

const first = (value?: string | string[]) => (Array.isArray(value) ? value[0] : value) ?? "";

export default async function Page({ searchParams }: Props) {
  const params = await searchParams;
  const q = first(params.q).trim().slice(0, MAX_QUERY_LENGTH);
  const subjects = await getSubjects();
  const subject = subjects?.find((s) => s.slug === first(params.subject))?.slug ?? null;
  const response = q ? await search(q, subject) : null;

  return (
    <main>
      <h1>Search engine</h1>
      <SearchPanel
        q={q}
        subject={subject}
        subjects={subjects ?? []}
        maxLength={MAX_QUERY_LENGTH}
        chart={<TrendChart key={`${q}|${subject}`} trend={response?.trend ?? null} />}
      >
        <h2>Search results</h2>
        {!q ? (
          <Alert kind="info">Pick a subject and enter a keyword</Alert>
        ) : !response ? (
          <Alert kind="danger">The search service is not available, please try again</Alert>
        ) : response.results.length === 0 ? (
          <Alert kind="warning">No data found for this subject and keyword combination</Alert>
        ) : (
          <Results key={`${q}|${subject}`} results={response.results} />
        )}
      </SearchPanel>
    </main>
  );
}

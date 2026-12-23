export type Source = "arxiv" | "reddit";

export type Subject = {
  slug: string;
  name: string;
  documents: number;
  updated_at: string | null;
};

export type SimilarDocument = {
  id: number;
  source: Source;
  url: string;
  title: string;
  score: number;
};

export type Result = SimilarDocument & {
  text: string;
  author: string | null;
  published_at: string;
  similar: SimilarDocument[];
};

export type Trend = {
  years: number[];
  series: { word: string; counts: number[] }[];
};

export type SearchResponse = { results: Result[]; trend: Trend };

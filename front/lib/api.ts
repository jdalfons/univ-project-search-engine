import "server-only";

import type { SearchResponse, Subject } from "./types";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

async function get<T>(path: string, params?: Record<string, string>): Promise<T | null> {
  const query = params ? `?${new URLSearchParams(params)}` : "";
  try {
    const response = await fetch(`${API_URL}${path}${query}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) throw new Error(`${path} answered ${response.status}`);
    return await response.json();
  } catch (error) {
    console.error(error);
    return null;
  }
}

/** Both return null when the API is unreachable or fails. */
export const getSubjects = () => get<Subject[]>("/api/subjects");

export const search = (q: string, subject: string | null) =>
  get<SearchResponse>("/api/search", subject ? { q, subject } : { q });

import { apiClient } from "./client";
import type { MediaType, Work } from "./works";

export type ExternalSource = "tmdb" | "igdb" | "openlibrary" | "musicbrainz";

export const EXTERNAL_SOURCE_NAMES: Record<ExternalSource, string> = {
  tmdb: "TMDB",
  igdb: "IGDB",
  openlibrary: "Open Library",
  musicbrainz: "MusicBrainz",
};

// The source searched for each type (the backend decides the same way).
export const SOURCE_BY_TYPE: Record<MediaType, ExternalSource> = {
  movie: "tmdb",
  series: "tmdb",
  game: "igdb",
  book: "openlibrary",
  comic: "openlibrary",
  music: "musicbrainz",
};

export const MIN_EXTERNAL_QUERY = 3;

export interface PopularFilters {
  year_from?: number | null;
  year_to?: number | null;
  pages_min?: number | null; // books only
  pages_max?: number | null;
}

export interface ExternalResult {
  source: ExternalSource;
  external_id: string;
  media_type: MediaType;
  title: string;
  original_title: string;
  release_date: string | null;
  creators: string[];
  cover: string; // a link to the source's image, may be empty or missing there
  source_url: string;
  pages: number | null; // books from Open Library: the median page count of the editions
  work_id: number | null; // set when the work is already in the catalogue
}

// A universe found by name ("Wiedźmin"): the series of TMDB and IGDB and works of other kinds by that name.
export interface ExternalUniverseGroup {
  media_type: MediaType;
  name: string; // the series name at the source, empty for works found by the name only
  results: ExternalResult[];
}

export interface ExternalUniverse {
  found: boolean; // false: no series of that name, nothing worth calling a universe
  name: string;
  groups: ExternalUniverseGroup[];
  unavailable: ExternalSource[];
}

// The series of an imported work at its source.
export interface WorkSeries {
  name: string | null;
  source: ExternalSource | null;
  results: ExternalResult[];
  unavailable: boolean;
}

// Fetched live from the source when a work page is opened; never stored.
export interface ExternalDetails {
  source: ExternalSource;
  external_id: string;
  available: boolean; // false when the source is off or did not answer
  description: string;
  cover: string;
  source_url: string;
}

export const externalApi = {
  // GET /external/search/?q=&type= (at least 3 characters). `all` asks every source for a few results;
  // `unavailable` then lists the sources that are off or did not answer.
  search: (query: string, mediaType: MediaType | "all") =>
    apiClient<{ source: ExternalSource | "all"; results: ExternalResult[]; unavailable?: ExternalSource[] }>(
      `/external/search/?${new URLSearchParams({ q: query, type: mediaType })}`
    ),

  // GET /external/popular/?type=&type=&genre=: the most popular works at the sources (no music);
  // without a type: films, series, games and books, a few of each. Genres are our genre names.
  // Years and pages narrow the list at the source; books without chosen years are the last ten years'.
  popular: (mediaTypes: MediaType[], genres: string[], filters: PopularFilters = {}) => {
    const query = new URLSearchParams();
    mediaTypes.forEach((type) => query.append("type", type));
    genres.forEach((genre) => query.append("genre", genre));
    Object.entries(filters).forEach(([name, value]) => {
      if (value) query.set(name, String(value));
    });
    return apiClient<{ results: ExternalResult[]; unavailable: ExternalSource[] }>(`/external/popular/?${query}`);
  },

  // GET /external/universe/?q=: a universe of that name in the sources
  universe: (query: string) =>
    apiClient<ExternalUniverse>(`/external/universe/?q=${encodeURIComponent(query)}`),

  // GET /works/{id}/series/: the series of an imported work at its source (logged in)
  getSeries: (workId: number) => apiClient<WorkSeries>(`/works/${workId}/series/`),

  // POST /external/import/: gets or creates the catalogue work
  importWork: (result: Pick<ExternalResult, "source" | "external_id" | "media_type">) =>
    apiClient<Work>("/external/import/", {
      method: "POST",
      body: JSON.stringify({
        source: result.source,
        external_id: result.external_id,
        media_type: result.media_type,
      }),
    }),

  // GET /works/{id}/external/
  getDetails: (workId: number) => apiClient<ExternalDetails>(`/works/${workId}/external/`),
};

import { apiClient } from "./client";
import type { ExternalResult } from "./external";

export type MediaType = "book" | "movie" | "series" | "music" | "game" | "comic";

export interface Credit {
  name: string;
  role: string;
}

export type MusicKind = "album" | "ep" | "single" | "compilation" | "soundtrack" | "live";

export interface Track {
  number: number;
  title: string;
  duration_seconds: number | null;
}

// Only music works have this; it is null for the other types.
export interface MusicDetails {
  kind: MusicKind;
  label: string;
  track_count: number;
  duration_seconds: number | null; // total of the tracks that have a length
  tracks: Track[];
}

// The short form that other endpoints embed (for example `work_detail` in library entries).
export interface WorkSummary {
  id: number;
  title: string;
  media_type: MediaType;
  cover: string | null;
  release_date: string | null; // "YYYY-MM-DD"
  creators: string[]; // up to 3 names: authors, directors, artists, developers
}

// The full form has `credits` (with roles) instead of the short `creators`.
export interface Work extends Omit<WorkSummary, "creators"> {
  original_title: string;
  description: string;
  tagline: string;
  genres: number[]; // genre ids
  genre_names: string[];
  credits: Credit[];
  music: MusicDetails | null;
  created_by: string | null; // username, null for catalogue works
  // Where an imported catalogue work comes from; empty for works added by hand.
  external_source: "" | "tmdb" | "igdb" | "openlibrary" | "musicbrainz";
  external_id: string;
}

// 545 -> "9:05", 4000 -> "1:06:40"
export const formatDuration = (seconds: number): string => {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = String(seconds % 60).padStart(2, "0");
  return hours > 0
    ? `${hours}:${String(minutes).padStart(2, "0")}:${rest}`
    : `${minutes}:${rest}`;
};

export const releaseYear = (work: Pick<Work, "release_date">): string | null =>
  work.release_date ? work.release_date.slice(0, 4) : null;

// A review is the text of someone's library entry, shown on the page of the work.
export interface Review {
  id: number; // the id of the library entry
  user: { id: number; username: string; avatar: string | null };
  rating: number | null; // 1–5
  review: string;
  added_at: string;
  like_count: number;
  liked: boolean;
  is_mine: boolean;
}

export type ReviewOrdering = "popular" | "new";

export interface ReviewLikeState {
  like_count: number;
  liked: boolean;
}

// A series (a book cycle, the games, a show) with its works in order.
export interface CollectionEntry {
  position: string; // "1", "2", "Prequel"; may be empty
  work: WorkSummary;
}

export interface Collection {
  id: number;
  name: string;
  kind: string; // free text from the admin, for example "books"
  entries: CollectionEntry[];
}

// A universe such as "Wiedźmin": all of its series.
export interface Franchise {
  id: number;
  name: string;
  collections: Collection[];
}

export interface WorkUniverse {
  franchises: Franchise[];
  // The series of the work that are not a part of any franchise.
  collections: Collection[];
}

export interface WorksQueryParams {
  search?: string;
  media_type?: MediaType | "";
  genre?: number | string; // genre id
}

export interface WorkByCreator {
  creator: string | null;
  works: Work[];
  external: ExternalResult[];
  unavailable: boolean; // the source did not answer
}

export interface Genre {
  id: number;
  name: string;
}

// One genre in the "Przeglądaj" filter: every catalogue genre of that name ("Adventure", "Przygodowy").
export interface BrowseGenre {
  key: string;
  name: string;
  ids: number[]; // empty: offered for the sources, not in our catalogue yet
}

// The browse page: every filter is optional. `search` is typo tolerant from 3 characters.
export type WorkOrdering = "title" | "new" | "added" | "popular";

export interface BrowseParams {
  search?: string;
  media_types?: MediaType[];
  genres?: number[]; // any of them
  year_from?: number | null;
  year_to?: number | null;
  pages_min?: number | null; // books with a known page count only
  pages_max?: number | null;
  creator?: string;
  tag?: number | null; // the user's own tag
  ordering?: WorkOrdering; // without it: the best match first when searching, else by title
  page?: number;
}

export const BROWSE_PAGE_SIZE = 20;

// The names shown under a title, for a work in the full form.
export const workCreators = (work: Pick<Work, "credits">): string[] => {
  const roles = ["author", "director", "artist", "developer"];
  const names = work.credits.filter((c) => roles.includes(c.role)).map((c) => c.name);
  return [...new Set(names)].slice(0, 3);
};

export interface WorkFormData {
  title: string;
  media_type: MediaType;
  creators?: string[]; // up to 5 names
  release_date?: string | null; // "YYYY-MM-DD"
  genres?: number[]; // genre ids
  description?: string;
  cover?: File | null;
}

// Without a cover the data goes as JSON; a file needs multipart.
const workBody = (data: Partial<WorkFormData>): BodyInit => {
  if (!data.cover) {
    const { cover: _cover, ...json } = data;
    return JSON.stringify(json);
  }
  const formData = new FormData();
  Object.entries(data).forEach(([key, value]) => {
    if (value === undefined || value === null || key === "cover") return;
    if (Array.isArray(value)) value.forEach((item) => formData.append(key, String(item)));
    else formData.append(key, String(value));
  });
  formData.append("cover", data.cover);
  return formData;
};

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

// Why a work is suggested (GET /works/suggested/).
export type SuggestionReason = "similar" | "people" | "also_liked" | "popular" | "new";

export interface WorkSuggestion {
  work: WorkSummary;
  score: number;
  reason: SuggestionReason;
  because: { id: number; title: string } | null; // the liked work it is most like
  people: number; // people with a similar taste who liked it
}

export const worksApi = {
  // GET /works/suggested/: works like the ones you liked and liked by people with a similar taste
  // With `work`: suggestions for that work's page (works like it, liked by its fans).
  getSuggested: (params?: { type?: MediaType; work?: number; limit?: number }) => {
    const searchParams = new URLSearchParams();
    if (params?.type) searchParams.set("type", params.type);
    if (params?.work) searchParams.set("work", String(params.work));
    if (params?.limit) searchParams.set("limit", String(params.limit));
    const query = searchParams.toString();
    return apiClient<WorkSuggestion[]>(`/works/suggested/${query ? `?${query}` : ""}`);
  },

  // GET /works/?search=&media_type=&genre=
  getAll: async (params?: WorksQueryParams): Promise<Work[]> => {
    const searchParams = new URLSearchParams();
    if (params?.search) searchParams.set("search", params.search);
    if (params?.media_type) searchParams.set("media_type", params.media_type);
    if (params?.genre) searchParams.set("genre", String(params.genre));

    const queryString = searchParams.toString();
    const data = await apiClient<Work[] | PaginatedResponse<Work>>(
      `/works/${queryString ? `?${queryString}` : ""}`
    );

    return Array.isArray(data) ? data : (data.results ?? []);
  },

  // GET /works/?media_type=book,game&genre=1&genre=2&year_from=&year_to=&creator=&tag=&ordering=&page=
  browse: (params: BrowseParams) => {
    const query = new URLSearchParams();
    if (params.search) query.set("search", params.search);
    if (params.media_types?.length) query.set("media_type", params.media_types.join(","));
    params.genres?.forEach((genre) => query.append("genre", String(genre)));
    if (params.year_from) query.set("year_from", String(params.year_from));
    if (params.year_to) query.set("year_to", String(params.year_to));
    if (params.pages_min) query.set("pages_min", String(params.pages_min));
    if (params.pages_max) query.set("pages_max", String(params.pages_max));
    if (params.creator) query.set("creator", params.creator);
    if (params.tag) query.set("tag", String(params.tag));
    if (params.ordering) query.set("ordering", params.ordering);
    if (params.page && params.page > 1) query.set("page", String(params.page));
    const queryString = query.toString();
    return apiClient<PaginatedResponse<Work>>(`/works/${queryString ? `?${queryString}` : ""}`);
  },

  // GET /works/{id}/
  getById: (id: number) => apiClient<Work>(`/works/${id}/`),

  // GET /works/{id}/by-creator/: other works of the main creator, ours and (logged in) from the source
  getByCreator: (id: number) => apiClient<WorkByCreator>(`/works/${id}/by-creator/`),

  // GET /works/?mine=true: the works added by the logged-in user
  getMine: async (search?: string): Promise<Work[]> => {
    const params = new URLSearchParams({ mine: "true" });
    if (search) params.set("search", search);
    const data = await apiClient<Work[] | PaginatedResponse<Work>>(`/works/?${params}`);
    return Array.isArray(data) ? data : (data.results ?? []);
  },

  // POST /works/
  create: (data: WorkFormData) =>
    apiClient<Work>("/works/", { method: "POST", body: workBody(data) }),

  // PATCH /works/{id}/ (the author only). Sending `creators` replaces them.
  update: (id: number, data: Partial<WorkFormData>) =>
    apiClient<Work>(`/works/${id}/`, { method: "PATCH", body: workBody(data) }),

  // DELETE /works/{id}/ also removes the author's library entry for it
  remove: (id: number) => apiClient<void>(`/works/${id}/`, { method: "DELETE" }),

  // GET /works/{id}/reviews/?ordering=popular|new&page= (logged in users only)
  getReviews: (workId: number, ordering: ReviewOrdering, page = 1) =>
    apiClient<PaginatedResponse<Review>>(
      `/works/${workId}/reviews/?ordering=${ordering}&page=${page}`
    ),

  // POST, DELETE /reviews/{id}/like/ (not for your own review)
  likeReview: (reviewId: number) =>
    apiClient<ReviewLikeState>(`/reviews/${reviewId}/like/`, { method: "POST" }),

  unlikeReview: (reviewId: number) =>
    apiClient<ReviewLikeState>(`/reviews/${reviewId}/like/`, { method: "DELETE" }),

  // GET /works/{id}/universe/: franchises and series of the work (guests too)
  getUniverse: (workId: number) => apiClient<WorkUniverse>(`/works/${workId}/universe/`),

  // GET /franchises/{id}/
  getFranchise: (id: number) => apiClient<Franchise>(`/franchises/${id}/`),

  // GET /franchises/?search= (id and name only)
  searchFranchises: async (search: string): Promise<{ id: number; name: string }[]> => {
    const data = await apiClient<PaginatedResponse<{ id: number; name: string }>>(
      `/franchises/?search=${encodeURIComponent(search)}`
    );
    return data.results ?? [];
  },

  // GET /genres/browse/?type=: the genres for the chosen media types (none: all)
  getBrowseGenres: (mediaTypes: MediaType[]): Promise<BrowseGenre[]> => {
    const query = new URLSearchParams();
    mediaTypes.forEach((type) => query.append("type", type));
    return apiClient<BrowseGenre[]>(`/genres/browse/?${query}`);
  },

  // GET /genres/ (not paginated)
  getGenres: async (): Promise<Genre[]> => {
    const data = await apiClient<Genre[] | PaginatedResponse<Genre>>("/genres/");
    return Array.isArray(data) ? data : (data.results ?? []);
  },
};
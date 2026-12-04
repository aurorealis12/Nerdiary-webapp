import { apiClient } from "./client";

export type MediaType = "book" | "movie" | "series" | "music" | "game" | "comic";

export interface Credit {
  name: string;
  role: string;
}

// The short form that other endpoints embed (for example `work_detail` in library entries).
export interface WorkSummary {
  id: number;
  title: string;
  media_type: MediaType;
  cover: string | null;
}

export interface Work extends WorkSummary {
  original_title: string;
  release_date: string | null; // "YYYY-MM-DD"
  description: string;
  tagline: string;
  genres: number[]; // genre ids
  genre_names: string[];
  credits: Credit[];
  created_by: string | null; // username, null for catalogue works
}

export const releaseYear = (work: Pick<Work, "release_date">): string | null =>
  work.release_date ? work.release_date.slice(0, 4) : null;

export interface WorksQueryParams {
  search?: string;
  media_type?: MediaType | "";
  genre?: number | string; // genre id
}

export interface CreateWorkData {
  title: string;
  media_type: MediaType;
  genres?: number[]; // genre ids
  description?: string;
  cover?: File | null;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const worksApi = {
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

  // GET /works/{id}/
  getById: (id: number) => apiClient<Work>(`/works/${id}/`),

  // POST /works/ (wysyłka FormData ze względu na plik okładki)
  create: (data: CreateWorkData) => {
    const formData = new FormData();
    formData.append("title", data.title);
    formData.append("media_type", data.media_type);
    data.genres?.forEach((id) => formData.append("genres", String(id)));
    if (data.description) formData.append("description", data.description);
    if (data.cover) formData.append("cover", data.cover);

    return apiClient<Work>("/works/", {
      method: "POST",
      body: formData,
    });
  },
};
import { apiClient } from "./client";

export type MediaType = "book" | "movie" | "series" | "music" | "game" | "comic";

export interface Work {
  id: number;
  title: string;
  media_type: MediaType;
  genre?: string;
  description?: string;
  cover: string | null;
  average_rating?: number | null;
  release_year?: number;
}

export interface WorksQueryParams {
  search?: string;
  media_type?: MediaType | "";
  genre?: string;
}

export interface CreateWorkData {
  title: string;
  media_type: MediaType;
  genre?: string;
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
    if (params?.genre) searchParams.set("genre", params.genre);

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
    if (data.genre) formData.append("genre", data.genre);
    if (data.description) formData.append("description", data.description);
    if (data.cover) formData.append("cover", data.cover);

    return apiClient<Work>("/works/", {
      method: "POST",
      body: formData,
    });
  },
};
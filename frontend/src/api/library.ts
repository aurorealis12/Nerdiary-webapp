import { apiClient } from "./client";
import { Work, type PaginatedResponse } from "./works";

export type LibraryStatus = "planned" | "in_progress" | "completed" | "dropped";

export interface Tag {
  id: number;
  name: string;
}

export interface LibraryEntry {
  id: number;
  work: Work | number;
  status: LibraryStatus;
  rating: number | null; // 1–5 albo null
  progress: number; // 0–100
  tags?: Tag[];
  started_at?: string | null;
  updated_at?: string;
}

export interface CreateLibraryEntry {
  work: number;
  status: LibraryStatus;
  rating?: number | null;
  progress?: number;
  tags?: number[];
}

export interface Recommendation {
  id: number;
  from_user: string;
  to_user: string;
  work: Work;
  message?: string;
  is_read: boolean;
  created_at: string;
}

export interface CreateRecommendation {
  to_user: string;
  work: number;
  message?: string;
}

const unwrapList = <T>(data: T[] | PaginatedResponse<T>): T[] =>
  Array.isArray(data) ? data : (data?.results ?? []);

export const libraryApi = {
  // Moja biblioteka: GET, POST /library/, PATCH, DELETE /library/{id}/
  getMyLibrary: async (): Promise<LibraryEntry[]> => {
    const data = await apiClient<LibraryEntry[] | PaginatedResponse<LibraryEntry>>("/library/");
    return unwrapList(data);
  },

  addEntry: (data: CreateLibraryEntry) =>
    apiClient<LibraryEntry>("/library/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  updateEntry: (id: number, data: Partial<CreateLibraryEntry>) =>
    apiClient<LibraryEntry>(`/library/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  deleteEntry: (id: number) =>
    apiClient<void>(`/library/${id}/`, {
      method: "DELETE",
    }),

  // Biblioteki innych: GET /users/{username}/library/
  getUserLibrary: async (username: string): Promise<LibraryEntry[]> => {
    const data = await apiClient<LibraryEntry[] | PaginatedResponse<LibraryEntry>>(
      `/users/${encodeURIComponent(username)}/library/`
    );
    return unwrapList(data);
  },

  // Tagi: GET, POST /tags/
  getTags: async (): Promise<Tag[]> => {
    const data = await apiClient<Tag[] | PaginatedResponse<Tag>>("/tags/");
    return unwrapList(data);
  },

  createTag: (name: string) =>
    apiClient<Tag>("/tags/", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),

  // Polecenia (Inbox): POST, GET /recommendations/, GET /recommendations/unread-count/
  getRecommendations: async (): Promise<Recommendation[]> => {
    const data = await apiClient<Recommendation[] | PaginatedResponse<Recommendation>>(
      "/recommendations/"
    );
    return unwrapList(data);
  },

  sendRecommendation: (data: CreateRecommendation) =>
    apiClient<Recommendation>("/recommendations/", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  getUnreadRecommendationsCount: () =>
    apiClient<{ unread_count: number }>("/recommendations/unread-count/"),
};
import { apiClient } from "./client";
import type { PaginatedResponse, WorkSummary } from "./works";

export type LibraryStatus = "planned" | "in_progress" | "completed" | "dropped";

export interface Tag {
  id: number;
  name: string;
}

export interface LibraryEntry {
  id: number;
  work: number; // work id
  work_detail: WorkSummary;
  status: LibraryStatus;
  rating: number | null; // 1–5 or null
  progress: number; // 0–100
  review: string;
  tags: number[]; // tag ids
  tag_names: string[];
  added_at: string;
  started_on: string | null; // "YYYY-MM-DD"
  finished_on: string | null;
}

export interface CreateLibraryEntry {
  work: number;
  status?: LibraryStatus;
  rating?: number | null;
  progress?: number;
  review?: string;
  tags?: number[];
  started_on?: string | null;
  finished_on?: string | null;
}

export interface Recommendation {
  id: number;
  sender: string; // username
  recipient: string; // username
  work: number;
  work_detail: WorkSummary;
  message: string;
  created_at: string;
  read_at: string | null;
}

export interface CreateRecommendation {
  recipient: string; // username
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
    apiClient<{ count: number }>("/recommendations/unread-count/"),
};
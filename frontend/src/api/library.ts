import { apiClient } from "./client";
import type { PaginatedResponse, WorkSummary } from "./works";

export type LibraryStatus = "planned" | "in_progress" | "completed" | "dropped";

// Separate from the status: "" means that it was not set.
export type Ownership = "owned" | "borrowed" | "wishlist" | "subscription" | "";

export interface Tag {
  id: number;
  name: string;
}

// A section of the library made by the user ("Ulubione", "2023 era").
export interface UserList {
  id: number;
  name: string;
  is_public: boolean;
  entry_count: number;
}

export interface LibraryEntry {
  id: number;
  work: number; // work id
  work_detail: WorkSummary;
  status: LibraryStatus;
  ownership: Ownership;
  rating: number | null; // 1–5 or null
  progress: number; // 0–100
  review: string;
  tags: number[]; // tag ids
  tag_names: string[];
  lists: number[]; // list ids
  list_names: string[];
  added_at: string;
  started_on: string | null; // "YYYY-MM-DD"
  finished_on: string | null;
}

export interface CreateLibraryEntry {
  work: number;
  status?: LibraryStatus;
  ownership?: Ownership;
  rating?: number | null;
  progress?: number;
  review?: string;
  tags?: number[];
  lists?: number[];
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

// A safety net against an endless loop: 50 pages is 1000 entries.
const MAX_PAGES = 50;

// The loaded entries and how many there are in all; `total` is larger than
// `entries.length` only when the page limit cut the list short.
export interface LoadedEntries {
  entries: LibraryEntry[];
  total: number;
}

// Reads every page of a paginated endpoint, up to MAX_PAGES.
const getAllPages = async (path: string): Promise<LoadedEntries> => {
  const separator = path.includes("?") ? "&" : "?";
  const entries: LibraryEntry[] = [];
  let total = 0;
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const data = await apiClient<LibraryEntry[] | PaginatedResponse<LibraryEntry>>(
      `${path}${separator}page=${page}`
    );
    if (Array.isArray(data)) return { entries: data, total: data.length };
    entries.push(...(data.results ?? []));
    total = data.count ?? entries.length;
    if (!data.next) break;
  }
  return { entries, total: Math.max(total, entries.length) };
};

export const libraryApi = {
  // The user's own library: GET, POST /library/, PATCH, DELETE /library/{id}/
  getMyLibrary: () => getAllPages("/library/"),

  // The entry for one work, or null when it is not in the library.
  findByWork: async (workId: number): Promise<LibraryEntry | null> => {
    const data = await apiClient<LibraryEntry[] | PaginatedResponse<LibraryEntry>>(
      `/library/?work=${workId}`
    );
    return unwrapList(data)[0] ?? null;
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

  // Other users' libraries: GET /users/{username}/library/
  getUserLibrary: (username: string) =>
    getAllPages(`/users/${encodeURIComponent(username)}/library/`),

  // Listy: GET, POST /lists/, PATCH, DELETE /lists/{id}/ (not paginated)
  getLists: async (): Promise<UserList[]> => {
    const data = await apiClient<UserList[] | PaginatedResponse<UserList>>("/lists/");
    return unwrapList(data);
  },

  createList: (name: string, isPublic = true) =>
    apiClient<UserList>("/lists/", {
      method: "POST",
      body: JSON.stringify({ name, is_public: isPublic }),
    }),

  updateList: (id: number, data: Partial<Pick<UserList, "name" | "is_public">>) =>
    apiClient<UserList>(`/lists/${id}/`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  // The entries stay in the library, only the list is removed.
  deleteList: (id: number) =>
    apiClient<void>(`/lists/${id}/`, {
      method: "DELETE",
    }),

  // Tagi: GET, POST /tags/, PATCH, DELETE /tags/{id}/
  getTags: async (): Promise<Tag[]> => {
    const data = await apiClient<Tag[] | PaginatedResponse<Tag>>("/tags/");
    return unwrapList(data);
  },

  createTag: (name: string) =>
    apiClient<Tag>("/tags/", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),

  updateTag: (id: number, name: string) =>
    apiClient<Tag>(`/tags/${id}/`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),

  deleteTag: (id: number) =>
    apiClient<void>(`/tags/${id}/`, {
      method: "DELETE",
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

  // The inbox, one page (20) at a time, newest first.
  getRecommendationsPage: (page = 1, unreadOnly = false) => {
    const query = new URLSearchParams();
    if (unreadOnly) query.set("unread", "true");
    if (page > 1) query.set("page", String(page));
    const text = query.toString();
    return apiClient<PaginatedResponse<Recommendation>>(`/recommendations/${text ? `?${text}` : ""}`);
  },

  markRecommendationRead: (id: number) =>
    apiClient<Recommendation>(`/recommendations/${id}/read/`, { method: "POST" }),

  // Adds the work as "planned", or returns the entry that is already there. Also marks it as read.
  addRecommendationToLibrary: (id: number) =>
    apiClient<LibraryEntry>(`/recommendations/${id}/add-to-library/`, { method: "POST" }),

  deleteRecommendation: (id: number) =>
    apiClient<void>(`/recommendations/${id}/`, { method: "DELETE" }),
};

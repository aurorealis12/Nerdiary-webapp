import { apiClient } from "./client";
import type { LibraryEntry } from "./library";
import type { PublicUser, Relation } from "./social";
import type { MediaType, PaginatedResponse } from "./works";

// GET /users/{username}/ - the public profile (no email).
export interface UserProfile {
  id: number;
  username: string;
  avatar: string | null; // absolute URL, null when there is no photo
  date_joined: string; // ISO date-time
  library_size: number;
  completed_count: number;
  counts_by_type: Record<MediaType, number>; // every type is present
  recent_activity: LibraryEntry[]; // 4 newest entries
  recent_reviews: LibraryEntry[]; // 3 newest entries with a review
  relation: Relation; // "self" on your own profile
  friend_count: number;
}

// GET /users/?search= - a user card with your relation to them.
export interface UserCard extends PublicUser {
  relation: Relation;
}

export const usersApi = {
  getProfile: (username: string) =>
    apiClient<UserProfile>(`/users/${encodeURIComponent(username)}/`),

  // Active users by username, 20 per page.
  search: (search: string, page = 1) => {
    const query = new URLSearchParams();
    if (search) query.set("search", search);
    if (page > 1) query.set("page", String(page));
    const text = query.toString();
    return apiClient<PaginatedResponse<UserCard>>(`/users/${text ? `?${text}` : ""}`);
  },
};

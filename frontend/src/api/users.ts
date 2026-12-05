import { apiClient } from "./client";
import type { LibraryEntry } from "./library";
import type { MediaType } from "./works";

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
}

export const usersApi = {
  getProfile: (username: string) =>
    apiClient<UserProfile>(`/users/${encodeURIComponent(username)}/`),
};

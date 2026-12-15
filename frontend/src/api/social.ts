import { apiClient } from "./client";
import type { LibraryStatus } from "./library";
import type { PaginatedResponse, WorkSummary } from "./works";

// What other users may see about a person (never the email).
export interface PublicUser {
  id: number;
  username: string;
  avatar: string | null;
}

// Your relation to another user. "self" is your own profile or card.
export type Relation = "none" | "friends" | "request_sent" | "request_received" | "self";

export interface Friend {
  user: PublicUser;
  since: string; // ISO date-time
}

export interface FriendRequest {
  user: PublicUser; // the other person: who sent it (incoming) or who gets it (outgoing)
  created_at: string;
}

export type RequestDirection = "incoming" | "outgoing";

export type Activity = "added" | "finished" | "rated" | "reviewed";

// GET /feed/ - a friend's library entry and the last notable thing they did with it.
export interface FeedItem {
  id: number;
  user: PublicUser;
  activity: Activity;
  activity_at: string;
  status: LibraryStatus;
  rating: number | null;
  review: string;
  work_detail: WorkSummary;
}

// GET /works/{id}/friends/ - a friend who has the work.
export interface FriendEntry {
  id: number;
  user: PublicUser;
  status: LibraryStatus;
  rating: number | null;
  has_review: boolean;
  activity_at: string;
}

interface RelationResponse {
  relation: Relation;
}

const friendshipUrl = (username: string, action?: "accept" | "decline" | "cancel") =>
  `/users/${encodeURIComponent(username)}/friendship/${action ? `${action}/` : ""}`;

// Lets the header badges know that something changed (a request answered, a recommendation read).
export const SOCIAL_CHANGED_EVENT = "nerdiary:social-changed";
export const notifySocialChanged = () => window.dispatchEvent(new Event(SOCIAL_CHANGED_EVENT));

export const socialApi = {
  // GET /friends/ - your friends, by username (20 per page).
  getFriends: (params: { search?: string; page?: number } = {}) => {
    const query = new URLSearchParams();
    if (params.search) query.set("search", params.search);
    if (params.page && params.page > 1) query.set("page", String(params.page));
    const text = query.toString();
    return apiClient<PaginatedResponse<Friend>>(`/friends/${text ? `?${text}` : ""}`);
  },

  getRequests: (direction: RequestDirection, page = 1) =>
    apiClient<PaginatedResponse<FriendRequest>>(
      `/friends/requests/?direction=${direction}${page > 1 ? `&page=${page}` : ""}`
    ),

  // Requests waiting for your answer, for the header badge.
  getRequestCount: () => apiClient<{ count: number }>("/friends/requests/count/"),

  getRelation: (username: string) => apiClient<RelationResponse>(friendshipUrl(username)),

  // Sends a request; if that person already invited you, it accepts their request instead.
  sendRequest: (username: string) =>
    apiClient<RelationResponse>(friendshipUrl(username), { method: "POST" }),

  acceptRequest: (username: string) =>
    apiClient<RelationResponse>(friendshipUrl(username, "accept"), { method: "POST" }),

  declineRequest: (username: string) =>
    apiClient<RelationResponse>(friendshipUrl(username, "decline"), { method: "POST" }),

  cancelRequest: (username: string) =>
    apiClient<RelationResponse>(friendshipUrl(username, "cancel"), { method: "POST" }),

  removeFriend: (username: string) =>
    apiClient<RelationResponse>(friendshipUrl(username), { method: "DELETE" }),

  getFeed: (page = 1) =>
    apiClient<PaginatedResponse<FeedItem>>(`/feed/${page > 1 ? `?page=${page}` : ""}`),

  getWorkFriends: (workId: number) =>
    apiClient<PaginatedResponse<FriendEntry>>(`/works/${workId}/friends/`),
};

import { apiClient } from './client';

export interface User {
    id: number;
    username: string;
    email: string;
    country: string;
    avatar: string | null; // absolute URL, null when there is no photo
    date_joined: string; // ISO date-time
}

export interface LoginCredentials {
    username: string;
    password: string;
}

export interface RegisterData {
    username: string;
    email: string;
    password: string;
}

export const authApi = {
    getCsrfToken: () => apiClient<{ csrfToken: string }>("/auth/csrf/"),
    
    getMe: () => apiClient<User>("/auth/me/"),

    login: (credentials: LoginCredentials) =>
        apiClient<User>("/auth/login/", {
            method: "POST",
            body: JSON.stringify(credentials),
        }),

    register: (data: RegisterData) =>
        apiClient<User>("/auth/register/", {
            method: "POST",
            body: JSON.stringify(data),
        }),

    requestPasswordReset: (email: string) =>
        apiClient<{ detail: string }>("/auth/password-reset/", {
            method: "POST",
            body: JSON.stringify({ email }),
        }),

    confirmPasswordReset: (data: { uid: string; token: string; password: string }) =>
        apiClient<{ detail: string }>("/auth/password-reset/confirm/", {
            method: "POST",
            body: JSON.stringify(data),
        }),

    changePassword: (data: { current_password: string; new_password: string }) =>
        apiClient<{ detail: string }>("/auth/password/change/", {
            method: "POST",
            body: JSON.stringify(data),
        }),

    changeUsername: (data: { username: string; current_password: string }) =>
        apiClient<User>("/auth/username/change/", {
            method: "POST",
            body: JSON.stringify(data),
        }),

    // FormData: avatar (file), country, remove_avatar ("true"). Do not set Content-Type.
    updateProfile: (data: FormData) =>
        apiClient<User>("/auth/me/", {
            method: "PATCH",
            body: data,
        }),

    logout: () =>
        apiClient<void>("/auth/logout/", {
            method: "POST",
        }),
};
import { ApiError } from "../utils/apiError";

const API_URL = import.meta.env.VITE_API_URL || "/api";

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
  return match ? decodeURIComponent(match[2]) : null;
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const method = (options.method || "GET").toUpperCase();
  const isSafeMethod = ["GET", "HEAD", "OPTIONS", "TRACE"].includes(method);
  const csrfToken = !isSafeMethod ? getCookie("csrftoken") : null;
  const isFormData = options.body instanceof FormData;

  const response = await fetch(`${API_URL}${endpoint}`, {
    ...options,
    credentials: "include",
    headers: {
      ...(!isFormData ? { "Content-Type": "application/json" } : {}),
      ...(csrfToken ? { "X-CSRFToken": csrfToken } : {}),
      ...options.headers,
    },
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));

    switch (response.status) {
      case 400:
        throw new ApiError(
          400,
          errorData.detail || "Sprawdź poprawność wpisanych danych.",
          errorData
        );
      case 403:
        throw new ApiError(
          403,
          errorData.detail || "Brak uprawnień lub wygasła sesja."
        );
      case 404:
        throw new ApiError(
          404,
          errorData.detail || "Nie znaleziono żądanego zasobu."
        );
      case 429:
        // The daily import limit has a Polish message of its own; other throttles say it in English.
        throw new ApiError(
          429,
          errorData.code === "import_limit" && errorData.detail
            ? errorData.detail
            : "Zbyt wiele prób. Odczekaj chwilę przed kolejną próbą."
        );
      default:
        throw new ApiError(
          response.status,
          errorData.detail || `Wystąpił błąd serwera (${response.status}).`
        );
    }
  }

  if (response.status === 204) {
    return {} as T;
  }

  return response.json();
}
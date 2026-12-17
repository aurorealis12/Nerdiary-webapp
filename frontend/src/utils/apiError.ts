export type FieldErrors = Record<string, string[] | string>;

export class ApiError extends Error {
  status: number;
  fieldErrors?: FieldErrors;

  constructor(status: number, message: string, fieldErrors?: FieldErrors) {
    super(message);
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

const joinMessages = (value?: string[] | string): string =>
  Array.isArray(value) ? value.join(" ") : (value ?? "");

/** One readable message for a failed request (used by forms without per-field errors). */
export const describeApiError = (error: unknown): string => {
  if (!(error instanceof ApiError)) {
    return "Błąd połączenia z serwerem.";
  }
  const fields = error.fieldErrors;
  if (error.status === 400 && fields) {
    const text =
      joinMessages(fields.non_field_errors) ||
      joinMessages(fields.detail) ||
      joinMessages(fields.name) ||
      joinMessages(fields.password) ||
      joinMessages(fields.email) ||
      // Any other field, for example `recipient` or `work`.
      Object.values(fields)
        .filter((value) => typeof value === "string" || (Array.isArray(value) && typeof value[0] === "string"))
        .map(joinMessages)
        .find(Boolean);
    if (text) return text;
  }
  return error.message;
};

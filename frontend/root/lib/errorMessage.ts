// The message to show for a failed backend response.
export function errorMessage(status: number, data: unknown, fallback: string): string {
    const body = data as { detail?: unknown; response?: unknown } | null;

    if (typeof body?.detail === "string") return body.detail;

    // The FastAPI rate limit handler puts its user-facing text in "response".
    if (status === 429 && typeof body?.response === "string") return body.response;

    return fallback;
}

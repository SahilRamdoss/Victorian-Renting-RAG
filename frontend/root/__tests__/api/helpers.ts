import { NextRequest } from "next/server";

export function request(body?: unknown, method = "POST"): NextRequest {
    return new NextRequest("http://localhost/api/test", {
        method,
        body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body),
    });
}

export function backendReply(body: unknown, status = 200, headers?: Record<string, string>): Response {
    return new Response(typeof body === "string" ? body : JSON.stringify(body), { status, headers });
}

// What the FastAPI rate limit handler in app/main.py sends.
export const RATE_LIMITED = {
    response: "You're sending requests too quickly. Please wait a moment and try again.",
    sources: [],
    model_used: "",
    error: "Rate limit exceeded: 20 per 1 minute",
    warnings: null,
};

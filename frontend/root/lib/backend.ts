import { NextRequest, NextResponse } from "next/server";

export const API_URL = process.env.API_URL ?? "http://localhost:8000";

export function backendFetch(req: NextRequest, path: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers);

    const cookie = req.headers.get("cookie");
    if (cookie) headers.set("cookie", cookie);

    const ip = req.headers.get("x-forwarded-for");
    if (ip) headers.set("x-forwarded-for", ip);

    return fetch(`${API_URL}${path}`, {
        ...init,
        headers,
        signal: init.signal ?? AbortSignal.timeout(60000),
    });
}


export function forwardSetCookie(from: Response, to: NextResponse) {
    for (const cookie of from.headers.getSetCookie()) {
        to.headers.append("set-cookie", cookie);
    }
    return to;
}
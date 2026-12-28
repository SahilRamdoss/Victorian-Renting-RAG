import { NextRequest, NextResponse } from "next/server";
import { backendFetch, forwardSetCookie } from "@/lib/backend";

export async function POST(req: NextRequest) {
    try {
        const resp = await backendFetch(req, "/logout", { method: "POST" });
        if (!resp.ok) {
            // The session may still be active, so keep the cookie and say so.
            return NextResponse.json({ error: "Could not log out" }, { status: resp.status });
        }
        return forwardSetCookie(resp, NextResponse.json({ ok: true }));
    } catch {
        return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
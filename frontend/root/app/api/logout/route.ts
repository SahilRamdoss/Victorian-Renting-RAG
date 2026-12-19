import { NextRequest, NextResponse } from "next/server";
import { backendFetch, forwardSetCookie } from "@/lib/backend";

export async function POST(req: NextRequest) {
    try {
        const resp = await backendFetch(req, "/logout", { method: "POST" });
        return forwardSetCookie(resp, NextResponse.json({ ok: true }));
    } catch {
        return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
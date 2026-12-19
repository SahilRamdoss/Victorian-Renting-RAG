import { NextRequest, NextResponse } from "next/server";
import { backendFetch } from "@/lib/backend";

export async function GET(req: NextRequest) {
    try {
        const resp = await backendFetch(req, "/me");
        const data = await resp.json().catch(() => null);
        return NextResponse.json(data, { status: resp.status });
    } catch {
        return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
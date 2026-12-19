import { NextRequest, NextResponse } from "next/server";
import { backendFetch } from "@/lib/backend";

// The user is identified by the session cookie, so no user_id is sent.
export async function POST(req: NextRequest) {
    try {
        const resp = await backendFetch(req, "/conversation_history", {
            method: "POST",
        })

        const data = await resp.json().catch(()=> null)

        if (!resp.ok) {
            return NextResponse.json(
                { error: typeof data?.detail === "string" ? data.detail : "Backend error" },
                { status: resp.status },
            )
        }

        return NextResponse.json(data)

    } catch(err) {
        return NextResponse.json({error: err instanceof Error ? err.message: "backend fetch failed"}, {status: 502})
    }

}
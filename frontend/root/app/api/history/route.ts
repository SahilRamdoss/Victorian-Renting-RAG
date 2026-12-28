import { NextRequest, NextResponse } from "next/server";
import { backendFetch } from "@/lib/backend";
import { errorMessage } from "@/lib/errorMessage";

// The user is identified by the session cookie, so no user_id is sent.
export async function POST(req: NextRequest) {
    try {
        const resp = await backendFetch(req, "/conversation_history", {
            method: "POST",
        })

        const data = await resp.json().catch(()=> null)

        if (!resp.ok) {
            return NextResponse.json(
                { error: errorMessage(resp.status, data, "Backend error") },
                { status: resp.status },
            )
        }

        return NextResponse.json(data)

    } catch(err) {
        console.error("conversation_history failed:", err)
        return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 })
    }

}
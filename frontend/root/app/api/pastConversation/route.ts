import { NextRequest, NextResponse } from "next/server";
import { backendFetch } from "@/lib/backend";
import { errorMessage } from "@/lib/errorMessage";

export async function POST(req: NextRequest) {
    let body;

    try {
        body = await req.json()
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400});
    }

    const conversation_id = body?.conversation_id

    if (typeof conversation_id !=="string" || !conversation_id.trim()) {
        return NextResponse.json({error: "Conversation id is required!"}, {status: 400})
    }

    try {
        const response = await backendFetch(req, "/pastConversation", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({conversation_id}),
        })

        const data = await response.json().catch(()=> null)

        if (!response.ok) {
            return NextResponse.json(
                { error: errorMessage(response.status, data, "Backend error") },
                { status: response.status },
            )
        }

        return NextResponse.json(data)
    } catch {
        return NextResponse.json({error: "Could not reached backend"}, {status: 502})
    }
}
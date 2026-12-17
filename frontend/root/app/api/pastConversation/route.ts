import { NextRequest, NextResponse } from "next/server";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export async function POST(req: NextRequest) {
    let body;

    try {
        body = await req.json()
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400});
    }

    const conversation_id = body.conversation_id
    const user_id = body.user_id

    if (typeof conversation_id !=="string" || !conversation_id.trim()) {
        return NextResponse.json({error: "Query is required!"}, {status: 400})
    }

    if (typeof user_id != "number" || !Number.isInteger(user_id)) {
        return NextResponse.json({error: "Query must be an integer!"}, {status: 400})
    }

    try {
        const response = await fetch(`${API_URL}/pastConversation`, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({user_id, conversation_id}),
            signal: AbortSignal.timeout(60000)
        })

        const data = await response.json().catch(()=> null)

        if (!response.ok) {
            return NextResponse.json(
                { error: data?.detail ?? "Backend error" },
                { status: response.status },
            )
        }

        return NextResponse.json(data)
    } catch {
        return NextResponse.json({error: "Could not reached backend"}, {status: 502})
    }
}
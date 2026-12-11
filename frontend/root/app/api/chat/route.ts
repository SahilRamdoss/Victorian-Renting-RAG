import { NextRequest, NextResponse } from "next/server";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export async function POST(req: NextRequest) {
    let body;

    try {
        body = await req.json();
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400});
    }

    const query = body.query;
    const conversation_id = typeof body.conversation_id === "string" && body.conversation_id ? body.conversation_id : null;

    if (typeof query !=="string" || !query.trim()) {
        return NextResponse.json({error: "Query is required!"}, {status: 400})
    }

    try {
        const res = await fetch(`${API_URL}/chat`, {
            method: "POST",
            headers: { "Content-Type" : "application/json" },
            body: JSON.stringify({ query, conversation_id }),
            signal: AbortSignal.timeout(60000),
        })

        const data = await res.json().catch(() => null);

        if (!res.ok) {
            return NextResponse.json(
                { error: data?.detail ?? "Backend error" },
                { status: res.status },
            )
        }

        return NextResponse.json(data);
    } catch {
        return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
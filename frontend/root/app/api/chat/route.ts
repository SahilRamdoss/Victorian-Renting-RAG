import { NextRequest, NextResponse } from "next/server";
import { backendFetch } from "@/lib/backend";
import { errorMessage } from "@/lib/errorMessage";

export async function POST(req: NextRequest) {
    let body;

    try {
        body = await req.json();
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400});
    }

    const query = body?.query;
    const conversation_id = typeof body?.conversation_id === "string" && body?.conversation_id ? body?.conversation_id : null;

    if (typeof query !=="string" || !query.trim()) {
        return NextResponse.json({error: "Query is required!"}, {status: 400})
    }

    try {
        const res = await backendFetch(req, "/chat", {
            method: "POST",
            headers: { "Content-Type" : "application/json" },
            body: JSON.stringify({ query, conversation_id }),
        })

        const data = await res.json().catch(() => null);

        if (!res.ok) {
            return NextResponse.json(
                { error: errorMessage(res.status, data, "Backend error") },
                { status: res.status },
            )
        }

        return NextResponse.json(data);
    } catch {
        return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
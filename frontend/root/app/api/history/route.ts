import { NextRequest, NextResponse } from "next/server";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export async function POST(req: NextRequest) {
    let body;

    try {
        body = await req.json()
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400});
    }

    const userId = body.user_id;

    if (typeof userId !== "number" || !Number.isInteger(userId)) {
        return NextResponse.json({error: "User Id must be an integer!"}, {status: 400})
    }

    try {
        const resp = await fetch(`${API_URL}/conversation_history`, {
            method: "POST",
            headers: {"content-type": "application/json"},
            body: JSON.stringify({
                "user_id":userId
            }),
            signal: AbortSignal.timeout(60000),
        })

        const data = await resp.json().catch(()=> null)

        if (!resp.ok) {
            return NextResponse.json(
                { error: data?.detail ?? "Backend error" },
                { status: resp.status },
            )
        }

        return NextResponse.json(data)
        
    } catch(err) {
        return NextResponse.json({error: err instanceof Error ? err.message: "backend fetch failed"}, {status: 502})
    }

}


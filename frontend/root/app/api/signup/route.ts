import { NextRequest, NextResponse } from "next/server";

const API_URL = process.env.API_URL ?? "http://localhost:8000";

export async function POST(req: NextRequest) {

    let body;

    try {
        body = await req.json()
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400})
    }

    const username = body.username;
    const password = body.password;

    if (typeof username !== "string" || !username.trim()){
        return NextResponse.json({error: "Username is required!"}, {status: 400})
    }

    
    if (typeof password !== "string" || !password.trim()){
        return NextResponse.json({error: "Password is required!"}, {status: 400})
    }

    try {
        const resp = await fetch(`${API_URL}/signup`, {
            method: "POST",
            headers: {"content-type": "application/json"},
            body: JSON.stringify({
                "username":username,
                "password":password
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
    } catch (err) {
         return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
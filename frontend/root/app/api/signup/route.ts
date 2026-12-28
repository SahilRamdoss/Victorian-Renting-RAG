import { NextRequest, NextResponse } from "next/server";
import { backendFetch, forwardSetCookie } from "@/lib/backend";
import { errorMessage } from "@/lib/errorMessage";

export async function POST(req: NextRequest) {

    let body;

    try {
        body = await req.json()
    } catch {
        return NextResponse.json({error: "Invalid JSON"}, {status: 400})
    }

    const username = body?.username;
    const password = body?.password;

    if (typeof username !== "string" || !username.trim()){
        return NextResponse.json({error: "Username is required!"}, {status: 400})
    }


    if (typeof password !== "string" || !password.trim()){
        return NextResponse.json({error: "Password is required!"}, {status: 400})
    }

    try {
        const resp = await backendFetch(req, "/signup", {
            method: "POST",
            headers: {"content-type": "application/json"},
            body: JSON.stringify({
                "username":username,
                "password":password
            }),
        })

        const data = await resp.json().catch(()=> null)

        if (!resp.ok) {
            return NextResponse.json(
                { error: errorMessage(resp.status, data, "Request failed") },
                { status: resp.status },
            )
        }

        return forwardSetCookie(resp, NextResponse.json(data, { status: resp.status }))
    } catch (err) {
         return NextResponse.json({ error: "Could not reach the chatbot backend" }, { status: 502 });
    }
}
import { NextRequest, NextResponse } from "next/server";
import { LOGIN_PATH } from "@/lib/auth-redirect";

export function proxy(req: NextRequest) {
    if (!req.cookies.has("session_id")) {
        return NextResponse.redirect(new URL(LOGIN_PATH, req.url));
    }
    return NextResponse.next();
}

export const config = { matcher: ["/chat/:path*"] };
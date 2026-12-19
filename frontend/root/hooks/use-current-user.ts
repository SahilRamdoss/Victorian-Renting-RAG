"use client"

import * as React from "react"
import { useRouter } from "next/navigation"
import { sessionExpired } from "@/lib/auth-redirect"

export function useCurrentUser() {
    const [username, setUsername] = React.useState<string | null>(null)
    const router = useRouter()

    React.useEffect(() => {
        let cancelled = false

        async function load() {
            try {
                const response = await fetch("/api/me")

                if (response.status === 401) {
                    await sessionExpired(router)
                    return
                }

                if (!response.ok) {
                    console.warn(`Could not load current user (${response.status})`)
                    return
                }

                const data: { user_id: number; username: string } = await response.json()
                if (!cancelled) setUsername(data.username)
            } catch (err) {
                console.error(err instanceof Error ? err.message : "Could not load current user")
            }
        }

        load()
        return () => { cancelled = true }
    }, [router])

    return { username }
}
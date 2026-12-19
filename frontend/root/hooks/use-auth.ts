"use client"

import * as React from "react"
import { useRouter } from "next/navigation";
import { LOGIN_PATH, requestLogout } from "@/lib/auth-redirect";

export function UseAuth() {

    const [error, setError] = React.useState<string | null>(null);
    const [isLoading, setIsLoading] = React.useState<boolean>(false);
    const router = useRouter()

    const login = React.useCallback(async (username: string, password: string) => {
        setError(null)
        setIsLoading(true)
        let navigating = false

        try {
            const response = await fetch("/api/login", {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "body": JSON.stringify({
                    "username": username,
                    "password" : password
                })
            })

            if (!response.ok) {
                console.warn(`Request failed (${response.status})`)
                const data = await response.json().catch(() => null)
                setError(data?.error ?? "Failed to log in")
                return
            }

            navigating = true
            router.push('/chat')
            router.refresh()

        } catch(err) {
            console.error(err instanceof Error ? err.message : "Could not login to website");
            setError("Could not login to website.")
        } finally {
            if (!navigating) setIsLoading(false);
        }
    }, [router])

    const signup = React.useCallback(async (username: string, password: string) => {
        setError(null)
        setIsLoading(true)
        let navigating = false

        try {
            const response = await fetch("/api/signup", {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "body": JSON.stringify({
                    "username": username,
                    "password" : password
                })
            })

            if (!response.ok) {
                console.warn(`Request failed (${response.status})`)
                const data = await response.json().catch(() => null)
                setError(data?.error ?? "Failed to sign up")
                return
            }

            navigating = true
            router.push('/chat')
            router.refresh()
        } catch(err) {
            console.error(err instanceof Error ? err.message : "Could not signup to website");
            setError("Could not signup to website.")
        } finally {
            if (!navigating) setIsLoading(false);
        }
    }, [router])

    const logout = React.useCallback(async () => {
        await requestLogout()
        router.push(LOGIN_PATH)
        router.refresh()
    }, [router])

    const clearError = React.useCallback(() => setError(null), [])

    return { isLoading, error, login, signup, logout, clearError}
}
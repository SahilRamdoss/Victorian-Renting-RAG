"use client"

import * as React from "react"
import { useRouter } from "next/navigation";

export function UseAuth() {

    const [error, setError] = React.useState<string | null>(null);
    const [isLoading, setIsLoading] = React.useState<boolean>(false);
    const router = useRouter()

    const login = React.useCallback(async (username: string, password: string) => {
        setError(null)
        setIsLoading(true)
        let navigating = false

        try {
            const response = await fetch("api/login", {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "body": JSON.stringify({
                    "username": username,
                    "password" : password
                })
            })

            if (!response.ok) {
                console.warn(`Request failed (${response.status})`)
                setError("Failed to send login")
                return
            }

            const data = await response.json()

            if (data && "error_response" in data) {
                setError(data.error_response)
                setIsLoading(false)
                return
            }  

            navigating = true
            router.push('/chat')
            router.refresh()

        } catch(err) {
            console.error(err instanceof Error ? err.message : "Could login to website");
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
            const response = await fetch("api/signup", {
                "method": "POST",
                "headers": {"Content-Type": "application/json"},
                "body": JSON.stringify({
                    "username": username,
                    "password" : password
                })
            })

            if (!response.ok) {
                console.warn(`Request failed (${response.status})`)
                setError("Failed to sign up")
                return
            }

            const data = await response.json()

            if (data && "error_response" in data) {
                setError(data.error_response)
                setIsLoading(false)
                return
            }

            navigating = true
            router.push('/chat')
            router.refresh()
        } catch(err) {
            console.error(err instanceof Error ? err.message : "Could login to website");
            setError("Could not signup to website.")
        } finally {
            if (!navigating) setIsLoading(false);
        }
    }, [router])

    const clearError = React.useCallback(() => setError(null), [])

    return { isLoading, error, login, signup, clearError}
}
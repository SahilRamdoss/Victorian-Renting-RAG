"use client"

import { useState, type SubmitEvent } from "react"
import AuthInput from "./auth-input"
import AuthButton from "./auth-button"
import { UseAuth } from "@/hooks/use-auth"

type Mode = "login" | "signup"
type Field = "username" | "email" | "password" | "confirmPassword"
type Errors = Partial<Record<Field, string>>

const COPY = {
    login: {
        title: "Welcome back",
        subtitle: "Sign in to your Victorian rental assistant",
        button: "Log in",
        switchText: "Don't have an account?",
        switchAction: "Sign up",
    },
    signup: {
        title: "Create your account",
        subtitle: "Get answers to your Victorian rental questions",
        button: "Sign up",
        switchText: "Already have an account?",
        switchAction: "Log in",
    },
} as const

export default function AuthForm() {
    const [mode, setMode] = useState<Mode>("login")
    const [errors, setErrors] = useState<Errors>({})

    const { isLoading, error, login, signup, clearError: clearAuthError } = UseAuth()

    const copy = COPY[mode]
    const isSignup = mode === "signup"

    function switchMode() {
        setMode(isSignup ? "login" : "signup")
        setErrors({})
        clearAuthError()
    }

    function clearError(field: Field) {
        setErrors((prev) => (prev[field] ? { ...prev, [field]: undefined } : prev))
        if (error) clearAuthError()
    }

    async function handleSubmit(e: SubmitEvent<HTMLFormElement>) {
        e.preventDefault()
        const data = new FormData(e.currentTarget)
        const password = String(data.get("password") ?? "")
        const username = String(data.get("username") ?? "")

        if (isSignup) {
            const next: Errors = {}
            if (password.length < 8) {
                next.password = "Use at least 8 characters."
            }
            if (password !== String(data.get("confirmPassword") ?? "")) {
                next.confirmPassword = "Passwords don't match."
            }
            if (Object.keys(next).length) {
                setErrors(next)
                return
            }
        }

        setErrors({})

        if (isSignup) {
            signup(username, password)
        } else {
            login(username, password)
        }
    }

    return (
        <form
            key={mode} // remounts on switch, so fields reset
            onSubmit={handleSubmit}
            className="relative w-full max-w-100 flex flex-col gap-5 overflow-hidden rounded-2xl border border-white/10 bg-zinc-900/80 p-8 shadow-2xl shadow-black/50 backdrop-blur"
        >
            <span
                aria-hidden
                className="absolute inset-x-0 top-0 h-px bg-linear-to-r from-transparent via-amber-500 to-transparent"
            />

            <header className="mb-1 flex flex-col items-center gap-3 text-center">
                <div className="grid size-11 place-items-center rounded-xl bg-amber-500/10 text-amber-500 ring-1 ring-amber-500/30">
                    <svg
                        viewBox="0 0 24 24"
                        className="size-5"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.75"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                    >
                        <path d="M3 10.5 12 3l9 7.5" />
                        <path d="M5 9.5V20h14V9.5" />
                        <path d="M10 20v-5h4v5" />
                    </svg>
                </div>
                <div>
                    <h1 className="text-xl font-semibold tracking-tight text-zinc-50">
                        {copy.title}
                    </h1>
                    <p className="mt-1 text-sm text-zinc-400">{copy.subtitle}</p>
                </div>
            </header>

            <AuthInput
                label="Username"
                name="username"
                autoComplete="username"
                placeholder="Enter your username"
                error={errors.username}
                onChange={() => clearError("username")}
                required
            />

            <AuthInput
                label="Password"
                name="password"
                type="password"
                autoComplete={isSignup ? "new-password" : "current-password"}
                placeholder={isSignup ? "At least 8 characters" : "Enter your password"}
                error={errors.password}
                onChange={() => clearError("password")}
                required
            />

            {isSignup && (
                <AuthInput
                    label="Confirm password"
                    name="confirmPassword"
                    type="password"
                    autoComplete="new-password"
                    placeholder="Re-enter your password"
                    error={errors.confirmPassword}
                    onChange={() => clearError("confirmPassword")}
                    required
                />
            )}

            {error && (
                <div
                    role="alert"
                    className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-500/10 px-3.5 py-3 text-sm text-red-300"
                >
                    <svg
                        viewBox="0 0 24 24"
                        className="mt-0.5 size-4 shrink-0 text-red-400"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.75"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden="true"
                    >
                        <circle cx="12" cy="12" r="9" />
                        <path d="M12 8v4.5" />
                        <path d="M12 16h.01" />
                    </svg>
                    <p>{error}</p>
                </div>
            )}

            <AuthButton buttonText={copy.button} loading={isLoading} className="mt-1" />

            <p className="text-center text-sm text-zinc-400">
                {copy.switchText}{" "}
                <button
                    type="button"
                    onClick={switchMode}
                    className="cursor-pointer rounded font-medium text-amber-500 outline-none transition-colors hover:text-amber-400 hover:underline focus-visible:ring-2 focus-visible:ring-amber-500/40"
                >
                    {copy.switchAction}
                </button>
            </p>

            <p className="text-center text-xs text-zinc-500">
                General information only, not legal advice.
            </p>
        </form>
    )
}
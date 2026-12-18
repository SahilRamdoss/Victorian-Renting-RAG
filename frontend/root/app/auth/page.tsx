import LoginForm from "@/components/auth/auth-form"

export default function Login() {

    return (
    <main className="relative flex flex-1 items-center justify-center overflow-hidden p-4">
        <div
            aria-hidden
            className="pointer-events-none absolute left-1/2 top-1/2 size-125 -translate-x-1/2 -translate-y-1/2 rounded-full bg-amber-500/10 blur-[120px]"
        />
        <LoginForm />
    </main>
    )
}
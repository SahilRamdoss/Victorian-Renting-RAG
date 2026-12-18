import type { ComponentProps } from "react"

type LoginButtonProps = ComponentProps<"button"> & {
    buttonText: string
    loading?: boolean
}

export default function AuthButton({
    buttonText = "",
    loading = false,
    type = "submit",
    disabled,
    className = "",
    ...props
}: LoginButtonProps) {

    return (
        <button
            type={type}
            disabled={disabled || loading}
            aria-busy={loading || undefined}
            className={`
                relative w-full rounded-lg px-4 py-3 text-sm font-semibold
                bg-amber-500 text-zinc-950
                outline-none cursor-pointer
                transition-all duration-200 ease-out

                hover:bg-amber-400 hover:shadow-lg hover:shadow-amber-500/20
                active:scale-[0.98] active:bg-amber-600
                focus-visible:ring-4 focus-visible:ring-amber-500/30

                disabled:cursor-not-allowed disabled:opacity-50
                disabled:hover:bg-amber-500 disabled:hover:shadow-none
                disabled:active:scale-100

                motion-reduce:transition-none motion-reduce:active:scale-100
                ${className}
            `}
            {...props}
        >
            <span className="inline-flex items-center justify-center gap-2">
                {loading && (
                    <svg
                        className="h-4 w-4 animate-spin motion-reduce:animate-none"
                        viewBox="0 0 24 24"
                        fill="none"
                        aria-hidden="true"
                    >
                        <circle
                            cx="12" cy="12" r="10"
                            stroke="currentColor" strokeWidth="4"
                            className="opacity-25"
                        />
                        <path
                            d="M4 12a8 8 0 018-8"
                            stroke="currentColor" strokeWidth="4" strokeLinecap="round"
                            className="opacity-75"
                        />
                    </svg>
                )}
                {buttonText}
            </span>
        </button>
    )
}
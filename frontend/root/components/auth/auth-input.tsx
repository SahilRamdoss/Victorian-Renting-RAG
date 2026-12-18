"use client"

import { Playwrite_CA_Guides } from "next/font/google"
import {useId, type ComponentProps} from "react";


type LoginInputProps = ComponentProps<"input"> & {
    label: string;
    error?: string;
}

export default function AuthInput({
    label = "",
    error = "",
    id,
    type = "text",
    className="",
    ...props
}: LoginInputProps) {
    const autoId = useId();
    const inputId = id ?? autoId;
    const errorId = `${inputId}-error`;
    
    return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={inputId} className="text-sm font-medium text-zinc-300">
        {label}
      </label>

      <input
        id={inputId}
        type={type}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        className={`
          w-full rounded-lg px-4 py-3 text-sm text-zinc-100
          bg-zinc-950 border border-zinc-800 placeholder:text-zinc-500
          outline-none transition-all duration-200 ease-out
          hover:border-zinc-600
          focus:border-amber-500 focus:bg-zinc-900 focus:ring-4 focus:ring-amber-500/15
          aria-invalid:border-red-500 aria-invalid:ring-4 aria-invalid:ring-red-500/15 aria-invalid:animate-shake
          disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:border-zinc-800
          motion-reduce:transition-none motion-reduce:animate-none
          ${className}
        `}
        {...props}
      />

      {error && (
        <p id={errorId} className="text-xs text-red-400">
          {error}
        </p>
      )}
    </div>
    )
}
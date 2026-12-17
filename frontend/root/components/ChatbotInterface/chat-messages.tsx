"use client"

import * as React from "react"
import Markdown from "react-markdown"
import type { ChatMessage } from "@/hooks/use-chat"

type ChatMessagesProps = {
  messages: ChatMessage[]
  isLoading: boolean
  error: string | null
}


function sourceLabel(url: string) {
  const slug = url.split("/").filter(Boolean).pop() ?? url
  const label = slug.replace(/-/g, " ")
  return label.charAt(0).toUpperCase() + label.slice(1)
}

export function ChatMessages({ messages, isLoading, error }: ChatMessagesProps) {
  const bottomRef = React.useRef<HTMLDivElement>(null)

  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, isLoading])

  return (
    <div className="mx-auto flex w-full flex-col gap-6 py-6">
      {messages.map((message) =>
        message.role === "human" ? (
          <div
            key={message.id}
            className="max-w-[80%] self-end whitespace-pre-wrap rounded-3xl bg-zinc-800 px-5 py-3 text-zinc-100"
          >
            {message.content}
          </div>
        ) : (
          <div key={message.id} className="text-zinc-100">
            <div className="prose prose-invert max-w-none">
              <Markdown>{message.content}</Markdown>
            </div>

            {message.sources.length > 0 && (
              <div className="mt-4 border-t border-zinc-800 pt-3 text-sm">
                <p className="mb-1 text-zinc-400">Sources</p>
                <ul className="space-y-1">
                  {message.sources.map((url) => (
                    <li key={url}>
                      <a
                        href={url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-blue-400 hover:underline"
                      >
                        {sourceLabel(url)}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )
      )}

      {isLoading && <div className="animate-pulse text-zinc-500">Triangulating…</div>}
      {error && <div className="text-red-400">{error}</div>}

      <div ref={bottomRef} />
    </div>
  )
}
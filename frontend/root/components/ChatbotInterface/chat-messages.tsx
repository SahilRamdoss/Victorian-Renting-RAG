"use client"

import * as React from "react"
import Markdown from "react-markdown"
import type { ChatMessage } from "@/hooks/use-chat"

type ChatMessagesProps = {
  messages: ChatMessage[]
  isLoading: boolean
  error: string | null
}

const LOADING_MESSAGES = [
  "Triangulating…",
  "Digging through the details…",
  "Checking the fine print…",
  "Connecting the dots…",
  "Putting it all together…"
]

const LOADING_MESSAGE_INTERVAL = 2500

function sourceLabel(url: string) {
  const slug = url.split("/").filter(Boolean).pop() ?? url
  const label = slug.replace(/-/g, " ")
  return label.charAt(0).toUpperCase() + label.slice(1)
}

function LoadingMessage() {
  const [messageIndex, setMessageIndex] = React.useState(0)

  React.useEffect(() => {
    const interval = setInterval(() => {
      setMessageIndex((index) => (index + 1) % LOADING_MESSAGES.length)
    }, LOADING_MESSAGE_INTERVAL)

    return () => clearInterval(interval)
  }, [])

  return (
    <div className="animate-pulse text-zinc-500">
      <span key={messageIndex} className="inline-block animate-in fade-in slide-in-from-bottom-1 duration-500">
        {LOADING_MESSAGES[messageIndex]}
      </span>
    </div>
  )
}

export function ChatMessages({ messages, isLoading, error }: ChatMessagesProps) {
  const bottomRef = React.useRef<HTMLDivElement>(null)

  React.useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, isLoading])

  return (
    <div className="mx-auto flex w-full flex-col gap-6 py-6">
      {messages.map((message) => {
        const sources = message.role === "human" ? [] : message.sources.filter(Boolean)

        return message.role === "human" ? (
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

            {sources.length > 0 && (
              <div className="mt-4 border-t border-zinc-800 pt-3 text-sm">
                <p className="mb-1 text-zinc-400">Sources</p>
                <ul className="space-y-1">
                  {sources.map((url) => (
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
      })}

      {isLoading && <LoadingMessage />}
      {error && <div className="text-red-400">{error}</div>}

      <div ref={bottomRef} />
    </div>
  )
}
"use client"

import * as React from "react"

export type ChatMessage = {
  id: string
  role: "user" | "assistant"
  content: string,
  sources: Array<string>
}

export function useChat() {
  const [messages, setMessages] = React.useState<ChatMessage[]>([])
  const [isLoading, setIsLoading] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const conversationIdRef = React.useRef<string | null>(null)

  const sendMessage = React.useCallback(async (text: string) => {
    setError(null)
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", content: text, sources: [] },
    ])
    setIsLoading(true)

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: text, conversation_id: conversationIdRef.current }),
      })
      if (!res.ok) throw new Error(`Request failed (${res.status})`)

      const data: { response: string, sources: Array<string>, conversation_id:string } = await res.json()
      if (data.conversation_id){
        conversationIdRef.current = data.conversation_id
      }
      setMessages((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role: "assistant", content: data.response, sources: data.sources },
      ])
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong")
    } finally {
      setIsLoading(false)
    }
  }, [])

  {/* We can use it for a New Chat Button later */}
  const startNewConversation = React.useCallback(() => {
    conversationIdRef.current = null
    setMessages([])
    setError(null)
  }, [])

  return { messages, isLoading, error, sendMessage }
}
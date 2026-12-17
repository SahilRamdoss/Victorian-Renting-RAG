"use client"

import * as React from "react"

type Role = "human" | "ai"

export type ChatMessage = {
  id: string
  role: Role
  content: string
  sources: string[]
}

export type PastMessage = {
  id: Number
  role: Role
  content: string
  created_at: string
  sources: string[]
}

export function useChat() {
  const [messages, setMessages] = React.useState<ChatMessage[]>([])
  const [isLoading, setIsLoading] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const conversationIdRef = React.useRef<string | null>(null)
  const requestIdRef = React.useRef<number>(0)

  const sendMessage = React.useCallback(async (text: string) => {
    setError(null)
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "human", content: text, sources: [] },
    ])
    setIsLoading(true)
    const requestId = ++requestIdRef.current;

    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: text, conversation_id: conversationIdRef.current }),
      })

      if (!res.ok) throw new Error(`Request failed (${res.status})`)

      const data = await res.json()

      if (requestId !== requestIdRef.current) return

      if ("error_response" in data) {
        if (data.extra_data.conversation_id){
          conversationIdRef.current = data.extra_data.conversation_id
        }
        setMessages((prev) => [
          ...prev,
          { id: crypto.randomUUID(), role: "ai", content: data.error_reponse, sources: [] },          
        ])
      } else {
          if (data.conversation_id){
            conversationIdRef.current = data.conversation_id
          }
          setMessages((prev) => [
            ...prev,
            { id: crypto.randomUUID(), role: "ai", content: data.response, sources: data.sources },
          ])
      }

    } catch (err) {
      if (requestId != requestIdRef.current) return
      setError(err instanceof Error ? err.message : "Something went wrong")
    } finally {
      setIsLoading(false)
    }
  }, [])


  const startNewConversation = React.useCallback(() => {
    requestIdRef.current++
    conversationIdRef.current = null
    setMessages([])
    setError(null)
    setIsLoading(false)
  }, [])

  const loadPreviousChat = async (conversationId: string) => {

    setError(null)
    setIsLoading(true)
    const requestId = ++requestIdRef.current;
    try {
      const response = await fetch("api/pastConversation", {
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "body": JSON.stringify({
          "conversation_id": conversationId
        })
      })

      if (!response.ok) throw new Error(`Backend request failed: ${response.status}`)
      
      const data = await response.json()

      if (requestId !== requestIdRef.current) return

      if ("error_response" in data) {
        setMessages(()=> [
          { id: crypto.randomUUID(), role: "ai", content: data.error_reponse, sources: [] }
        ])
      } else {
        setMessages(
          (data as PastMessage[]).map((pastMessage) => ({
            id: crypto.randomUUID(),
            role: pastMessage.role,
            content: pastMessage.content,
            sources: pastMessage.sources
          }))
        )
      }

      conversationIdRef.current = conversationId

    } catch (err) {
      if (requestId !== requestIdRef.current) return
      setError(err instanceof Error ? err.message : "Something went wrong")
    } finally {
      setIsLoading(false)
    }
  }

  return { messages, isLoading, error, sendMessage, startNewConversation, loadPreviousChat }
}
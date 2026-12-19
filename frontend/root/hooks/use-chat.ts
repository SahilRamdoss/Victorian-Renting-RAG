"use client"

import * as React from "react"
import { useRouter } from "next/navigation"
import { sessionExpired } from "@/lib/auth-redirect"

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
  const [historyVersion, setHistoryVersion] = React.useState<number>(0)
  const router = useRouter()

  const refreshHistory = () => setHistoryVersion((version) => version + 1)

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

      if (res.status === 401) {
        await sessionExpired(router)
        return
      }

      if (!res.ok) {
        console.warn(`Request failed (${res.status})`)
        setError("Failed to send message to backend")
        return
      }

      const data = await res.json()

      if (requestId !== requestIdRef.current) return

      if (conversationIdRef.current === null){
        refreshHistory()
      }

      if ("error_response" in data) {
        if (data.extra_data.conversation_id){
          conversationIdRef.current = data.extra_data.conversation_id
        }
        setMessages((prev) => [
          ...prev,
          { id: crypto.randomUUID(), role: "ai", content: data.error_response, sources: [] },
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
  }, [router])


  const startNewConversation = React.useCallback(() => {
    requestIdRef.current++
    conversationIdRef.current = null
    setMessages([])
    setError(null)
    setIsLoading(false)
  }, [])

  const loadPreviousChat = React.useCallback(async (conversationId: string) => {

    setError(null)
    setIsLoading(true)
    const requestId = ++requestIdRef.current;
    try {
      const response = await fetch("/api/pastConversation", {
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "body": JSON.stringify({
          "conversation_id": conversationId
        })
      })

      if (response.status === 401) {
        await sessionExpired(router)
        return
      }

      if (!response.ok) {
        console.warn(`Backend request failed: ${response.status}`)
        setError("Failed to load previous message")
        return
      }

      const data = await response.json()

      if (requestId !== requestIdRef.current) return

      if ("error_response" in data) {
        setMessages(()=> [
          { id: crypto.randomUUID(), role: "ai", content: data.error_response, sources: [] }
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
      setError(err instanceof Error ? err.message : "Something went wrong when loading previous chat")
    } finally {
      setIsLoading(false)
    }
  }, [router])

  const deleteChat = React.useCallback(async (conversationId: string) => {
    setError(null)
    try {
      const response = await fetch("/api/deleteChat", {
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "body": JSON.stringify({
          "conversation_id": conversationId
        })
      })

      if (response.status === 401) {
        await sessionExpired(router)
        return
      }

      if (!response.ok) {
        console.warn(`Backend request failed: ${response.status}`)
        setError("Failed to delete chat in backend")
        return
      }

      if (conversationId == conversationIdRef.current) {
        conversationIdRef.current = null
        setMessages([])
      }

      refreshHistory()
    } catch(err) {
      setError(err instanceof Error ? err.message : "Something when wrong when deleting chat.")
    }
  },[router])

  return { messages, isLoading, error, historyVersion, sendMessage, startNewConversation, loadPreviousChat, deleteChat }
}
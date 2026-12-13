"use client"

import * as React from "react"
import { useChat } from "@/hooks/use-chat"

type ChatContextValue = ReturnType<typeof useChat>

const ChatContext = React.createContext<ChatContextValue | null>(null)

export function ChatProvider({children}: {children: React.ReactNode}) {
    const chat = useChat()
    return <ChatContext.Provider value={chat}> {children} </ChatContext.Provider>
}

export function useChatContext() {
    const ctx = React.useContext(ChatContext)

    if (!ctx) {
        throw new Error("useChatContext must be used within a ChatProvider")
    }

    return ctx
}
"use client"

import * as React from "react"

export type ConversationPointer = {
    conversationId: string
    title: string
}

export default function PastConversations() {
    const [pastConversations, setPastConversations] = React.useState<ConversationPointer[]>([])
    const [error, setError] = React.useState<String | null>(null)
    const [loading, setLoading] = React.useState<Boolean>(false)

    const getPastConversations = React.useCallback( async () => {
        setError(null)
        setLoading(true)

        try {
            const response = await fetch("/api/history", {
                "method": "POST",
                "headers": { "Content-Type" : "application/json"},
                "body": JSON.stringify({"user_id": 1})
            })

            if (!response.ok){
                console.warn(`Request failed: ${response.status}`)
                return
            }

            const data: { conversation_ids: Array<string>, titles: Array<string> } = await response.json()

            if (!data.conversation_ids) {
                return 
            }

            if (data.conversation_ids.length != data.titles.length) {
                throw new Error("Number of conversation ids and titles fetched for past conversations from backend differ.")
            }

            const new_convos: ConversationPointer[] = data.conversation_ids.map((id, index)=> {
                return {
                    "conversationId":id,
                    "title":data.titles[index]
                }
            })

            setPastConversations(new_convos)

        } catch (err){
            setError(err instanceof Error ? err.message : "something went wrong")
        } finally {
            setLoading(false)
        }
    }, [])


    return { pastConversations, error, loading, getPastConversations }
}
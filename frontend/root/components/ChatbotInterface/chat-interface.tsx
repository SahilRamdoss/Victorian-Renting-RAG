"use client"

import { useChatContext } from "@/hooks/chat-context"
import { ChatInput } from "@/components/ChatbotInterface/chat-input"
import { ChatMessages } from "@/components/ChatbotInterface/chat-messages"

export function ChatInterface() {
  const { messages, isLoading, error, sendMessage } = useChatContext()

  return (
    <section className="flex h-dvh w-full flex-col items-center bg-black">
      <div className="min-h-0 w-full flex-1 overflow-y-auto ps-10 pe-10 [scrollbar:thin] [scrollbar-color:#3f3f46_transparent]">
        <ChatMessages messages={messages} isLoading={isLoading} error={error} />
      </div>
      <div className="w-full pb-4">
        <ChatInput onSend={sendMessage} disabled={isLoading} />
        <footer className="mt-3 px-10 text-center text-xs text-zinc-500">
          Content from{" "}
          <a
            href="https://www.consumer.vic.gov.au"
            target="_blank"
            rel="noopener noreferrer"
            className="underline hover:text-zinc-300"
          >
            Consumer Affairs Victoria
          </a>
          , © State of Victoria (Consumer Affairs Victoria), licensed under{" "}
          <a
            href="https://creativecommons.org/licenses/by/4.0/"
            target="_blank"
            rel="noopener noreferrer"
            className="underline hover:text-zinc-300"
          >
            CC BY 4.0
          </a>
          . Content has been modified. Under no circumstances does it serve as legal advice or should be used as reference for any formal affairs.
        </footer>
      </div>
    </section>
  )
}
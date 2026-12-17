"use client"

import { Bot, Search, SquarePen, Trash2 } from "lucide-react"

import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarMenuAction,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarGroupLabel,
  SidebarGroupContent
} from "@/components/ui/sidebar"

import { useChatContext } from "@/hooks/chat-context"
import PastConversations from "@/hooks/get-history"
import * as React from "react"
import { Skeleton } from "../ui/skeleton"

type AppSidebarProps = {
  chatbotName: string
  user: {
    name: string
    avatar: string
  }
}

function getInitials(name: string) {
  return name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase()
}

export function AppSidebar({ chatbotName, user }: AppSidebarProps) {

  const { startNewConversation, loadPreviousChat, deleteChat } = useChatContext()
  const { pastConversations, error, loading, getPastConversations } = PastConversations()

  React.useEffect(() => {
    getPastConversations()
  }, [])

  React.useEffect(() => {
    if (error) console.log("Error fetching past conversations:", error)
  }, [error])

  const handleNewChat = () => {
    startNewConversation()
  }

  const handleSearch = () => {
    // PASS
  }

  const handleChatClick = (conversationId: string) => {
    loadPreviousChat(conversationId)
  }

  const handleChatDelete = (conversationId: string) => {
    deleteChat(conversationId)
  }

  return (
    <Sidebar>
      <SidebarHeader>
        {/* Chatbot name */}
        <div className="flex items-center gap-2 px-2 py-1.5">
          <div className="flex size-8 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
            <Bot className="size-4" />
          </div>
          <span className="truncate text-base font-semibold">{chatbotName}</span>
        </div>

        {/* New chat and search */}
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton onClick={handleNewChat} className="hover:cursor-pointer">
              <SquarePen />
              <span>New chat</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
          <SidebarMenuItem>
            <SidebarMenuButton onClick={handleSearch} className="hover:cursor-pointer">
              <Search />
              <span>Search chats</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Recents</SidebarGroupLabel>
          <SidebarGroupContent>
            {loading ? (
              <Skeleton className="h-6 w-full rounded-full" />
            ) : (
              <SidebarMenu>
                {pastConversations.map((conversation) => (
                  <SidebarMenuItem key={conversation.conversationId}>
                    <SidebarMenuButton className="hover:cursor-pointer" onClick={()=> handleChatClick(conversation.conversationId)}>
                      <span>{conversation.title}</span>
                    </SidebarMenuButton>
                    <SidebarMenuAction showOnHover onClick={() => handleChatDelete(conversation.conversationId)} aria-label="Delete conversation" className="hover:cursor-pointer">
                      <Trash2 />
                    </SidebarMenuAction>
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            )}
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      {/* User profile */}
      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg">
              <Avatar className="size-8 rounded-lg">
                <AvatarImage src={user.avatar} alt={user.name} />
                <AvatarFallback className="rounded-lg">
                  {getInitials(user.name)}
                </AvatarFallback>
              </Avatar>
              <span className="truncate font-medium">{user.name}</span>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
    </Sidebar>
  )
}
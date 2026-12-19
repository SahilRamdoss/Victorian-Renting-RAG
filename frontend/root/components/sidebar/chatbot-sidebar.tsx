"use client"

import { Bot, LogOut, Search, SquarePen, Trash2, X } from "lucide-react"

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
  SidebarGroupContent,
  SidebarInput
} from "@/components/ui/sidebar"

import { useChatContext } from "@/hooks/chat-context"
import PastConversations from "@/hooks/get-history"
import { UseAuth } from "@/hooks/use-auth"
import { useCurrentUser } from "@/hooks/use-current-user"
import * as React from "react"
import { Skeleton } from "../ui/skeleton"

type AppSidebarProps = {
  chatbotName: string
  user: {
    avatar: string
  }
}

const TRANSITION_DURATION = 300

function getInitials(name: string) {
  return name
    .split(" ")
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase()
}

export function AppSidebar({ chatbotName, user }: AppSidebarProps) {

  const { startNewConversation, loadPreviousChat, deleteChat, historyVersion } = useChatContext()
  const { pastConversations, error, loading, getPastConversations } = PastConversations()
  const { logout } = UseAuth()
  const { username } = useCurrentUser()
  const displayName = username ?? ""

  const [isLoggingOut, setIsLoggingOut] = React.useState(false)
  const [isSearching, setIsSearching] = React.useState(false)
  const [searchQuery, setSearchQuery] = React.useState("")
  const [deletingIds, setDeletingIds] = React.useState<string[]>([])

  const normalisedQuery = searchQuery.trim().toLowerCase()
  const filteredConversations = pastConversations.filter((conversation) =>
    conversation.title.toLowerCase().includes(normalisedQuery)
  )

  React.useEffect(() => {
    getPastConversations()
  }, [historyVersion])

  React.useEffect(() => {
    if (error) console.log("Error fetching past conversations:", error)
  }, [error])

  const handleNewChat = () => {
    startNewConversation()
  }

  const handleLogout = async () => {
    if (isLoggingOut) return
    setIsLoggingOut(true)
    // Clear the in-memory chat first so the next person to log in on this browser never sees it
    startNewConversation()
    await logout()
  }

  const handleSearch = () => {
    setIsSearching(true)
  }

  const handleSearchClose = () => {
    setIsSearching(false)
    setSearchQuery("")
  }

  const handleSearchKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") handleSearchClose()
  }

  const handleChatClick = (conversationId: string) => {
    loadPreviousChat(conversationId)
  }

  const handleChatDelete = (conversationId: string) => {
    setDeletingIds((ids) => [...ids, conversationId])

    setTimeout(async () => {
      try {
        await deleteChat(conversationId)
      } catch (deleteError) {
        console.log("Error deleting conversation:", deleteError)
        setDeletingIds((ids) => ids.filter((id) => id !== conversationId))
      }
    }, TRANSITION_DURATION)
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
            {isSearching ? (
              <>
                <SidebarInput
                  autoFocus
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  onKeyDown={handleSearchKeyDown}
                  placeholder="Search chats..."
                  aria-label="Search chats"
                  className="pr-8"
                />
                <SidebarMenuAction onClick={handleSearchClose} aria-label="Close search" className="hover:cursor-pointer">
                  <X />
                </SidebarMenuAction>
              </>
            ) : (
              <SidebarMenuButton onClick={handleSearch} className="hover:cursor-pointer">
                <Search />
                <span>Search chats</span>
              </SidebarMenuButton>
            )}
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>{normalisedQuery ? "Search results" : "Recents"}</SidebarGroupLabel>
          <SidebarGroupContent>
            {loading && pastConversations.length === 0 ? (
              <Skeleton className="h-6 w-full rounded-full" />
            ) : normalisedQuery && filteredConversations.length === 0 ? (
              <p className="px-2 py-1.5 text-sm text-muted-foreground">No chats found</p>
            ) : (
              <SidebarMenu>
                {filteredConversations.map((conversation) => {
                  const isDeleting = deletingIds.includes(conversation.conversationId)

                  return (
                    <SidebarMenuItem
                      key={conversation.conversationId}
                      className={`transition-all duration-300 animate-in fade-in slide-in-from-left-2 ${
                        isDeleting ? "pointer-events-none -mt-1 max-h-0 overflow-hidden opacity-0" : "max-h-8 opacity-100"
                      }`}
                    >
                      <SidebarMenuButton className="hover:cursor-pointer" onClick={()=> handleChatClick(conversation.conversationId)}>
                        <span>{conversation.title}</span>
                      </SidebarMenuButton>
                      <SidebarMenuAction showOnHover onClick={() => handleChatDelete(conversation.conversationId)} aria-label="Delete conversation" className="hover:cursor-pointer">
                        <Trash2 />
                      </SidebarMenuAction>
                    </SidebarMenuItem>
                  )
                })}
              </SidebarMenu>
            )}
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      {/* User profile */}
      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <div className="flex items-center gap-1">
              {/* Round log out button, to the left of the user's profile */}
              <button
                type="button"
                onClick={handleLogout}
                disabled={isLoggingOut}
                aria-label="Log out"
                title="Log out"
                className="flex size-9 shrink-0 items-center justify-center rounded-full text-sidebar-foreground transition-colors hover:cursor-pointer hover:bg-sidebar-accent hover:text-sidebar-accent-foreground disabled:pointer-events-none disabled:opacity-50"
              >
                <LogOut className="size-4" />
              </button>
              <SidebarMenuButton size="lg" className="flex-1">
                <Avatar className="size-8 rounded-lg">
                  <AvatarImage src={user.avatar} alt={displayName} />
                  <AvatarFallback className="rounded-lg">
                    {getInitials(displayName)}
                  </AvatarFallback>
                </Avatar>
                {username ? (
                  <span className="truncate font-medium">{username}</span>
                ) : (
                  <Skeleton className="h-4 w-24" />
                )}
              </SidebarMenuButton>
            </div>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
    </Sidebar>
  )
}
import { SidebarProvider, SidebarTrigger } from "@/components/ui/sidebar"
import { AppSidebar } from "@/components/sidebar/chatbot-sidebar"

export default function ChatLayout({ children }: { children: React.ReactNode }) {
  return (
    <SidebarProvider 
      style={
      {
        "--sidebar-width": "20rem",
        "--sidebar-width-mobile": "18rem",
      } as React.CSSProperties
    }>
      <AppSidebar
        chatbotName="My Chatbot"
        user={{ name: "Jane Doe", avatar: "/avatar.png" }}
      />
      <main className="flex-1">
        <SidebarTrigger />
        {children}
      </main>
    </SidebarProvider>
  )
}
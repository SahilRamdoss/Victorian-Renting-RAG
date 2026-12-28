// The one place that says where each route lives. Adjust these paths if your
// folders under app/api are named differently.
export { POST as chat } from "@/app/api/chat/route";
export { POST as conversationHistory } from "@/app/api/history/route";
export { POST as deleteChat } from "@/app/api/deleteChat/route";
export { POST as login } from "@/app/api/login/route";
export { POST as logout } from "@/app/api/logout/route";
export { GET as me } from "@/app/api/me/route";
export { POST as pastConversation } from "@/app/api/pastConversation/route";
export { POST as signup } from "@/app/api/signup/route";

// @vitest-environment jsdom
import "./setup";
import { render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { ChatInterface } from "@/components/ChatbotInterface/chat-interface";

const chat = vi.hoisted(() => ({
    messages: [] as unknown[],
    isLoading: false,
    error: null as string | null,
    sendMessage: vi.fn(),
}));
const seen = vi.hoisted(() => ({ input: {} as any, messages: {} as any }));

vi.mock("@/hooks/chat-context", () => ({ useChatContext: () => chat }));
vi.mock("@/components/ChatbotInterface/chat-input", () => ({
    ChatInput: (props: object) => { seen.input = props; return null; },
}));
vi.mock("@/components/ChatbotInterface/chat-messages", () => ({
    ChatMessages: (props: object) => { seen.messages = props; return null; },
}));

beforeEach(() => {
    chat.isLoading = false;
    chat.error = null;
});

it("passes the chat state to the message list and input", () => {
    chat.isLoading = true;
    chat.error = "boom";
    render(<ChatInterface />);
    expect(seen.messages).toMatchObject({ messages: chat.messages, isLoading: true, error: "boom" });
    expect(seen.input).toMatchObject({ onSend: chat.sendMessage, disabled: true });
});

it("credits the content source and says it is not legal advice", () => {
    render(<ChatInterface />);
    expect(screen.getByRole("link", { name: "CC BY 4.0" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Consumer Affairs Victoria" })).toBeTruthy();
    expect(screen.getByText(/legal advice/)).toBeTruthy();
});

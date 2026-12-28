// @vitest-environment jsdom
import { cleanup, render, renderHook, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ChatProvider, useChatContext } from "@/hooks/chat-context";
import { useChat } from "@/hooks/use-chat";

vi.mock("@/hooks/use-chat", () => ({ useChat: vi.fn(() => ({ marker: "shared chat" })) }));

afterEach(() => {
    cleanup();
    vi.clearAllMocks();
});

function Consumer({ id }: { id: string }) {
    const chat = useChatContext() as unknown as { marker: string };
    return <p data-testid={id}>{chat.marker}</p>;
}

it("shares one chat state with every consumer", () => {
    render(<ChatProvider><Consumer id="a" /><Consumer id="b" /></ChatProvider>);
    expect(screen.getByTestId("a").textContent).toBe("shared chat");
    expect(screen.getByTestId("b").textContent).toBe("shared chat");
    expect(useChat).toHaveBeenCalledTimes(1);
});

it("throws outside a provider", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => renderHook(() => useChatContext())).toThrow("within a ChatProvider");
});

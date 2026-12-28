// @vitest-environment jsdom
import "./setup";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { ChatInput } from "@/components/ChatbotInterface/chat-input";

// Plain elements in place of the UI primitives, so only ChatInput is under test.
vi.mock("@/components/ui/input-group", () => ({
    InputGroup: (props: ComponentProps<"div">) => <div {...props} />,
    InputGroupAddon: ({ children }: ComponentProps<"div">) => <div>{children}</div>,
    InputGroupButton: ({ size, variant, ...props }: Record<string, unknown>) => <button {...props} />,
    InputGroupTextarea: (props: ComponentProps<"textarea">) => <textarea {...props} />,
}));

function setup(disabled = false) {
    const onSend = vi.fn();
    render(<ChatInput onSend={onSend} disabled={disabled} />);
    return {
        onSend,
        user: userEvent.setup(),
        box: screen.getByPlaceholderText<HTMLTextAreaElement>("Ask anything"),
        send: screen.getByRole<HTMLButtonElement>("button", { name: "Send" }),
    };
}

describe("ChatInput", () => {
    it("sends trimmed text on click and clears the box", async () => {
        const { user, box, send, onSend } = setup();
        await user.type(box, "  What is a bond?  ");
        await user.click(send);
        expect(onSend).toHaveBeenCalledWith("What is a bond?");
        expect(box.value).toBe("");
    });

    it("sends on Enter", async () => {
        const { user, box, onSend } = setup();
        await user.type(box, "hi{Enter}");
        expect(onSend).toHaveBeenCalledTimes(1);
    });

    it("adds a new line on Shift+Enter", async () => {
        const { user, box, onSend } = setup();
        await user.type(box, "a{Shift>}{Enter}{/Shift}b");
        expect(box.value).toBe("a\nb");
        expect(onSend).not.toHaveBeenCalled();
    });

    it("cannot send blank text", async () => {
        const { user, box, send, onSend } = setup();
        await user.type(box, "   {Enter}");
        expect(send.disabled).toBe(true);
        expect(onSend).not.toHaveBeenCalled();
    });

    it("keeps the draft while disabled", async () => {
        const { user, box, onSend } = setup(true);
        await user.type(box, "next question{Enter}");
        expect(onSend).not.toHaveBeenCalled();
        expect(box.value).toBe("next question");
    });

    it("does not send while an input method is composing", () => {
        const { box, onSend } = setup();
        fireEvent.change(box, { target: { value: "にほん" } });
        fireEvent.keyDown(box, { key: "Enter", isComposing: true });
        expect(onSend).not.toHaveBeenCalled();
    });
});

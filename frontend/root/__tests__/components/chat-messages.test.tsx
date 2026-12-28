// @vitest-environment jsdom
import "./setup";
import { act, render, screen } from "@testing-library/react";
import type { ComponentProps } from "react";
import { describe, expect, it, vi } from "vitest";
import { ChatMessages } from "@/components/ChatbotInterface/chat-messages";

type Props = ComponentProps<typeof ChatMessages>;
type Message = Props["messages"][number];

const message = (over: Partial<Message>) =>
    ({ id: "1", role: "ai", content: "", sources: [], ...over }) as Message;

const show = (props: Partial<Props> = {}) =>
    render(<ChatMessages messages={[]} isLoading={false} error={null} {...props} />);

describe("ChatMessages", () => {
    it("shows the user's text literally and renders answers as Markdown", () => {
        const { container } = show({ messages: [
            message({ id: "1", role: "human", content: "**not bold**" }),
            message({ id: "2", content: "This is **bold**" }),
        ] });
        expect(screen.getByText("**not bold**")).toBeTruthy();
        expect(container.querySelector("strong")?.textContent).toBe("bold");
    });

    it("does not execute HTML or script links from an answer", () => {
        const { container } = show({ messages: [
            message({ content: '<img src=x onerror="alert(1)"> [click](javascript:alert(1))' }),
        ] });
        expect(container.querySelector("img")).toBeNull();
        expect(container.querySelector("a")?.getAttribute("href") ?? "").not.toContain("javascript:");
    });

    it.each([
        ["https://www.consumer.vic.gov.au/housing/renting/paying-bond", "Paying bond"],
        ["https://www.consumer.vic.gov.au/housing/repairs/", "Repairs"],
    ])("labels the source %s", (url, label) => {
        show({ messages: [message({ sources: [url] })] });
        const link = screen.getByRole("link", { name: label });
        expect(link.getAttribute("href")).toBe(url);
        expect(link.getAttribute("target")).toBe("_blank");
        expect(link.getAttribute("rel")).toContain("noopener");
    });

    it("has no Sources heading without sources", () => {
        show({ messages: [message({ content: "answer" })] });
        expect(screen.queryByText("Sources")).toBeNull();
    });

    it("ignores blank sources", () => {
        show({ messages: [message({ content: "Sorry", sources: [""] })] });
        expect(screen.queryByText("Sources")).toBeNull();
    });

    it("cycles through loading messages", () => {
        vi.useFakeTimers();
        show({ isLoading: true });
        expect(screen.getByText("Triangulating…")).toBeTruthy();
        act(() => vi.advanceTimersByTime(2500));
        expect(screen.getByText("Digging through the details…")).toBeTruthy();
        act(() => vi.advanceTimersByTime(2500 * 4));
        expect(screen.getByText("Triangulating…")).toBeTruthy();
    });

    it("shows an error", () => {
        show({ error: "Something broke" });
        expect(screen.getByText("Something broke")).toBeTruthy();
    });

    it("scrolls to the newest message", () => {
        const scroll = vi.mocked(Element.prototype.scrollIntoView);
        scroll.mockClear();
        const view = show();
        view.rerender(<ChatMessages messages={[message({})]} isLoading={false} error={null} />);
        expect(scroll).toHaveBeenCalledTimes(2);
    });
});

// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import PastConversations from "@/hooks/get-history";
import { sessionExpired } from "@/lib/auth-redirect";
import { reply } from "./helpers";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/auth-redirect", () => ({ sessionExpired: vi.fn() }));

const fetchMock = vi.fn();
const LIST = { conversation_ids: ["b", "a"], titles: ["Newer", "Older"] };
const POINTERS = [{ conversationId: "b", title: "Newer" }, { conversationId: "a", title: "Older" }];

beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(console, "warn").mockImplementation(() => {});
});

afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});

async function load(response: Response) {
    fetchMock.mockResolvedValue(response);
    const { result } = renderHook(() => PastConversations());
    await act(() => result.current.getPastConversations());
    return result;
}

describe("useConversationHistory", () => {
    it("starts empty and does not fetch by itself", () => {
        const { result } = renderHook(() => PastConversations());
        expect(result.current.pastConversations).toEqual([]);
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it("pairs ids with titles, keeping the order", async () => {
        const result = await load(reply(LIST));
        expect(fetchMock).toHaveBeenCalledWith("/api/history", { method: "POST" });
        expect(result.current.pastConversations).toEqual(POINTERS);
        expect(result.current.loading).toBe(false);
        expect(result.current.error).toBeNull();
    });

    it("is loading while the request is in flight", async () => {
        let finish!: (r: Response) => void;
        fetchMock.mockReturnValue(new Promise<Response>((resolve) => { finish = resolve; }));
        const { result } = renderHook(() => PastConversations());

        let pending!: Promise<void>;
        act(() => { pending = result.current.getPastConversations(); });
        expect(result.current.loading).toBe(true);

        await act(async () => { finish(reply(LIST)); await pending; });
        expect(result.current.loading).toBe(false);
    });

    it("redirects when the session has expired", async () => {
        const result = await load(reply({}, 401));
        expect(sessionExpired).toHaveBeenCalledWith(router);
        expect(result.current.loading).toBe(false);
    });

    it("keeps the current list when a refresh fails", async () => {
        const result = await load(reply(LIST));
        fetchMock.mockResolvedValue(reply({}, 500));
        await act(() => result.current.getPastConversations());
        expect(result.current.pastConversations).toEqual(POINTERS);
    });

    it("reports mismatched ids and titles", async () => {
        const result = await load(reply({ conversation_ids: ["a"], titles: [] }));
        expect(result.current.error).toContain("differ");
        expect(result.current.pastConversations).toEqual([]);
    });

    it("reports a network failure and clears it on the next success", async () => {
        fetchMock.mockRejectedValueOnce(new Error("offline")).mockResolvedValue(reply(LIST));
        const { result } = renderHook(() => PastConversations());
        await act(() => result.current.getPastConversations());
        expect(result.current.error).toBe("offline");
        await act(() => result.current.getPastConversations());
        expect(result.current.error).toBeNull();
    });

    it("reports an error when the server rejects the request", async () => {
        const result = await load(reply({ error: "Backend error" }, 500));
        expect(result.current.error).toBeTruthy();
    });
});
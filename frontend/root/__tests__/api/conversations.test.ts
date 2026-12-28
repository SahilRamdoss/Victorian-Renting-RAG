import { beforeEach, describe, expect, it, vi } from "vitest";
import { backendFetch } from "@/lib/backend";
import { backendReply, RATE_LIMITED, request } from "./helpers";
import { conversationHistory, deleteChat, pastConversation } from "./routes";

vi.mock("@/lib/backend", () => ({ backendFetch: vi.fn(), forwardSetCookie: vi.fn() }));
const fetchMock = vi.mocked(backendFetch);

beforeEach(() => {
    vi.resetAllMocks();
});

describe("POST /api/conversation_history", () => {
    it("returns the list and sends no user id", async () => {
        const list = { user_id: 1, conversation_ids: ["c1"], titles: ["Bonds"] };
        fetchMock.mockResolvedValue(backendReply(list));
        const req = request({ user_id: 99 });

        const res = await conversationHistory(req);

        expect(await res.json()).toEqual(list);
        expect(fetchMock).toHaveBeenCalledWith(req, "/conversation_history", { method: "POST" });
    });

    it("passes on a backend error", async () => {
        fetchMock.mockResolvedValue(backendReply({ detail: "Not authenticated" }, 401));
        const res = await conversationHistory(request());
        expect(res.status).toBe(401);
        expect(await res.json()).toEqual({ error: "Not authenticated" });
    });

    it("returns 502 when the backend is unreachable", async () => {
        fetchMock.mockRejectedValue(new Error("ECONNREFUSED"));
        expect((await conversationHistory(request())).status).toBe(502);
    });

    it("does not show internal error details to the browser", async () => {
        vi.spyOn(console, "error").mockImplementation(() => {});
        fetchMock.mockRejectedValue(new Error("connect ECONNREFUSED 10.0.0.5:8000"));
        const res = await conversationHistory(request());
        expect((await res.json()).error).not.toContain("10.0.0.5");
    });
});

describe.each([
    ["pastConversation", pastConversation, "/pastConversation"],
    ["deleteChat", deleteChat, "/deleteChat"],
])("POST /api/%s validation", (_name, handler, path) => {
    it("forwards only the conversation id", async () => {
        fetchMock.mockResolvedValue(backendReply([]));
        await handler(request({ conversation_id: "c1", user_id: 99 }));
        const [, calledPath, init] = fetchMock.mock.calls[0];
        expect(calledPath).toBe(path);
        expect(JSON.parse(init!.body as string)).toEqual({ conversation_id: "c1" });
    });

    it.each([{}, { conversation_id: "" }, { conversation_id: "  " }, { conversation_id: 7 }])(
        "rejects %j", async (body) => {
            expect((await handler(request(body))).status).toBe(400);
            expect(fetchMock).not.toHaveBeenCalled();
        });

    it("rejects invalid JSON", async () => {
        expect((await handler(request("{nope"))).status).toBe(400);
    });

    it("returns 502 when the backend is unreachable", async () => {
        fetchMock.mockRejectedValue(new Error("ECONNREFUSED"));
        expect((await handler(request({ conversation_id: "c1" }))).status).toBe(502);
    });

    it("answers 400, not a crash, for a JSON body of null", async () => {
        expect((await handler(request("null"))).status).toBe(400);
    });
});

describe("pastConversation responses", () => {
    it("returns the messages", async () => {
        const messages = [{ id: 1, role: "human", content: "hi", sources: [] }];
        fetchMock.mockResolvedValue(backendReply(messages));
        const res = await pastConversation(request({ conversation_id: "c1" }));
        expect(await res.json()).toEqual(messages);
    });

    it("passes on a backend error", async () => {
        fetchMock.mockResolvedValue(backendReply("oops", 500));
        const res = await pastConversation(request({ conversation_id: "c1" }));
        expect(res.status).toBe(500);
        expect(await res.json()).toEqual({ error: "Backend error" });
    });
});

describe("deleteChat responses", () => {
    it("returns an empty 204", async () => {
        fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
        const res = await deleteChat(request({ conversation_id: "c1" }));
        expect(res.status).toBe(204);
        expect(await res.text()).toBe("");
    });

    it("hides the backend's error details", async () => {
        const log = vi.spyOn(console, "error").mockImplementation(() => {});
        fetchMock.mockResolvedValue(backendReply({ detail: "Conversation not found" }, 404));
        const res = await deleteChat(request({ conversation_id: "c1" }));
        expect(res.status).toBe(404);
        expect(await res.json()).toEqual({ error: "Could not delete the chat" });
        expect(log).toHaveBeenCalled();
        log.mockRestore();
    });
});

describe.each([
    ["history", conversationHistory],
    ["pastConversation", pastConversation],
])("POST /api/%s rate limit", (_name, handler) => {
    it("shows the rate limit message", async () => {
        fetchMock.mockResolvedValue(backendReply(RATE_LIMITED, 429));
        const res = await handler(request({ conversation_id: "c1" }));
        expect(res.status).toBe(429);
        expect(await res.json()).toEqual({ error: RATE_LIMITED.response });
    });
});

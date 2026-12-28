import { beforeEach, describe, expect, it, vi } from "vitest";
import { backendFetch } from "@/lib/backend";
import { backendReply, RATE_LIMITED, request } from "./helpers";
import { chat } from "./routes";

vi.mock("@/lib/backend", () => ({ backendFetch: vi.fn(), forwardSetCookie: vi.fn() }));
const fetchMock = vi.mocked(backendFetch);

const sentBody = () => JSON.parse(fetchMock.mock.calls[0][2]!.body as string);

beforeEach(() => {
    vi.resetAllMocks();
    fetchMock.mockResolvedValue(backendReply({ response: "An answer", conversation_id: "c1" }));
});

describe("POST /api/chat", () => {
    it("forwards the question and returns the backend's answer", async () => {
        const req = request({ query: "What is a bond?", conversation_id: "c1" });
        const res = await chat(req);

        expect(res.status).toBe(200);
        expect(await res.json()).toEqual({ response: "An answer", conversation_id: "c1" });
        expect(fetchMock).toHaveBeenCalledWith(req, "/chat", expect.objectContaining({ method: "POST" }));
        expect(sentBody()).toEqual({ query: "What is a bond?", conversation_id: "c1" });
    });

    it.each([undefined, "", 42])("sends a null conversation_id for %j", async (conversation_id) => {
        await chat(request({ query: "hi", conversation_id }));
        expect(sentBody().conversation_id).toBeNull();
    });

    it("does not forward extra fields", async () => {
        await chat(request({ query: "hi", user_id: 99 }));
        expect(sentBody()).toEqual({ query: "hi", conversation_id: null });
    });

    it.each([{}, { query: "" }, { query: "   " }, { query: 5 }])("rejects %j", async (body) => {
        const res = await chat(request(body));
        expect(res.status).toBe(400);
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it("rejects invalid JSON", async () => {
        const res = await chat(request("{nope"));
        expect(res.status).toBe(400);
        expect(await res.json()).toEqual({ error: "Invalid JSON" });
    });

    it.each([
        [401, { detail: "Not authenticated" }, "Not authenticated"],
        [422, { detail: [{ msg: "bad uuid" }] }, "Backend error"],
        [500, "<html>oops</html>", "Backend error"],
    ])("passes on status %i", async (status, body, error) => {
        fetchMock.mockResolvedValue(backendReply(body, status));
        const res = await chat(request({ query: "hi" }));
        expect(res.status).toBe(status);
        expect(await res.json()).toEqual({ error });
    });

    it("returns 502 when the backend is unreachable", async () => {
        fetchMock.mockRejectedValue(new Error("ECONNREFUSED"));
        const res = await chat(request({ query: "hi" }));
        expect(res.status).toBe(502);
        expect(await res.json()).toEqual({ error: "Could not reach the chatbot backend" });
    });

    it("answers 400, not a crash, for a JSON body of null", async () => {
        const res = await chat(request("null"));
        expect(res.status).toBe(400);
    });

    it("keeps the rate limit message", async () => {
        fetchMock.mockResolvedValue(backendReply(RATE_LIMITED, 429));
        const res = await chat(request({ query: "hi" }));
        expect((await res.json()).error).toBe(RATE_LIMITED.response);
    });
});

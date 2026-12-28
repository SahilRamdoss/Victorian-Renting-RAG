import { beforeEach, describe, expect, it, vi } from "vitest";
import { backendFetch, forwardSetCookie } from "@/lib/backend";
import { backendReply, RATE_LIMITED, request } from "./helpers";
import { login, logout, me, signup } from "./routes";

vi.mock("@/lib/backend", () => ({ backendFetch: vi.fn(), forwardSetCookie: vi.fn() }));
const fetchMock = vi.mocked(backendFetch);
const forwardMock = vi.mocked(forwardSetCookie);

const CREDS = { username: "alice", password: "correct horse" };

beforeEach(() => {
    vi.resetAllMocks();
    forwardMock.mockImplementation((_from, to) => to);
});

describe.each([
    ["login", login, "/login", 200],
    ["signup", signup, "/signup", 201],
])("POST /api/%s", (_name, handler, path, okStatus) => {
    it("forwards the credentials and the session cookie", async () => {
        const reply = backendReply({ username: "alice" }, okStatus);
        fetchMock.mockResolvedValue(reply);

        const res = await handler(request({ ...CREDS, role: "admin" }));

        expect(res.status).toBe(okStatus);
        expect(await res.json()).toEqual({ username: "alice" });
        const [, calledPath, init] = fetchMock.mock.calls[0];
        expect(calledPath).toBe(path);
        expect(JSON.parse(init!.body as string)).toEqual(CREDS);
        expect(forwardMock).toHaveBeenCalledWith(reply, res);
    });

    it("sends the password exactly as typed", async () => {
        fetchMock.mockResolvedValue(backendReply({}, okStatus));
        await handler(request({ username: "alice", password: "  spaced  " }));
        expect(JSON.parse(fetchMock.mock.calls[0][2]!.body as string).password).toBe("  spaced  ");
    });

    it.each([
        {}, { username: "alice" }, { password: "x" },
        { username: " ", password: "x" }, { username: "alice", password: " " },
        { username: 1, password: 2 },
    ])("rejects %j", async (body) => {
        const res = await handler(request(body));
        expect(res.status).toBe(400);
        expect(fetchMock).not.toHaveBeenCalled();
    });

    it("rejects invalid JSON", async () => {
        expect((await handler(request("{nope"))).status).toBe(400);
    });

    it.each([
        [401, "Invalid Username or Password."],
        [409, "Account with Username already exists"],
    ])("passes on a %i and sets no cookie", async (status, detail) => {
        fetchMock.mockResolvedValue(backendReply({ detail }, status));
        const res = await handler(request(CREDS));
        expect(res.status).toBe(status);
        expect(await res.json()).toEqual({ error: detail });
        expect(forwardMock).not.toHaveBeenCalled();
    });

    it("returns 502 when the backend is unreachable", async () => {
        fetchMock.mockRejectedValue(new Error("ECONNREFUSED"));
        expect((await handler(request(CREDS))).status).toBe(502);
    });

    it("answers 400, not a crash, for a JSON body of null", async () => {
        expect((await handler(request("null"))).status).toBe(400);
    });

    it("keeps the rate limit message", async () => {
        fetchMock.mockResolvedValue(backendReply(RATE_LIMITED, 429));
        const res = await handler(request(CREDS));
        expect((await res.json()).error).toBe(RATE_LIMITED.response);
    });
});

describe("POST /api/logout", () => {
    it("calls the backend and forwards the cookie removal", async () => {
        const reply = backendReply({ ok: true });
        fetchMock.mockResolvedValue(reply);
        const req = request();

        const res = await logout(req);

        expect(await res.json()).toEqual({ ok: true });
        expect(fetchMock).toHaveBeenCalledWith(req, "/logout", { method: "POST" });
        expect(forwardMock).toHaveBeenCalledWith(reply, res);
    });

    it("returns 502 when the backend is unreachable", async () => {
        fetchMock.mockRejectedValue(new Error("ECONNREFUSED"));
        expect((await logout(request())).status).toBe(502);
    });

    it("does not report success when the backend fails", async () => {
        fetchMock.mockResolvedValue(backendReply({ detail: "redis down" }, 500));
        expect((await logout(request())).status).toBe(500);
    });
});

describe("GET /api/me", () => {
    it.each([
        [200, { user_id: 1, username: "alice" }],
        [401, { detail: "Not authenticated" }],
    ])("passes on status %i and its body", async (status, body) => {
        fetchMock.mockResolvedValue(backendReply(body, status));
        const req = request(undefined, "GET");
        const res = await me(req);
        expect(res.status).toBe(status);
        expect(await res.json()).toEqual(body);
        expect(fetchMock).toHaveBeenCalledWith(req, "/me");
    });

    it("returns 502 when the backend is unreachable", async () => {
        fetchMock.mockRejectedValue(new Error("ECONNREFUSED"));
        expect((await me(request(undefined, "GET"))).status).toBe(502);
    });
});

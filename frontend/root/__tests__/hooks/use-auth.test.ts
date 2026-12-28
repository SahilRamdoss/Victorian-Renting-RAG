// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { UseAuth } from "@/hooks/use-auth";
import { requestLogout } from "@/lib/auth-redirect";
import { reply } from "./helpers";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/auth-redirect", () => ({ LOGIN_PATH: "/auth", requestLogout: vi.fn() }));

const fetchMock = vi.fn();

beforeEach(() => {
    vi.resetAllMocks();
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});

describe.each([
    ["login", "/api/login", "Failed to log in", "Could not login to website."],
    ["signup", "/api/signup", "Failed to sign up", "Could not signup to website."],
] as const)("%s", (action, url, fallback, offline) => {
    async function run() {
        const hook = renderHook(() => UseAuth());
        await act(() => hook.result.current[action]("alice", "pw"));
        return hook.result;
    }

    it("sends the credentials, then goes to the chat", async () => {
        fetchMock.mockResolvedValue(reply({ username: "alice" }));
        const result = await run();

        const [calledUrl, init] = fetchMock.mock.calls[0];
        expect(calledUrl).toBe(url);
        expect(JSON.parse(init.body)).toEqual({ username: "alice", password: "pw" });
        expect(router.push).toHaveBeenCalledWith("/chat");
        expect(router.refresh).toHaveBeenCalled();
        expect(result.current.error).toBeNull();
        // Stays loading so the form cannot be resubmitted while navigating.
        expect(result.current.isLoading).toBe(true);
    });

    it("shows the server's error and stays on the page", async () => {
        fetchMock.mockResolvedValue(reply({ error: "Nope" }, 401));
        const result = await run();
        expect(result.current.error).toBe("Nope");
        expect(result.current.isLoading).toBe(false);
        expect(router.push).not.toHaveBeenCalled();
    });

    it("falls back to a default message", async () => {
        fetchMock.mockResolvedValue(reply("<html>", 500));
        expect((await run()).current.error).toBe(fallback);
    });

    it("handles a network failure", async () => {
        fetchMock.mockRejectedValue(new Error("offline"));
        const result = await run();
        expect(result.current.error).toBe(offline);
        expect(result.current.isLoading).toBe(false);
    });
});

it("clearError removes the message", async () => {
    fetchMock.mockResolvedValue(reply({ error: "Nope" }, 401));
    const { result } = renderHook(() => UseAuth());
    await act(() => result.current.login("a", "b"));
    act(() => result.current.clearError());
    expect(result.current.error).toBeNull();
});

it("logout signs out before going to the login page", async () => {
    const order: string[] = [];
    vi.mocked(requestLogout).mockImplementation(async () => { order.push("logout"); });
    router.push.mockImplementation((path: string) => order.push(path));

    const { result } = renderHook(() => UseAuth());
    await act(() => result.current.logout());

    expect(order).toEqual(["logout", "/auth"]);
    expect(router.refresh).toHaveBeenCalled();
});

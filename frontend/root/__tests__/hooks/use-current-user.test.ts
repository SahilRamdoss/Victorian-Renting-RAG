// @vitest-environment jsdom
import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useCurrentUser } from "@/hooks/use-current-user";
import { sessionExpired } from "@/lib/auth-redirect";
import { reply } from "./helpers";

const router = vi.hoisted(() => ({ push: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/auth-redirect", () => ({ sessionExpired: vi.fn() }));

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

it("loads the username once", async () => {
    fetchMock.mockResolvedValue(reply({ user_id: 1, username: "alice" }));
    const { result, rerender } = renderHook(() => useCurrentUser());
    expect(result.current.username).toBeNull();
    await waitFor(() => expect(result.current.username).toBe("alice"));
    rerender();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith("/api/me");
});

it("redirects when the session has expired", async () => {
    fetchMock.mockResolvedValue(reply({}, 401));
    const { result } = renderHook(() => useCurrentUser());
    await waitFor(() => expect(sessionExpired).toHaveBeenCalledWith(router));
    expect(result.current.username).toBeNull();
});

it("stays signed in on a server error", async () => {
    fetchMock.mockResolvedValue(reply({}, 502));
    const { result } = renderHook(() => useCurrentUser());
    await waitFor(() => expect(console.warn).toHaveBeenCalled());
    expect(result.current.username).toBeNull();
    expect(sessionExpired).not.toHaveBeenCalled();
});

it("logs a network failure without throwing", async () => {
    fetchMock.mockRejectedValue(new Error("offline"));
    renderHook(() => useCurrentUser());
    await waitFor(() => expect(console.error).toHaveBeenCalledWith("offline"));
});

it("ignores a reply that arrives after unmounting", async () => {
    let finish!: (r: Response) => void;
    fetchMock.mockReturnValue(new Promise<Response>((resolve) => { finish = resolve; }));
    const { result, unmount } = renderHook(() => useCurrentUser());
    unmount();
    await act(async () => finish(reply({ user_id: 1, username: "alice" })));
    expect(result.current.username).toBeNull();
});

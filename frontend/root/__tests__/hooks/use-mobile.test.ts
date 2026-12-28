// @vitest-environment jsdom
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useIsMobile } from "@/hooks/use-mobile";

// jsdom has no matchMedia, so provide a minimal one.
let onChange: (() => void) | undefined;
const remove = vi.fn();

beforeEach(() => {
    onChange = undefined;
    vi.stubGlobal("matchMedia", vi.fn(() => ({
        addEventListener: (_: string, listener: () => void) => { onChange = listener; },
        removeEventListener: remove,
    })));
});

afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});

const setWidth = (width: number) => vi.stubGlobal("innerWidth", width);

it.each([[375, true], [767, true], [768, false], [1280, false]])(
    "width %i -> mobile: %s", (width, expected) => {
        setWidth(width);
        expect(renderHook(() => useIsMobile()).result.current).toBe(expected);
        expect(window.matchMedia).toHaveBeenCalledWith("(max-width: 767px)");
    });

it("updates when the breakpoint is crossed", () => {
    setWidth(1280);
    const { result } = renderHook(() => useIsMobile());
    setWidth(375);
    act(() => onChange!());
    expect(result.current).toBe(true);
});

it("removes its listener on unmount", () => {
    renderHook(() => useIsMobile()).unmount();
    expect(remove).toHaveBeenCalledWith("change", onChange);
});

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
    cleanup();
    vi.useRealTimers();
});

// jsdom does not implement scrolling.
Element.prototype.scrollIntoView = vi.fn();

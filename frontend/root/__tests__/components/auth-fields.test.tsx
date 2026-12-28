// @vitest-environment jsdom
/// <reference types="vite/client" />
import "./setup";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps, ComponentType } from "react";
import { describe, expect, it, vi } from "vitest";

// Found by file name, so it works whichever folder under components/ they are in.
function load<P>(modules: Record<string, unknown>): ComponentType<P> {
    return (Object.values(modules)[0] as { default: ComponentType<P> }).default;
}

const AuthButton = load<ComponentProps<"button"> & { buttonText: string; loading?: boolean }>(
    import.meta.glob("../../components/**/auth-button.tsx", { eager: true }));
const AuthInput = load<ComponentProps<"input"> & { label: string; error?: string }>(
    import.meta.glob("../../components/**/auth-input.tsx", { eager: true }));

describe("AuthButton", () => {
    it("is an enabled submit button by default", () => {
        render(<AuthButton buttonText="Log in" />);
        const button = screen.getByRole<HTMLButtonElement>("button", { name: "Log in" });
        expect(button.type).toBe("submit");
        expect(button.disabled).toBe(false);
        expect(button.hasAttribute("aria-busy")).toBe(false);
    });

    it.each([{ loading: true }, { disabled: true }])("cannot be clicked when %j", async (props) => {
        const onClick = vi.fn();
        render(<AuthButton buttonText="Go" onClick={onClick} {...props} />);
        await userEvent.click(screen.getByRole("button"));
        expect(onClick).not.toHaveBeenCalled();
    });

    it("announces that it is busy while loading", () => {
        render(<AuthButton buttonText="Go" loading />);
        expect(screen.getByRole("button").getAttribute("aria-busy")).toBe("true");
    });

    it("keeps extra class names and type", () => {
        render(<AuthButton buttonText="Go" type="button" className="mt-1" />);
        const button = screen.getByRole<HTMLButtonElement>("button");
        expect(button.type).toBe("button");
        expect(button.classList.contains("mt-1")).toBe(true);
    });
});

describe("AuthInput", () => {
    it("connects the label to the input", () => {
        render(<AuthInput label="Username" name="username" />);
        const input = screen.getByLabelText<HTMLInputElement>("Username");
        expect(input.type).toBe("text");
        expect(input.hasAttribute("aria-invalid")).toBe(false);
    });

    it("gives two inputs different ids", () => {
        render(<><AuthInput label="One" /><AuthInput label="Two" /></>);
        expect(screen.getByLabelText("One").id).not.toBe(screen.getByLabelText("Two").id);
    });

    it("describes the input with its error", () => {
        render(<AuthInput label="Password" id="pw" error="Too short" />);
        const input = screen.getByLabelText("Password");
        expect(input.getAttribute("aria-invalid")).toBe("true");
        expect(input.getAttribute("aria-describedby")).toBe("pw-error");
        expect(screen.getByText("Too short").id).toBe("pw-error");
    });
});

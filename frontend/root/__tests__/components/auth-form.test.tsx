// @vitest-environment jsdom
/// <reference types="vite/client" />
import "./setup";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentType } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const auth = vi.hoisted(() => ({
    isLoading: false,
    error: null as string | null,
    login: vi.fn(),
    signup: vi.fn(),
    clearError: vi.fn(),
}));
vi.mock("@/hooks/use-auth", () => ({ UseAuth: () => auth }));

const AuthForm = (Object.values(import.meta.glob("../../components/**/auth-form.tsx", { eager: true }))[0] as
    { default: ComponentType }).default;

beforeEach(() => {
    vi.clearAllMocks();
    auth.isLoading = false;
    auth.error = null;
});

function setup() {
    const user = userEvent.setup();
    render(<AuthForm />);
    const type = (label: string, value: string) => user.type(screen.getByLabelText(label), value);
    const click = (name: string) => user.click(screen.getByRole("button", { name }));
    return { user, type, click };
}

describe("log in", () => {
    it("submits the username and password", async () => {
        const { type, click } = setup();
        await type("Username", "alice");
        await type("Password", "pw");
        await click("Log in");
        expect(auth.login).toHaveBeenCalledWith("alice", "pw");
        expect(auth.signup).not.toHaveBeenCalled();
    });

    it("does not submit with empty fields", async () => {
        const { click } = setup();
        await click("Log in");
        expect(auth.login).not.toHaveBeenCalled();
    });

    it("shows the server error and clears it when the user types", async () => {
        auth.error = "Invalid Username or Password.";
        const { type } = setup();
        expect(screen.getByRole("alert").textContent).toContain("Invalid Username or Password.");
        await type("Password", "x");
        expect(auth.clearError).toHaveBeenCalled();
    });

    it("blocks a second submission while loading", async () => {
        auth.isLoading = true;
        const { type } = setup();
        await type("Username", "alice");
        await type("Password", "pw{Enter}");
        expect(auth.login).not.toHaveBeenCalled();
    });
});

describe("sign up", () => {
    async function signUp(password: string, confirm: string) {
        const helpers = setup();
        await helpers.click("Sign up");           // switch mode
        await helpers.type("Username", "alice");
        await helpers.type("Password", password);
        await helpers.type("Confirm password", confirm);
        await helpers.click("Sign up");           // submit
        return helpers;
    }

    it("submits when the passwords are valid", async () => {
        await signUp("12345678", "12345678");
        expect(auth.signup).toHaveBeenCalledWith("alice", "12345678");
        expect(auth.login).not.toHaveBeenCalled();
    });

    it("requires at least 8 characters", async () => {
        await signUp("1234567", "1234567");
        expect(screen.getByText("Use at least 8 characters.")).toBeTruthy();
        expect(auth.signup).not.toHaveBeenCalled();
    });

    it("requires matching passwords, and hides the message once edited", async () => {
        const { type } = await signUp("12345678", "12345679");
        expect(screen.getByText("Passwords don't match.")).toBeTruthy();
        expect(auth.signup).not.toHaveBeenCalled();
        await type("Confirm password", "0");
        expect(screen.queryByText("Passwords don't match.")).toBeNull();
    });
});

it("switching mode resets the fields and clears the error", async () => {
    const { type, click } = setup();
    await type("Username", "alice");
    await click("Sign up");
    expect(screen.getByRole("heading").textContent).toBe("Create your account");
    expect(screen.getByLabelText<HTMLInputElement>("Username").value).toBe("");
    expect(auth.clearError).toHaveBeenCalled();
    await click("Log in");
    expect(screen.queryByLabelText("Confirm password")).toBeNull();
});

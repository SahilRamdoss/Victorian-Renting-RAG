import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
    resolve: {
        // Same "@/..." alias as tsconfig.json
        alias: { "@": fileURLToPath(new URL(".", import.meta.url)) },
    },
    // Compile JSX here even if tsconfig.json says "preserve".
    oxc: { jsx: { runtime: "automatic" } },
    test: {
        environment: "node",
        include: ["__tests__/**/*.test.{ts,tsx}"],
    },
});

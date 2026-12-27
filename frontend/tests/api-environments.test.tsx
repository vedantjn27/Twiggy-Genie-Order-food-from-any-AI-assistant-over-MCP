// @vitest-environment node
import { fileURLToPath } from "node:url";
import { afterEach, expect, it, vi } from "vitest";
import { loadEnv } from "vite";
const directory = fileURLToPath(new URL("../", import.meta.url));
afterEach(() => vi.unstubAllEnvs());
it("uses the local backend in development despite the shared fallback env file", () => {
  vi.stubEnv("VITE_API_BASE_URL", undefined);
  expect(loadEnv("development", directory).VITE_API_BASE_URL).toBe(
    "http://localhost:8000",
  );
});
it("uses Render for production builds", () => {
  vi.stubEnv("VITE_API_BASE_URL", undefined);
  expect(loadEnv("production", directory).VITE_API_BASE_URL).toBe(
    "https://twiggy-genie-order-food-from-any-ai-6uoq.onrender.com",
  );
});
it("lets an explicit hosting environment override the mode default", () => {
  vi.stubEnv("VITE_API_BASE_URL", "https://api.example.test");
  expect(loadEnv("production", directory).VITE_API_BASE_URL).toBe(
    "https://api.example.test",
  );
});

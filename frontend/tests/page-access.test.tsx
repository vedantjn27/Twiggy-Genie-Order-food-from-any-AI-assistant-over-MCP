import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { PageAccess } from "../src/components/page-access";
import { PageBoundary } from "../src/components/page-boundary";
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
it("waits for a lazy page before updating its title and moving keyboard focus", async () => {
  const { rerender } = render(
    <MemoryRouter>
      <PageAccess />
      <p>Loading…</p>
    </MemoryRouter>,
  );
  rerender(
    <MemoryRouter>
      <PageAccess />
      <main id="content">
        <h1>Explore restaurants</h1>
      </main>
    </MemoryRouter>,
  );
  await waitFor(() =>
    expect(document.activeElement).toBe(document.getElementById("content")),
  );
  expect(document.title).toBe("Explore restaurants · Twiggy Genie");
});
it("preserves focus placed in an editor", async () => {
  render(
    <MemoryRouter>
      <PageAccess />
      <main id="content">
        <h1>My profile</h1>
        <input autoFocus aria-label="Name" />
      </main>
    </MemoryRouter>,
  );
  await waitFor(() => expect(document.title).toBe("My profile · Twiggy Genie"));
  expect(document.activeElement).toBe(screen.getByLabelText("Name"));
});
it("offers recovery when a page fails to render", () => {
  vi.spyOn(console, "error").mockImplementation(() => {});
  function Broken(): never {
    throw new Error("Chunk unavailable");
  }
  render(
    <PageBoundary>
      <Broken />
    </PageBoundary>,
  );
  expect(screen.getByRole("alert")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Reload page" })).toBeTruthy();
  expect(
    screen.getByRole("link", { name: "Go to home" }).getAttribute("href"),
  ).toBe("/");
});

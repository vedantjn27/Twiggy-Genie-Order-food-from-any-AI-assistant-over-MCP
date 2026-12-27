import { afterEach, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { RequestContext } from "../src/chat/request-context";
afterEach(cleanup);
it("shows applied preferences before any message is typed", () => {
  render(
    <MemoryRouter>
      <RequestContext
        preferences={{
          city: "Bengaluru",
          diet: "veg",
          budget: "500",
          allergens: ["peanut"],
        }}
      />
    </MemoryRouter>,
  );
  expect(screen.getByRole("status").textContent).toContain(
    "in Bengaluru · Vegetarian · up to ₹500 · avoid peanut",
  );
  expect(
    screen
      .getByRole("link", { name: "Edit request preferences" })
      .getAttribute("href"),
  ).toBe("/preferences");
});
it("does not show an empty request summary", () => {
  render(
    <MemoryRouter>
      <RequestContext
        preferences={{ city: "", diet: "", budget: "", allergens: [] }}
      />
    </MemoryRouter>,
  );
  expect(screen.queryByRole("status")).toBeNull();
});

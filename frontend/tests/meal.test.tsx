import { describe, it, expect } from "vitest";
import { mealRequest, preferences } from "../src/meal";
describe("Meal request", () => {
  it("keeps the food and selected preferences together", () => {
    expect(
      mealRequest("  Dinner for two ", {
        diet: "jain",
        city: "Pune",
        budget: "300",
        allergens: ["peanut", "tree_nut"],
      }),
    ).toBe(
      "Dinner for two · in Pune · Jain · up to ₹300 · avoid peanut, tree nut",
    );
  });
  it("rejects invalid budgets and accepts an optional budget", () => {
    const input = { city: "", diet: "", allergens: [] };
    expect(preferences.safeParse({ ...input, budget: "0" }).success).toBe(
      false,
    );
    expect(preferences.safeParse({ ...input, budget: "20.50" }).success).toBe(
      false,
    );
    expect(preferences.safeParse({ ...input, budget: "" }).success).toBe(true);
  });
});

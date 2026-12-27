import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import Explore from "../src/explore";
import Menu from "../src/discovery/menu";
import { useAccount } from "../src/api/session";
import {
  defaults,
  filterParams,
  readFilters,
  filtersSchema,
  getRestaurants,
  getMenu,
  restaurantPage,
  menuSchema,
} from "../src/api/discovery";
import { destination } from "../src/account/destination";
import type { components } from "../src/api/schema";
vi.mock("../src/api/discovery", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/api/discovery")>()),
  getRestaurants: vi.fn(),
  getMenu: vi.fn(),
}));
vi.mock("../src/api/catalog", () => ({
  catalog: {
    queryKey: ["metadata-test"],
    queryFn: async () => ({ cuisines: ["North Indian", "Biryani"] }),
  },
}));
const restaurant: components["schemas"]["CatalogRestaurant"] = {
  id: "R001",
  name: "Test Kitchen",
  city: "Pune",
  cuisine: "North Indian",
  lat: 18.5,
  lng: 73.8,
  rating: 4.3,
  open_hours: "09:00-23:00",
  is_open: true,
  price_band: 2,
  content_flagged: false,
};
const dish: components["schemas"]["CatalogDish"] = {
  id: "D0001",
  restaurant_id: "R001",
  name: "Test Paneer",
  base_name: "Paneer",
  city: "Pune",
  veg_type: "veg",
  jain_friendly: false,
  spice_level: 2,
  allergens: ["dairy"],
  price: 240,
  prep_minutes: 15,
  rating: 4.2,
};
const result: components["schemas"]["RestaurantPage"] = {
  restaurants: [
    {
      restaurant,
      description: null,
      open_now: true,
      matching_dishes: [{ dish, eta_minutes: 30 }],
    },
  ],
  next_cursor: null,
  assumptions: [],
  blocked_by: [],
  unverifiable_allergies: [],
};
const menu: components["schemas"]["Menu"] = {
  restaurant,
  description: null,
  approximate_eta: true,
  unverifiable_allergies: ["mustard"],
  dishes: [
    { dish, allowed: true, blocked_reasons: [], eta_minutes: 30 },
    {
      dish: {
        ...dish,
        id: "D0002",
        name: "Test Peanut Curry",
        allergens: ["peanut"],
      },
      allowed: false,
      blocked_reasons: [
        {
          rule: "allergen",
          code: "ALLERGEN_BLOCKED",
          detail: "Declared allergens: peanut.",
          dish_id: "D0002",
        },
      ],
      eta_minutes: 35,
    },
  ],
};
let client: QueryClient;
beforeEach(() => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  useAccount.setState(
    {
      status: "ready",
      profile: {
        id: "test-owner",
        name: "Test User",
        city: "Pune",
        diet: "veg",
        allergens: ["peanut"],
        unverifiable_allergies: ["mustard"],
        profile_version: 1,
        settings: { phone_approval: true },
      },
    },
    true,
  );
  vi.mocked(getRestaurants).mockResolvedValue(result);
  vi.mocked(getMenu).mockResolvedValue(menu);
});
afterEach(() => {
  cleanup();
  client.clear();
  vi.clearAllMocks();
});
function mount(path = "/explore") {
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/explore" element={<Explore />} />
          <Route path="/explore/:restaurantId" element={<Menu />} />
          <Route path="/login" element={<p>Sign in</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
describe("Discovery", () => {
  it("loads the next page with its cursor and clears pagination on a new search", async () => {
    vi.mocked(getRestaurants)
      .mockResolvedValueOnce({ ...result, next_cursor: "R001" })
      .mockResolvedValueOnce({
        ...result,
        restaurants: [
          {
            ...result.restaurants[0]!,
            restaurant: { ...restaurant, id: "R002", name: "Second Kitchen" },
          },
        ],
      });
    mount();
    await userEvent.click(
      await screen.findByRole("button", { name: "Show more restaurants" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Second Kitchen" }),
    ).toBeTruthy();
    expect(vi.mocked(getRestaurants).mock.calls[1]?.[1]).toBe("R001");
    await userEvent.type(
      screen.getByRole("searchbox", { name: "Find a dish or restaurant" }),
      "paneer",
    );
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() =>
      expect(vi.mocked(getRestaurants).mock.lastCall?.[0].q).toBe("paneer"),
    );
    expect(vi.mocked(getRestaurants).mock.lastCall?.[1]).toBeNull();
  });
  it("round-trips filters without inventing a city or sending a whole-order budget", () => {
    const value = {
      ...defaults,
      cuisine: "North Indian",
      max_price: "400",
      max_eta: "35",
      min_spice: "0",
      max_spice: "2",
      open_only: false,
      sort: "eta" as const,
    };
    expect(readFilters(filterParams(value))).toEqual(value);
    expect(filterParams(value).has("max_total")).toBe(false);
    expect(filterParams(value).has("city")).toBe(false);
    expect(
      filtersSchema.safeParse({ ...value, min_spice: "3", max_spice: "2" })
        .success,
    ).toBe(false);
    expect(
      filtersSchema.safeParse({ ...value, max_price: "20.5" }).success,
    ).toBe(false);
  });
  it("accepts menu destinations through sign-in and rejects external redirects", () => {
    expect(destination("/explore/R001?cuisine=North+Indian")).toBe(
      "/explore/R001?cuisine=North+Indian",
    );
    expect(destination("//example.com")).toBe("/");
    expect(destination("/explore/../../evil")).toBe("/");
  });
  it("rejects incomplete response data instead of displaying fabricated defaults", () => {
    expect(restaurantPage.safeParse(result).success).toBe(true);
    expect(menuSchema.safeParse(menu).success).toBe(true);
    expect(menuSchema.safeParse({ ...menu, dishes: [{ dish }] }).success).toBe(
      false,
    );
  });
  it("shows real response prices and opens a menu while preserving search filters", async () => {
    mount("/explore?cuisine=North+Indian");
    expect(
      await screen.findByRole("heading", { name: "Test Kitchen" }),
    ).toBeTruthy();
    expect(screen.getByText("Shown dishes from ₹240")).toBeTruthy();
    await userEvent.click(
      screen.getByRole("link", { name: "View menu at Test Kitchen" }),
    );
    expect(
      await screen.findByRole("heading", { name: "Test Paneer" }),
    ).toBeTruthy();
    expect(
      screen
        .getByRole("link", { name: "Back to restaurants" })
        .getAttribute("href"),
    ).toBe("/explore?cuisine=North+Indian");
  });
  it("changes a filter only after the user applies a no-results suggestion", async () => {
    vi.mocked(getRestaurants).mockResolvedValue({
      ...result,
      restaurants: [],
      blocked_by: [
        {
          constraint: "max_price",
          yours: 100,
          nearest_available: 240,
          unlocks: 1,
        },
      ],
    });
    mount("/explore?max_price=100");
    expect(
      await screen.findByRole("heading", { name: "No matches this time" }),
    ).toBeTruthy();
    expect(vi.mocked(getRestaurants).mock.calls[0]?.[0].max_price).toBe("100");
    await userEvent.click(
      screen.getByRole("button", { name: "Try dishes up to ₹240" }),
    );
    await waitFor(() =>
      expect(vi.mocked(getRestaurants).mock.lastCall?.[0].max_price).toBe(
        "240",
      ),
    );
  });
  it("explains blocked dishes and unknown allergies, and supports menu filtering", async () => {
    mount("/explore/R001");
    expect(
      await screen.findByText("Contains an allergen you avoid."),
    ).toBeTruthy();
    expect(screen.getByRole("note").textContent).toContain("mustard");
    expect(screen.queryByText("ALLERGEN_BLOCKED")).toBeNull();
    await userEvent.click(
      screen.getByRole("checkbox", { name: "Include unavailable dishes" }),
    );
    expect(
      screen.queryByRole("heading", { name: "Test Peanut Curry" }),
    ).toBeNull();
    await userEvent.type(
      screen.getByRole("searchbox", { name: "Search this menu" }),
      "nothing",
    );
    expect(
      screen.getByRole("heading", { name: "No dishes to show" }),
    ).toBeTruthy();
    await userEvent.click(
      screen.getByRole("button", { name: "Reset menu filters" }),
    );
    expect(
      screen.getByRole("heading", { name: "Test Peanut Curry" }),
    ).toBeTruthy();
  });
  it("does not call protected catalog routes for guests or incomplete profiles", async () => {
    useAccount.setState({ status: "guest", profile: null }, true);
    mount();
    expect(await screen.findByText("North Indian")).toBeTruthy();
    expect(getRestaurants).not.toHaveBeenCalled();
    cleanup();
    useAccount.setState(
      {
        status: "ready",
        profile: {
          id: "new",
          name: "New",
          city: null,
          diet: null,
          allergens: [],
          unverifiable_allergies: [],
          profile_version: 0,
          settings: { phone_approval: true },
        },
      },
      true,
    );
    mount();
    expect(
      screen.getByRole("link", { name: "Set up your profile" }),
    ).toBeTruthy();
    expect(getRestaurants).not.toHaveBeenCalled();
  });
  it("resets unsubmitted filter edits even when the URL already has default filters", async () => {
    mount();
    await screen.findByRole("heading", { name: "Test Kitchen" });
    const search = screen.getByRole("searchbox", {
      name: "Find a dish or restaurant",
    });
    await userEvent.type(search, "not submitted");
    await userEvent.click(
      screen.getByRole("button", { name: "Reset filters" }),
    );
    expect((search as HTMLInputElement).value).toBe("");
  });
});

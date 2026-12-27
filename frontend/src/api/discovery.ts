import { z } from "zod";
import type { components } from "./schema";
import { accountRequest } from "./session";

type S = components["schemas"];
const restaurant = z.object({
  id: z.string().regex(/^R[0-9]{3}$/),
  name: z.string(),
  city: z.string(),
  cuisine: z.string(),
  lat: z.number(),
  lng: z.number(),
  rating: z.number().min(0).max(5),
  open_hours: z.string(),
  is_open: z.boolean(),
  price_band: z.number(),
  content_flagged: z.boolean(),
});
const dish = z.object({
  id: z.string().regex(/^D[0-9]{4}$/),
  restaurant_id: z.string(),
  name: z.string(),
  veg_type: z.enum(["veg", "egg", "nonveg"]),
  jain_friendly: z.boolean(),
  spice_level: z.number().min(0).max(5),
  allergens: z.array(
    z.enum([
      "dairy",
      "gluten",
      "soy",
      "egg",
      "peanut",
      "tree_nut",
      "shellfish",
    ]),
  ),
  price: z.number().positive(),
  prep_minutes: z.number(),
  rating: z.number(),
  city: z.string(),
  base_name: z.string(),
});
export const violation = z.object({
  rule: z.enum([
    "cart",
    "restaurant",
    "diet",
    "allergen",
    "city",
    "open",
    "min_spice",
    "max_spice",
    "max_total",
    "max_eta_minutes",
  ]),
  code: z.string(),
  detail: z.string(),
  dish_id: z.string().nullish(),
});
export const restaurantPage: z.ZodType<S["RestaurantPage"]> = z.object({
  restaurants: z.array(
    z.object({
      restaurant,
      description: z.string().nullable(),
      open_now: z.boolean(),
      matching_dishes: z.array(z.object({ dish, eta_minutes: z.number() })),
    }),
  ),
  next_cursor: z.string().nullable(),
  budget_hint: z.string().nullish(),
  assumptions: z.array(z.string()),
  unverifiable_allergies: z.array(z.string()),
  blocked_by: z.array(
    z.object({
      constraint: z.enum([
        "max_price",
        "max_eta_minutes",
        "min_spice",
        "max_spice",
        "cuisine",
        "min_rating",
      ]),
      yours: z.union([z.string(), z.number()]),
      nearest_available: z.union([z.string(), z.number()]),
      unlocks: z.number(),
    }),
  ),
});
export const menuSchema: z.ZodType<S["Menu"]> = z.object({
  restaurant,
  description: z.string().nullable(),
  approximate_eta: z.boolean(),
  unverifiable_allergies: z.array(z.string()),
  dishes: z.array(
    z.object({
      dish,
      allowed: z.boolean(),
      blocked_reasons: z.array(violation),
      eta_minutes: z.number(),
    }),
  ),
});
const optionalNumber = (
  min: number,
  max = Number.MAX_SAFE_INTEGER,
  integer = true,
) =>
  z
    .string()
    .refine(
      (v) =>
        v === "" ||
        (/^\d+(?:\.\d+)?$/.test(v) &&
          Number(v) >= min &&
          Number(v) <= max &&
          (!integer || Number.isInteger(Number(v)))),
      "Enter a valid number within the shown range.",
    );
export const filtersSchema = z
  .object({
    q: z.string().trim().max(120),
    dish_query: z.string().trim().max(120),
    cuisine: z.string().trim().max(120),
    max_price: optionalNumber(1),
    min_rating: optionalNumber(0, 5, false),
    max_eta: optionalNumber(1),
    min_spice: optionalNumber(0, 5),
    max_spice: optionalNumber(0, 5),
    sort: z.enum(["recommended", "rating", "price", "eta"]),
    veg: z.boolean(),
    light: z.boolean(),
    open_only: z.boolean(),
  })
  .refine(
    (v) =>
      !v.min_spice ||
      !v.max_spice ||
      Number(v.min_spice) <= Number(v.max_spice),
    {
      message: "Minimum spice must be no higher than maximum spice.",
      path: ["max_spice"],
    },
  );
export type Filters = z.infer<typeof filtersSchema>;
export const defaults: Filters = {
  q: "",
  dish_query: "",
  cuisine: "",
  max_price: "",
  min_rating: "",
  max_eta: "",
  min_spice: "",
  max_spice: "",
  sort: "recommended",
  veg: false,
  light: false,
  open_only: true,
};
export function readFilters(params: URLSearchParams): Filters {
  const candidate = { ...defaults };
  for (const key of Object.keys(defaults) as (keyof Filters)[]) {
    const value = params.get(key);
    if (value === null) continue;
    if (key === "veg" || key === "light" || key === "open_only")
      candidate[key] = value === "true";
    else if (key === "sort") candidate.sort = defaults.sort;
    else candidate[key] = value;
  }
  const sort = params.get("sort");
  if (sort === "rating" || sort === "price" || sort === "eta")
    candidate.sort = sort;
  const parsed = filtersSchema.safeParse(candidate);
  return parsed.success ? parsed.data : { ...defaults };
}
export function filterParams(filters: Filters) {
  const params = new URLSearchParams();
  for (const key of Object.keys(defaults) as (keyof Filters)[]) {
    if (filters[key] !== defaults[key]) params.set(key, String(filters[key]));
  }
  return params;
}
export async function getRestaurants(
  filters: Filters,
  cursor: string | null,
  signal: AbortSignal,
) {
  const params = filterParams(filters);
  if (cursor) params.set("cursor", cursor);
  return restaurantPage.parse(
    await accountRequest("restaurants?" + params, "GET", undefined, signal),
  );
}
export async function getMenu(id: string, signal: AbortSignal) {
  return menuSchema.parse(
    await accountRequest(
      "restaurants/" + encodeURIComponent(id) + "/menu?include_blocked=true",
      "GET",
      undefined,
      signal,
    ),
  );
}
export function blockedReason(rule: string) {
  const labels: Record<string, string> = {
    diet: "Doesn’t match your saved diet.",
    allergen: "Contains an allergen you avoid.",
    open: "The restaurant is closed.",
    city: "Outside your delivery city.",
    min_spice: "Milder than your saved spice limit.",
    max_spice: "Spicier than your saved spice limit.",
    max_total: "Exceeds your saved order limit, including fees.",
    max_eta_minutes: "Delivery takes longer than your saved limit.",
    restaurant: "Doesn’t match your current restaurant.",
    cart: "Unavailable for this order.",
  };
  return labels[rule] ?? "Unavailable for your current preferences.";
}
export function suggestedFilter(blocker: S["Blocker"]): {
  key: keyof Filters;
  value: string;
  label: string;
} {
  const value = String(blocker.nearest_available);
  const key =
    blocker.constraint === "max_eta_minutes" ? "max_eta" : blocker.constraint;
  const labels = {
    max_price: "Try dishes up to ₹" + value,
    max_eta: "Allow delivery up to " + value + " min",
    min_spice: "Try spice from " + value + "/5",
    max_spice: "Try spice up to " + value + "/5",
    cuisine: "Explore " + value,
    min_rating: "Try ratings from " + value + "/5",
  };
  return { key, value, label: labels[key] };
}

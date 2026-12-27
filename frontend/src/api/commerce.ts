import { z } from "zod";
import { queryOptions } from "@tanstack/react-query";
import { accountRequest, AccountError, type Profile } from "./session";
import { violation } from "./discovery";
import type { components } from "./schema";
type S = components["schemas"];
export type Cart = S["CartView"];
export type Preview = S["Preview"];
export type Order = S["OrderView"];
export type Receipt = S["SafetyReceipt"];
export type Contract = S["IntentContract"];
export type ConstraintKey = keyof Contract;
const money = z.object({
  subtotal: z.number().int().nonnegative(),
  delivery_fee: z.number().int().nonnegative(),
  tax: z.number().int().nonnegative(),
  total: z.number().int().nonnegative(),
});
export const items = z.array(
  z.object({
    dish_id: z.string().regex(/^D[0-9]{4}$/),
    name: z.string(),
    unit_price: z.number().int().positive(),
    quantity: z.number().int().positive(),
    line_total: z.number().int().positive(),
  }),
);
const address = z.object({
  city: z.string(),
  line: z.string().nullable(),
  lat: z.number(),
  lng: z.number(),
  source: z.enum(["city_centroid", "user_coordinates"]),
});
export const contract: z.ZodType<Contract> = z.object({
  max_total: z.number().int().positive().nullish(),
  diet: z.enum(["veg", "jain", "eggetarian", "nonveg"]).nullish(),
  max_eta_minutes: z.number().int().positive().nullish(),
  min_spice: z.number().int().min(0).max(5).nullish(),
  max_spice: z.number().int().min(0).max(5).nullish(),
  exclude_allergens: z.array(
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
  unverifiable_allergies: z.array(z.string()),
});
export const receiptSchema: z.ZodType<Receipt> = z.object({
  checks: z.array(
    z.object({
      rule: z.string(),
      status: z.enum(["pass", "warn", "fail"]),
      detail: z.string(),
    }),
  ),
  cannot_verify: z.array(z.string()),
  warnings: z.array(z.string()),
  cart_fingerprint: z.string(),
});
export const cartSchema: z.ZodType<Cart> = z.object({
  restaurant_id: z.string().nullable(),
  items,
  totals: money,
  total: z.number().int().nonnegative(),
  eta_minutes: z.number().nullable(),
  approximate_eta: z.boolean(),
  contract,
  version: z.number().int().nonnegative(),
  warnings: z.array(z.string()),
  blocked_reasons: z.array(violation),
});
const snapshot = {
  restaurant_id: z.string(),
  items,
  totals: money,
  total: z.number().int().nonnegative(),
  address,
  eta_minutes: z.number(),
  approximate_eta: z.boolean(),
  receipt: receiptSchema,
};
export const checkoutSnapshot = z.object({
  restaurant_id: snapshot.restaurant_id,
  items: snapshot.items,
  totals: snapshot.totals,
  address: snapshot.address,
  eta_minutes: snapshot.eta_minutes,
  approximate_eta: snapshot.approximate_eta,
  prep_minutes: z.number(),
  travel_minutes: z.number(),
});
export const reviewSchema = checkoutSnapshot.extend({
  receipt: receiptSchema,
  total: snapshot.total,
  expires_at: z.iso.datetime({ offset: true }),
  requires_ack: z.boolean(),
});
export const previewSchema: z.ZodType<Preview> = reviewSchema.extend({
  confirmation_id: z.string().min(1),
});
export const status = z.enum([
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
  "CANCELLED",
]);
export const orderSchema: z.ZodType<Order> = z.object({
  ...snapshot,
  order_id: z.string().regex(/^[a-f0-9]{32}$/),
  status,
  placed_at: z.iso.datetime({ offset: true }),
  timeline: z.array(
    z.object({
      status,
      at: z.iso.datetime({ offset: true }),
      reached: z.boolean(),
    }),
  ),
  cancellable: z.boolean(),
  simulated: z.literal(true),
});
export const orderPage = z.object({
  items: z.array(orderSchema),
  next_cursor: z.string().nullable(),
});
export const cartKey = (id: string) => ["cart", id] as const;
export const cartOptions = (user: Profile | null) =>
  queryOptions({
    queryKey: cartKey(user?.id ?? "guest"),
    enabled: !!user?.city && !!user.diet,
    queryFn: ({ signal }) => getCart(signal),
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
    refetchOnWindowFocus: true,
  });
export async function getCart(signal?: AbortSignal) {
  return cartSchema.parse(
    await accountRequest("cart/items", "GET", undefined, signal),
  );
}
export async function changeItem(body: S["AddItem"]) {
  return cartSchema.parse(await accountRequest("cart/items", "POST", body));
}
export async function clearCart() {
  return cartSchema.parse(await accountRequest("cart", "DELETE"));
}
export async function clearLimit(key: ConstraintKey) {
  return cartSchema.parse(
    await accountRequest("cart/constraints/" + key, "DELETE"),
  );
}
export async function saveLimits(constraints: Contract) {
  // A search persists limits even with no matches; always read back the authoritative cart.
  await accountRequest("restaurants/search", "POST", { constraints });
  return getCart();
}
export async function previewOrder(acknowledge = false) {
  return previewSchema.parse(
    await accountRequest("orders/preview", "POST", {
      acknowledge_unverifiable: acknowledge,
    }),
  );
}
export async function placeOrder(preview: Preview, amount?: number) {
  try {
    return orderSchema.parse(
      await accountRequest("orders", "POST", {
        confirmation_id: preview.confirmation_id,
        ...(amount === undefined ? {} : { acknowledged_total: amount }),
      }),
    );
  } catch (error) {
    if (
      error instanceof AccountError &&
      error.code === "CONFIRMATION_ALREADY_USED"
    ) {
      const details = z
        .object({ order_id: z.string().regex(/^[a-f0-9]{32}$/) })
        .safeParse(error.details);
      if (details.success) return getOrder(details.data.order_id);
    }
    throw error;
  }
}
export async function getOrder(id: string, signal?: AbortSignal) {
  return orderSchema.parse(
    await accountRequest(
      "orders/" + encodeURIComponent(id),
      "GET",
      undefined,
      signal,
    ),
  );
}
export async function getRecentOrders(cursor?: string, signal?: AbortSignal) {
  const params = new URLSearchParams({ limit: "10" });
  if (cursor) params.set("cursor", cursor);
  return orderPage.parse(
    await accountRequest("orders?" + params, "GET", undefined, signal),
  );
}
export function allergyReceipt(error: unknown): Receipt | null {
  if (!(error instanceof AccountError) || error.code !== "ACK_REQUIRED")
    return null;
  const parsed = z.object({ receipt: receiptSchema }).safeParse(error.details);
  return parsed.success ? parsed.data.receipt : null;
}
export function errorReasons(error: unknown) {
  if (!(error instanceof AccountError)) return [];
  const parsed = z
    .object({ violations: z.array(violation) })
    .safeParse(error.details);
  return parsed.success ? parsed.data.violations : [];
}

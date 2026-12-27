import { z } from "zod";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { accountRequest, AccountError, type Profile } from "../api/session";
import {
  cartSchema,
  items,
  orderSchema,
  getRecentOrders,
  type Cart,
} from "../api/commerce";
import type { components } from "../api/schema";

export type Usual = components["schemas"]["Usual"];
const usualsSchema: z.ZodType<Usual[]> = z.array(
  z.object({
    restaurant_id: z.string(),
    restaurant: z.string().nullable(),
    item: items.element,
    count: z.number().int().positive(),
    current_price: z.number().int().positive().nullable(),
    changes: z.array(z.string()),
    blocked: z.array(z.string()),
  }),
);
const rebuilt = z.object({ cart: cartSchema, changes: z.array(z.string()) });
export const usualsKey = (owner: string) => ["usuals", owner] as const;
export const historyKey = (owner: string) => ["recent-orders", owner] as const;
export const orderKey = (owner: string, id: string) =>
  ["order", owner, id] as const;

export function useHistory(user: Profile) {
  return useInfiniteQuery({
    queryKey: historyKey(user.id),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => getRecentOrders(pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
  });
}
export function useUsuals(user: Profile, cart?: Cart) {
  return useQuery({
    queryKey: [...usualsKey(user.id), user.profile_version, cart?.version],
    queryFn: async ({ signal }) =>
      usualsSchema.parse(
        await accountRequest("preferences/usuals", "GET", undefined, signal),
      ),
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
  });
}
export async function repeatDish(usual: Usual, cart: Cart) {
  const payload: components["schemas"]["Reorder"] = {
    dish_id: usual.item.dish_id,
    expected_version: cart.version,
    replace_cart: cart.items.length > 0,
  };
  return rebuilt.parse(
    await accountRequest("preferences/usuals/reorder", "POST", payload),
  );
}
export async function cancelOrder(id: string) {
  const result = orderSchema.parse(
    await accountRequest(
      "orders/" + encodeURIComponent(id) + "/cancel",
      "POST",
    ),
  );
  if (result.order_id !== id || result.status !== "CANCELLED")
    throw new Error("Unexpected cancellation response");
  return result;
}

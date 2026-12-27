import { z } from "zod";
import { create } from "zustand";
import {
  accountRequest,
  request,
  useAccount,
  AccountError,
} from "../api/session";
import { orderSchema, checkoutSnapshot, receiptSchema } from "../api/commerce";
import type { components } from "../api/schema";
type S = components["schemas"];
const id = z.string().regex(/^[a-f0-9]{32}$/);
const dish = z.string().regex(/^D\d{4}$/);
const date = z.iso.datetime({ offset: true });
const groupSchema = z.object({
  id,
  restaurant_id: z.string(),
  restaurant: z.string(),
  expires_at: date,
  members: z.array(z.object({ id, name: z.string() })),
  items: z.array(
    z.object({
      member_id: id,
      dish_id: dish,
      quantity: z.number().int().positive(),
      shared: z.boolean(),
    }),
  ),
  version: z.number().int().nonnegative(),
  status: z.enum(["OPEN", "LOCKED", "PLACED"]),
  my_member_id: id,
  is_host: z.boolean(),
  conflicts: z.array(
    z.object({ member_id: id, dish_id: dish.nullish(), code: z.string() }),
  ),
  order_id: id.nullable(),
});
export type Group = z.infer<typeof groupSchema>;
const menuSchema = z.object({
  items: z.array(
    z.object({
      dish_id: dish,
      name: z.string(),
      price: z.number().int().positive(),
      shared_allowed: z.boolean(),
    }),
  ),
  unverifiable_allergies: z.array(z.string()),
});
export type Menu = z.infer<typeof menuSchema>;
const previewSchema = z
  .object({
    snapshot: checkoutSnapshot,
    receipt: receiptSchema,
    split: z.array(
      z.object({ member_id: id, amount: z.number().int().nonnegative() }),
    ),
    confirmation_id: z.string().min(16),
    expires_at: date,
    requires_ack: z.boolean(),
    total: z.number().int().positive(),
  })
  .refine(
    (p) =>
      p.total === p.snapshot.totals.total &&
      p.split.reduce((sum, item) => sum + item.amount, 0) === p.total,
  );
export type GroupPreview = z.infer<typeof previewSchema>;
type Room = {
  id: string;
  restaurant: string;
  expires: string;
  owner?: string;
  code?: string;
};
const tokens = new Map<string, string>();
const storage = (owner: string) => "twiggy.groups." + owner;
function restored(owner: string): Room[] {
  try {
    const rows = z
      .array(z.object({ id, restaurant: z.string(), expires: date }))
      .parse(JSON.parse(sessionStorage.getItem(storage(owner)) ?? "[]"));
    return rows
      .filter((row) => Date.parse(row.expires) > Date.now())
      .map((row) => ({ ...row, owner }));
  } catch {
    return [];
  }
}
export const useRooms = create<{ rooms: Room[] }>(() => ({
  rooms: useAccount.getState().profile
    ? restored(useAccount.getState().profile!.id)
    : [],
}));
useAccount.subscribe((next, previous) => {
  if (next.profile?.id === previous.profile?.id) return;
  tokens.clear();
  if (previous.profile) {
    try {
      sessionStorage.removeItem(storage(previous.profile.id));
    } catch {
      /* Storage is optional. */
    }
  }
  useRooms.setState({ rooms: next.profile ? restored(next.profile.id) : [] });
});
function save(rooms: Room[]) {
  useRooms.setState({ rooms });
  const owner = useAccount.getState().profile?.id;
  if (!owner) return;
  const list = rooms
    .filter((room) => room.owner === owner)
    .map(({ id, restaurant, expires }) => ({ id, restaurant, expires }));
  try {
    sessionStorage.setItem(storage(owner), JSON.stringify(list));
  } catch {
    /* In-memory access remains available. */
  }
}
function remember(group: Group, code?: string) {
  const owner = group.is_host ? useAccount.getState().profile?.id : undefined;
  const room = {
    id: group.id,
    restaurant: group.restaurant,
    expires: group.expires_at,
    owner,
    code,
  };
  save([room, ...useRooms.getState().rooms.filter((r) => r.id !== group.id)]);
}
export function forget(id: string) {
  tokens.delete(id);
  save(useRooms.getState().rooms.filter((r) => r.id !== id));
}
export async function startGroup(restaurant_id: string) {
  const result = z
    .object({ group: groupSchema, code: z.string().min(16) })
    .parse(await accountRequest("groups", "POST", { restaurant_id }));
  if (!result.group.is_host) throw new Error("Missing host");
  remember(result.group, result.code);
  return result.group;
}
export async function joinGroup(body: S["JoinGroup"]) {
  const owner = useAccount.getState().profile;
  if (useRooms.getState().rooms.some((room) => room.code === body.code))
    throw new AccountError(
      409,
      "You’re already hosting this group. Open it from your groups.",
    );
  const result = z
    .object({ group: groupSchema, token: z.string().startsWith("tgg_") })
    .parse(await request("groups/join", "POST", body));
  if (
    result.group.is_host ||
    useAccount.getState().profile?.id !== owner?.id ||
    useRooms.getState().rooms.some((room) => room.id === result.group.id)
  ) {
    if (!result.group.is_host) {
      await request(
        "groups/" + result.group.id + "/leave",
        "POST",
        { expected_version: result.group.version },
        result.token,
      );
    }
    throw new AccountError(
      409,
      "This group is already open in this tab. Use your existing group.",
    );
  }
  tokens.set(result.group.id, result.token);
  remember(result.group);
  return result.group;
}
async function access(
  groupId: string,
  part: string,
  method: "GET" | "POST" | "PUT",
  body?: unknown,
  signal?: AbortSignal,
) {
  const path = "groups/" + id.parse(groupId) + part;
  const token = tokens.get(groupId);
  if (token) return request(path, method, body, token, signal);
  return accountRequest(path, method, body, signal);
}
export async function readGroup(key: string, signal?: AbortSignal) {
  const group = groupSchema.parse(
    await access(key, "", "GET", undefined, signal),
  );
  if (group.id !== key) throw new Error("Group mismatch");
  return group;
}
export async function readMenu(key: string, signal?: AbortSignal) {
  return menuSchema.parse(await access(key, "/menu", "GET", undefined, signal));
}
export async function change(
  group: Group,
  action: "lock" | "unlock" | "leave",
) {
  if (group.is_host === (action === "leave") || group.status === "PLACED")
    throw new Error("This action is unavailable");
  const data = await access(group.id, "/" + action, "POST", {
    expected_version: group.version,
  });
  if (action === "leave") {
    forget(group.id);
    return;
  }
  return groupSchema.parse(data);
}
export async function edit(
  group: Group,
  dish_id: string,
  quantity: number,
  shared: boolean,
  member = group.my_member_id,
) {
  const other = member !== group.my_member_id;
  if (other && (!group.is_host || quantity !== 0))
    throw new Error("Only the host can remove other choices");
  const path = other ? "/members/" + id.parse(member) + "/items" : "/items";
  return groupSchema.parse(
    await access(group.id, path, "PUT", {
      dish_id,
      quantity,
      shared,
      expected_version: group.version,
    }),
  );
}
export async function review(group: Group, acknowledge_unverifiable: boolean) {
  if (!group.is_host || group.status !== "LOCKED" || group.conflicts.length)
    throw new Error("Check the group before reviewing");
  const result = previewSchema.parse(
    await access(group.id, "/preview", "POST", {
      expected_version: group.version,
      acknowledge_unverifiable,
    }),
  );
  if (
    result.split.length !== group.members.length ||
    group.members.some(
      (member) => !result.split.some((line) => line.member_id === member.id),
    )
  )
    throw new Error("Group changed");
  return result;
}
export async function confirm(
  group: Group,
  preview: GroupPreview,
  amount?: number,
) {
  if (
    !group.is_host ||
    group.status !== "LOCKED" ||
    Date.parse(preview.expires_at) <= Date.now() ||
    (preview.requires_ack && preview.total !== amount)
  )
    throw new Error("Review the group order again");
  return orderSchema.parse(
    await access(group.id, "/confirm", "POST", {
      confirmation_id: preview.confirmation_id,
      ...(preview.requires_ack ? { acknowledged_total: amount } : {}),
    }),
  );
}

import { create } from "zustand";
import { z } from "zod";
import { origin } from "./origin";
import type { components } from "./schema";
import type { QueryClient } from "@tanstack/react-query";
import { useMeal } from "../meal";

type Schemas = components["schemas"];
export type Profile = Schemas["Profile"];
type AuthInput =
  | { action: "login"; body: Schemas["Login"] }
  | { action: "signup"; body: Schemas["Signup"] };
type Account =
  | {
      status: "checking" | "guest" | "unavailable";
      profile: null;
      expired?: boolean;
    }
  | { status: "ready"; profile: Profile };
export const useAccount = create<Account>(() => ({
  status: "checking",
  profile: null,
}));
const grant = z.object({
  access_token: z.string().min(1),
  token_type: z.literal("bearer"),
  expires_in: z.number().positive(),
});
const profile: z.ZodType<Profile> = z.object({
  id: z.string().min(1),
  name: z.string(),
  email: z.string().nullish(),
  city: z.string().nullish(),
  diet: z.enum(["veg", "nonveg", "jain", "eggetarian"]).nullish(),
  address: z
    .object({
      line: z.string(),
      lat: z.number().nullish(),
      lng: z.number().nullish(),
      source: z.enum(["city_centroid", "user_coordinates"]).nullish(),
    })
    .nullish(),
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
  unverifiable_allergies: z.array(z.string()),
  default_budget: z.number().nullish(),
  profile_version: z.number(),
  settings: z.object({ phone_approval: z.boolean() }),
});
const errors: Record<string, string> = {
  ACCOUNT_EXISTS: "This email already has an account. Try logging in.",
  RATE_LIMITED: "Too many attempts. Wait a moment and try again.",
  UNAUTHORIZED: "Check your email and password and try again.",
  UNSUPPORTED_CITY: "Choose a city from the list.",
  VALIDATION: "Check your details and try again.",
  PROFILE_INCOMPLETE:
    "Choose your city and food preferences in your profile first.",
  NOT_FOUND: "This item is no longer available. Refresh and try again.",
  ADDRESS_REQUIRED:
    "Add a delivery address in your profile before reviewing your order.",
  NOT_CANCELLABLE:
    "This order can no longer be cancelled. Check its latest status.",
  NO_HISTORY: "This dish is no longer in your order history.",
  GROUP_CHANGED:
    "The group changed. Check the latest choices before trying again.",
  GROUP_LOCKED: "The host has locked the group.",
  GROUP_NOT_LOCKED: "Lock the group before reviewing the order.",
  GROUP_UNAVAILABLE: "This group is full or closed to new guests.",
  GROUP_CONFLICT:
    "A dish conflicts with someone’s food preferences. Check the group’s choices.",
  HOST_REQUIRED: "Only the host can do this.",
  MEMBER_ONLY: "You can only change your own dishes.",
  RESTAURANT_UNAVAILABLE: "Choose an open restaurant in your city.",
  INVALID_CLIENT:
    "This assistant’s connection settings changed. Start again from the assistant.",
  REQUEST_USED:
    "This request has already been handled. Start again from the assistant.",
  CART_EMPTY: "Add a dish before reviewing your order.",
  CART_CHANGED:
    "Your cart changed elsewhere. Review the updated cart before trying again.",
  CART_RESTAURANT_CONFLICT:
    "Your cart contains food from another restaurant. Choose whether to replace it.",
  CATALOG_CHANGED:
    "Some food is no longer available. Clear your cart and choose again.",
  QUANTITY_LIMIT:
    "That quantity is above the restaurant’s limit. Choose fewer portions.",
  CART_LIMIT:
    "Your cart has reached its item limit. Remove a dish before adding another.",
  CONSTRAINT_CONFLICT:
    "Your spice limits conflict. Remove the old limit before setting a new one.",
  CONSTRAINT_VIOLATION:
    "This order does not meet your saved limits. Review the details below.",
  DIET_BLOCKED: "This dish does not match your saved diet.",
  ALLERGEN_BLOCKED: "This dish contains an allergen you avoid.",
  OUT_OF_CITY: "This restaurant is outside your delivery city.",
  RESTAURANT_CLOSED: "This restaurant is closed. Please choose another.",
  ACK_REQUIRED: "Please review and acknowledge the highlighted details.",
  CONFIRMATION_EXPIRED:
    "Your order review expired. Review the latest details before confirming.",
  CONFIRMATION_STALE:
    "Your order details changed. Review the latest details before confirming.",
  CONFIRMATION_INVALID:
    "This order review is no longer available. Review your cart again.",
  CONFIRMATION_ALREADY_USED: "This order has already been placed.",
  APPROVAL_PENDING: "This order is waiting for your approval.",
  INVALID_CURSOR:
    "The choices have changed. Restart your search to see fresh results.",
};
export class AccountError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly code?: string,
    readonly details?: unknown,
  ) {
    super(message);
  }
}
export function message(error: unknown) {
  return error instanceof AccountError
    ? error.message
    : "We couldn’t connect. Please try again.";
}
let access = "";
let pending: Promise<Profile | null> | undefined;
let client: QueryClient;
let generation = 0;
function clearAccount(expired = false) {
  generation++;
  access = "";
  client.clear();
  useMeal.setState(useMeal.getInitialState());
  useAccount.setState({ status: "guest", profile: null, expired }, true);
}
export async function request(
  path: string,
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  body?: unknown,
  token?: string,
  signal?: AbortSignal,
  stream?: { cursor?: string },
) {
  const headers = new Headers();
  if (stream) headers.set("Accept", "text/event-stream");
  if (stream?.cursor) headers.set("Last-Event-ID", stream.cursor);
  if (token) headers.set("Authorization", "Bearer " + token);
  const multipart = body instanceof FormData;
  if (body && !multipart) headers.set("Content-Type", "application/json");
  const timeout = AbortSignal.timeout(multipart ? 200000 : 25000);
  const response = await fetch(new URL("/api/" + path, origin), {
    method,
    headers,
    body: multipart ? body : body ? JSON.stringify(body) : undefined,
    credentials: token || path.startsWith("groups/") ? "omit" : "include",
    cache: "no-store",
    signal: stream
      ? signal
      : signal
        ? AbortSignal.any([signal, timeout])
        : timeout,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const code = data?.error?.code;
    throw new AccountError(
      response.status,
      errors[code] ?? "We couldn’t complete that request. Please try again.",
      typeof code === "string" ? code : undefined,
      data?.error?.details,
    );
  }
  if (stream) {
    if (
      !response.body ||
      !response.headers.get("Content-Type")?.startsWith("text/event-stream")
    )
      throw new Error("Missing event stream");
    return response;
  }
  if (response.status !== 204) return response.json();
}
async function loadAccount(input?: AuthInput) {
  const previous = useAccount.getState().profile;
  const current = generation;
  try {
    const session = grant.parse(
      await request(
        "auth/" + (input?.action ?? "refresh"),
        "POST",
        input?.body,
      ),
    );
    const user = profile.parse(
      await request("profile", "GET", undefined, session.access_token),
    );
    if (current !== generation) return null;
    if (previous && previous.id !== user.id) clearAccount();
    if (!previous || previous.id !== user.id) {
      const draft = useMeal.getState().preferences;
      if (!Object.values(draft).some((value) => value.length > 0))
        useMeal.getState().setPreferences(profilePreferences(user));
    }
    access = session.access_token;
    useAccount.setState({ status: "ready", profile: user }, true);
    return user;
  } catch (error) {
    if (current !== generation) return null;
    if (!input && error instanceof AccountError && error.status === 401) {
      if (previous) clearAccount(true);
      else useAccount.setState({ status: "guest", profile: null }, true);
      return null;
    }
    if (!input && !previous)
      useAccount.setState({ status: "unavailable", profile: null }, true);
    throw error;
  }
}
export function restoreAccount(queryClient: QueryClient) {
  client = queryClient;
  if (!pending)
    pending = loadAccount().finally(() => {
      pending = undefined;
    });
  return pending;
}
export function profilePreferences(user: Profile) {
  return {
    city: user.city ?? "",
    diet: user.diet ?? "",
    budget: user.default_budget?.toString() ?? "",
    allergens: [
      ...(user.allergens ?? []),
      ...(user.unverifiable_allergies ?? []),
    ],
  };
}
export async function signIn(input: AuthInput) {
  if (pending) await pending;
  const user = await loadAccount(input);
  if (!user) throw new AccountError(401, "Please log in again.");
  return user;
}
export async function signOut() {
  if (pending) await pending.catch(() => null);
  await request("auth/logout", "POST");
  clearAccount();
}
export async function accountRequest(
  path: string,
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE" = "GET",
  data?: unknown,
  signal?: AbortSignal,
  stream?: { cursor?: string },
): Promise<unknown> {
  const owner = useAccount.getState().profile;
  if (!owner) throw new AccountError(401, "Please log in again.");
  const current = generation;
  const token = access;
  let result;
  try {
    result = await request(path, method, data, token, signal, stream);
  } catch (error) {
    if (
      !(error instanceof AccountError) ||
      error.status !== 401 ||
      generation !== current
    )
      throw error;
    const refreshed =
      access === token
        ? await restoreAccount(client)
        : useAccount.getState().profile;
    if (refreshed?.id !== owner.id || generation !== current)
      throw new AccountError(401, "Please log in again.");
    try {
      signal?.throwIfAborted();
      result = await request(path, method, data, access, signal, stream);
    } catch (retryError) {
      if (
        retryError instanceof AccountError &&
        retryError.status === 401 &&
        generation === current
      )
        clearAccount(true);
      throw retryError;
    }
  }
  if (generation !== current || useAccount.getState().profile?.id !== owner.id)
    throw new AccountError(401, "Please log in again.");
  return result;
}
export async function accountStream(
  path: string,
  signal: AbortSignal,
  body?: unknown,
  cursor?: string,
) {
  const response = await accountRequest(
    path,
    body ? "POST" : "GET",
    body,
    signal,
    { cursor },
  );
  if (!(response instanceof Response) || !response.body)
    throw new Error("Missing response");
  return response.body;
}
export async function saveProfile(data: Schemas["ProfileUpdate"]) {
  return updateAccount(await accountRequest("profile", "PUT", data));
}
export async function setPhoneApproval(phone_approval: boolean) {
  return updateAccount(
    await accountRequest("profile/phone-approval", "PUT", { phone_approval }),
  );
}
function updateAccount(response: unknown) {
  const saved = profile.parse(response);
  if (saved.id !== useAccount.getState().profile?.id)
    throw new AccountError(401, "Please log in again.");
  useAccount.setState({ status: "ready", profile: saved }, true);
  void client.invalidateQueries({ queryKey: ["approvals", saved.id] });
  void client.invalidateQueries({ queryKey: ["cart", saved.id] });
  void client.invalidateQueries({ queryKey: ["menu", saved.id] });
  void client.invalidateQueries({ queryKey: ["restaurants", saved.id] });
  return saved;
}

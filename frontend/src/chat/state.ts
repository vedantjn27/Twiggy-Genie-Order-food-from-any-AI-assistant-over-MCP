import { create } from "zustand";
import type { QueryClient } from "@tanstack/react-query";
import { accountRequest, AccountError, useAccount } from "../api/session";
import {
  cartKey,
  getCart,
  getRecentOrders,
  type Receipt,
  type Cart,
} from "../api/commerce";
import { useCheckout } from "../cart/state";
import { useMeal } from "../meal";
import {
  sendTurn,
  sessionSchema,
  type Session,
  type Event,
  type Input,
  type Choice,
  type Update,
} from "./stream";

type Review = Extract<Event, { name: "preview" }>["data"];
export type Turn = {
  role: "assistant" | "user";
  text: string;
  steps: string[];
  options?: Choice[];
  allergies?: string[];
  warning?: Receipt;
  review?: Review;
  amount?: number;
  order?: Update;
  blocked?: Extract<Event, { name: "blocked" }>["data"];
  speech?: string;
  language?: string;
};
const actions: Record<string, string> = {
  view_cart: "Checking your cart",
  search_restaurants: "Finding dishes that fit your preferences",
  get_menu: "Checking the menu",
  add_to_cart: "Updating your cart",
  preview_order: "Checking prices and delivery",
  place_order: "Placing your order",
  track_order: "Checking order progress",
  cancel_order: "Cancelling your order",
};
function update(turn: Turn, event: Event): Turn {
  switch (event.name) {
    case "token":
      return { ...turn, text: turn.text + event.data.text };
    case "speech_text":
      return { ...turn, speech: event.data.text };
    case "tool_start": {
      const label = actions[event.data.name];
      return label ? { ...turn, steps: [...turn.steps, label] } : turn;
    }
    case "tool_end": {
      const label = actions[event.data.name];
      if (!label || event.data.ok) return turn;
      return {
        ...turn,
        steps: turn.steps.map((step) =>
          step === label ? label + " · needs attention" : step,
        ),
      };
    }
    case "options":
      return {
        ...turn,
        options: event.data.items,
        allergies: event.data.unverifiable_allergies,
      };
    case "clarify":
      return { ...turn, options: event.data.options };
    case "blocked":
      return { ...turn, blocked: event.data };
    case "allergy_warning":
      return { ...turn, warning: event.data.receipt };
    case "preview":
      return { ...turn, review: event.data };
    case "high_value_ack":
      return { ...turn, amount: event.data.total };
    case "tracking":
    case "order_placed":
    case "order_status":
      return { ...turn, order: event.data };
    default:
      return turn;
  }
}
type Chat = {
  id: string;
  turns: Turn[];
  mode: "ready" | "restoring" | "sending" | "checking" | "interrupted";
  pending: boolean;
  tracked: string | null;
  latest: Update | null;
  error: string;
  cartVersion?: number;
  profileVersion?: number;
};
const initial: Chat = {
  id: "",
  turns: [],
  mode: "ready",
  pending: false,
  tracked: null,
  latest: null,
  error: "",
};
export const useChat = create<Chat>(() => initial);
let active: AbortController | undefined;
const key = (id: string) => "twiggy.chat." + id;
function remember(owner: string, id?: string) {
  try {
    if (id) sessionStorage.setItem(key(owner), id);
    else sessionStorage.removeItem(key(owner));
  } catch {
    /* In-memory chat remains available with storage disabled. */
  }
}
function saved(owner: string) {
  try {
    return sessionStorage.getItem(key(owner)) ?? "";
  } catch {
    return "";
  }
}
useAccount.subscribe((next, previous) => {
  if (next.profile?.id === previous.profile?.id) return;
  active?.abort();
  active = undefined;
  if (previous.profile) remember(previous.profile.id);
  useChat.setState(initial, true);
});
export function newChat() {
  const owner = useAccount.getState().profile;
  if (!owner || active) return;
  remember(owner.id);
  useChat.setState(initial, true);
  useMeal.getState().setCraving("");
}
function restore(session: Session) {
  useChat.setState({
    ...initial,
    id: session.id,
    tracked: session.tracked_order_id,
    pending: session.state.startsWith("AWAITING_"),
    turns: session.messages.map((message) => ({ ...message, steps: [] })),
  });
}
const path = (id: string) => "chat/sessions/" + id;
async function load(id: string) {
  return sessionSchema.parse(await accountRequest(path(id)));
}
export async function resume() {
  const owner = useAccount.getState().profile;
  if (!owner || active || useChat.getState().id) return;
  const id = saved(owner.id);
  if (!/^[a-f0-9]{32}$/.test(id)) return;
  const controller = (active = new AbortController());
  useChat.setState({ mode: "restoring" });
  try {
    const session = await load(id);
    if (active !== controller) return;
    if (session.state === "BUILDING") {
      useCheckout.setState({ chatting: true });
      useChat.setState({ id, mode: "interrupted" });
    } else restore(session);
  } catch (error) {
    if (active !== controller) return;
    if (error instanceof AccountError && error.status === 404) {
      remember(owner.id);
      useChat.setState(initial, true);
    } else {
      useCheckout.setState({ chatting: true });
      useChat.setState({ id, mode: "interrupted" });
    }
  } finally {
    if (active === controller) active = undefined;
  }
}
function refreshLists(client: QueryClient, owner: string) {
  for (const group of [
    "menu",
    "restaurants",
    "recent-orders",
    "approvals",
    "order",
    "usuals",
  ])
    void client.invalidateQueries({ queryKey: [group, owner] });
}
export async function reconcile(client: QueryClient) {
  const owner = useAccount.getState().profile;
  const id = useChat.getState().id;
  if (!owner || !id || active) return;
  const controller = (active = new AbortController());
  useCheckout.setState({ chatting: true });
  useChat.setState({ mode: "checking" });
  try {
    const [session, cart, orders] = await Promise.all([
      load(id),
      getCart(),
      getRecentOrders(),
    ]);
    if (active !== controller) return;
    client.setQueryData(cartKey(owner.id), cart);
    for (const order of orders.items)
      client.setQueryData(["order", owner.id, order.order_id], order);
    refreshLists(client, owner.id);
    if (session.state === "BUILDING")
      useChat.setState({
        mode: "interrupted",
        error:
          "Genie is still finishing your last request. Check again in a moment.",
      });
    else {
      const reason = useChat.getState().error;
      restore(session);
      useChat.setState({
        error: reason + " Your cart and recent orders are up to date.",
      });
      useCheckout.setState({ chatting: false, needsRefresh: false });
    }
  } catch {
    if (active === controller)
      useChat.setState({
        mode: "interrupted",
        error: "We couldn’t check your latest order. Please try again.",
      });
  } finally {
    if (active === controller) active = undefined;
  }
}
export function stop() {
  if (useChat.getState().mode === "sending") active?.abort();
}
export async function send(
  client: QueryClient,
  input: Input,
  label: string,
  language?: string,
) {
  const owner = useAccount.getState().profile;
  const chat = useChat.getState();
  const checkout = useCheckout.getState();
  if (
    !owner ||
    active ||
    chat.pending ||
    chat.mode !== "ready" ||
    checkout.busy ||
    checkout.uncertain ||
    checkout.needsRefresh
  )
    return;
  const previous = chat.turns.at(-1);
  if (previous?.review && !("text" in input && input.text === "no")) {
    if (
      Date.parse(previous.review.expires_at) <= Date.now() ||
      owner.profile_version !== chat.profileVersion ||
      client.getQueryData<Cart>(cartKey(owner.id))?.version !== chat.cartVersion
    )
      return;
    if (
      previous.amount
        ? !(
            "acknowledged_total" in input &&
            input.acknowledged_total === previous.amount
          )
        : !(
            "text" in input &&
            (input.text === "yes" || input.input_mode === "voice")
          )
    )
      return;
  }
  const controller = (active = new AbortController());
  useCheckout.setState({
    chatting: true,
    preview: null,
    allergy: null,
    error: null,
  });
  useChat.setState({ mode: "sending", error: "", pending: false });
  let id = chat.id;
  try {
    if (!id) {
      const session = sessionSchema.parse(
        await accountRequest(
          "chat/sessions",
          "POST",
          undefined,
          controller.signal,
        ),
      );
      if (active !== controller) return;
      id = session.id;
      remember(owner.id, id);
    }
    const history: Turn[] = [
      ...chat.turns,
      { role: "user", text: label, steps: [] },
    ];
    let turn: Turn = {
      role: "assistant",
      text: "",
      steps: [],
      language: language ?? previous?.language,
    };
    useChat.setState({ id, turns: [...history, turn] });
    useMeal.getState().setCraving("");
    await client.cancelQueries({ queryKey: cartKey(owner.id) });
    controller.signal.throwIfAborted();
    await sendTurn(id, input, controller.signal, (event) => {
      if (active !== controller || controller.signal.aborted) return;
      turn = update(turn, event);
      if (event.name === "cart_updated") {
        client.setQueryData(cartKey(owner.id), event.data);
        useChat.setState({ cartVersion: event.data.version });
      }
      if (event.name === "constraints_updated") {
        client.setQueryData<Cart>(cartKey(owner.id), (current) =>
          current ? { ...current, contract: event.data } : undefined,
        );
      }
      if (turn.order)
        useChat.setState({ tracked: turn.order.order_id, latest: turn.order });
      useChat.setState({ turns: [...history, turn] });
    });
    if (active !== controller) return;
    controller.signal.throwIfAborted();
    if (turn.amount && chat.turns.at(-1)?.review?.total === turn.amount)
      turn = { ...turn, review: chat.turns.at(-1)?.review };

    if (turn.review && !turn.amount)
      useChat.setState({
        cartVersion: client.getQueryData<Cart>(cartKey(owner.id))?.version,
        profileVersion: owner.profile_version,
      });
    if (turn.amount && !turn.review) throw new Error("Missing review");
    await client.invalidateQueries({ queryKey: cartKey(owner.id) });
    if (active !== controller) return;
    refreshLists(client, owner.id);
    useChat.setState({ turns: [...history, turn], mode: "ready" });
  } catch (error) {
    if (active !== controller) return;
    if (!id) {
      useChat.setState({
        mode: "ready",
        error: "We couldn’t start a chat. Try again.",
      });
      return;
    }
    useChat.setState({
      mode: "interrupted",
      error: controller.signal.aborted
        ? "Reply stopped."
        : failureMessage(error),
    });
    active = undefined;
    await reconcile(client);
  } finally {
    if (active === controller) {
      active = undefined;
      useCheckout.setState({ chatting: false });
    }
  }
}
function failureMessage(error: unknown) {
  const code =
    error instanceof AccountError
      ? error.code
      : error instanceof Error
        ? error.message
        : "";
  const messages: Record<string, string> = {
    ADDRESS_REQUIRED: "Add a delivery address in your profile before ordering.",
    CART_CHANGED: "Your cart changed. Review it again before confirming.",
    CONFIRMATION_EXPIRED: "Your review expired. Check your cart again.",
    CONFIRMATION_STALE: "Your order changed. Review the latest details.",
    CART_RESTAURANT_CONFLICT:
      "Your cart contains food from another restaurant. Open the menu to choose whether to replace it.",
    ALLERGEN_BLOCKED: "This dish contains an allergen you avoid.",
    DIET_BLOCKED: "This dish doesn’t match your diet.",
    CONSTRAINT_VIOLATION: "This order exceeds your limits. Check your cart.",
    RESTAURANT_CLOSED: "This restaurant is closed. Try another one.",
    TURN_IN_PROGRESS: "Genie is still working on your previous message.",
    RATE_LIMITED: "Please wait a moment before sending another message.",
    VALIDATION: "Try rephrasing your request with one change at a time.",
  };
  return messages[code ?? ""] ?? "The reply was interrupted.";
}

import { create } from "zustand";
import { useQueryClient } from "@tanstack/react-query";
import { AccountError, useAccount } from "../api/session";
import {
  allergyReceipt,
  cartKey,
  getCart,
  placeOrder,
  previewOrder,
  type Cart,
  type Preview,
  type Receipt,
  type Order,
} from "../api/commerce";
type Checkout = {
  busy: boolean;
  chatting?: boolean;
  preview: Preview | null;
  allergy: Receipt | null;
  error: unknown;
  uncertain: boolean;
  needsRefresh: boolean;
  order: Order | null;
  cartVersion: number | null;
  profileVersion: number | null;
};
const initial: Checkout = {
  busy: false,
  preview: null,
  allergy: null,
  error: null,
  uncertain: false,
  needsRefresh: false,
  order: null,
  cartVersion: null,
  profileVersion: null,
};
export const useCheckout = create<Checkout>(() => ({ ...initial }));
let epoch = 0;
useAccount.subscribe((next, previous) => {
  if (next.profile?.id !== previous.profile?.id) {
    epoch++;
    useCheckout.setState({ ...initial }, true);
  }
});
export function useCartOperations() {
  const client = useQueryClient();
  function context() {
    const user = useAccount.getState().profile;
    if (!user || useCheckout.getState().chatting || useCheckout.getState().busy)
      return null;
    const turn = epoch;
    return {
      user,
      current: () =>
        turn === epoch && useAccount.getState().profile?.id === user.id,
    };
  }
  async function refresh() {
    const ctx = context();
    if (!ctx) return false;
    useCheckout.setState({ busy: true });
    try {
      const cart = await getCart();
      if (!ctx.current()) return false;
      client.setQueryData(cartKey(ctx.user.id), cart);
      useCheckout.setState({ needsRefresh: false });
      return true;
    } catch (error) {
      if (ctx.current()) useCheckout.setState({ error, needsRefresh: true });
      return false;
    } finally {
      if (ctx.current()) useCheckout.setState({ busy: false });
    }
  }
  async function edit(operation: () => Promise<Cart>, recover = false) {
    const ctx = context();
    if (
      !ctx ||
      useCheckout.getState().uncertain ||
      (useCheckout.getState().needsRefresh && !recover)
    )
      return false;
    useCheckout.setState({ ...initial, busy: true, needsRefresh: true });
    await client.cancelQueries({ queryKey: cartKey(ctx.user.id) });
    if (!ctx.current()) return false;
    try {
      const cart = await operation();
      if (!ctx.current()) return false;
      client.setQueryData(cartKey(ctx.user.id), cart);
      useCheckout.setState({ needsRefresh: false });
      return true;
    } catch (error) {
      if (!ctx.current()) return false;
      useCheckout.setState({ error });
      try {
        const cart = await getCart();
        if (ctx.current()) {
          client.setQueryData(cartKey(ctx.user.id), cart);
          useCheckout.setState({ needsRefresh: false });
        }
      } catch {
        /* Keep writes disabled until the user can reload the cart. */
      }
      return false;
    } finally {
      if (ctx.current()) {
        useCheckout.setState({ busy: false });
        void client.invalidateQueries({ queryKey: ["approvals", ctx.user.id] });
        void client.invalidateQueries({ queryKey: ["menu"] });
        void client.invalidateQueries({ queryKey: ["restaurants"] });
      }
    }
  }
  async function review(acknowledge = false) {
    const ctx = context();
    if (!ctx || useCheckout.getState().uncertain) return;
    useCheckout.setState({
      busy: true,
      error: null,
      preview: null,
      order: null,
    });
    try {
      await client.cancelQueries({ queryKey: cartKey(ctx.user.id) });
      const cart = await getCart();
      if (!ctx.current()) return;
      client.setQueryData(cartKey(ctx.user.id), cart);
      const preview = await previewOrder(acknowledge);
      if (ctx.current()) {
        useCheckout.setState({
          preview,
          allergy: null,
          needsRefresh: false,
          cartVersion: cart.version,
          profileVersion: ctx.user.profile_version,
        });
        void client.invalidateQueries({ queryKey: ["approvals", ctx.user.id] });
        void client.invalidateQueries({ queryKey: cartKey(ctx.user.id) });
      }
    } catch (error) {
      if (ctx.current())
        useCheckout.setState({ error, allergy: allergyReceipt(error) });
    } finally {
      if (ctx.current()) useCheckout.setState({ busy: false });
    }
  }
  async function confirm(amount?: number) {
    const ctx = context();
    const state = useCheckout.getState();
    if (!ctx || !state.preview) return;
    const cart = client.getQueryData<Cart>(cartKey(ctx.user.id));
    if (state.preview.requires_ack && amount !== state.preview.total) return;
    if (
      !state.uncertain &&
      (Date.parse(state.preview.expires_at) <= Date.now() ||
        ctx.user.profile_version !== state.profileVersion ||
        cart?.version !== state.cartVersion ||
        (state.preview.requires_ack && amount !== state.preview.total))
    )
      return;
    useCheckout.setState({ busy: true, error: null });
    try {
      const order = await placeOrder(state.preview, amount);
      if (!ctx.current()) return;
      client.setQueryData(["order", ctx.user.id, order.order_id], order);
      useCheckout.setState({ ...initial, order, busy: true });
      await client.invalidateQueries({ queryKey: cartKey(ctx.user.id) });
      void client.invalidateQueries({ queryKey: ["usuals", ctx.user.id] });
      void client.invalidateQueries({
        queryKey: ["recent-orders", ctx.user.id],
      });
    } catch (error) {
      if (!ctx.current()) return;
      const knownRejection =
        error instanceof AccountError &&
        error.status < 500 &&
        [
          "CONFIRMATION_EXPIRED",
          "CONFIRMATION_STALE",
          "CONFIRMATION_INVALID",
          "ACK_REQUIRED",
          "DIET_BLOCKED",
          "ALLERGEN_BLOCKED",
          "CONSTRAINT_VIOLATION",
          "RESTAURANT_CLOSED",
          "ADDRESS_REQUIRED",
          "OUT_OF_CITY",
          "CART_EMPTY",
          "CATALOG_CHANGED",
        ].includes(error.code ?? "");
      useCheckout.setState({
        error,
        uncertain: !knownRejection,
        preview: knownRejection ? null : state.preview,
      });
      void client.invalidateQueries({ queryKey: cartKey(ctx.user.id) });
    } finally {
      if (ctx.current()) useCheckout.setState({ busy: false });
    }
  }
  return { edit, refresh, review, confirm };
}

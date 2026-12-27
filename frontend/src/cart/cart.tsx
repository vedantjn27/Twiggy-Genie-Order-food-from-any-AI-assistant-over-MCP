import { useState } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ShoppingBag, Minus, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import {
  cartOptions,
  changeItem,
  clearCart,
  errorReasons,
  type Cart,
} from "../api/commerce";
import { message, useAccount } from "../api/session";
import { blockedReason } from "../api/discovery";
import { Button } from "../components/ui/button";
import { money, CuisineImage } from "../discovery/shared";
import { useCheckout, useCartOperations } from "./state";
import { ConfirmDialog } from "./dialog";
import { Totals, Warnings } from "./receipt";
export function CartFeedback() {
  const state = useCheckout();
  const ops = useCartOperations();
  const reasons = errorReasons(state.error);
  return (
    <>
      {state.error != null && (
        <div className="food-warning" role="alert">
          <p>{message(state.error)}</p>
          {reasons.length > 0 && (
            <ul>
              {[...new Set(reasons.map((r) => blockedReason(r.rule)))].map(
                (reason) => (
                  <li key={reason}>{reason}</li>
                ),
              )}
            </ul>
          )}
        </div>
      )}
      {state.needsRefresh && (
        <div role="status" className="food-warning">
          <p>Reload your cart before making another change.</p>
          <Button disabled={state.busy} onClick={() => ops.refresh()}>
            Reload cart
          </Button>
        </div>
      )}
      {state.uncertain && (
        <p className="food-warning">
          We’re checking whether your order was placed.{" "}
          <Link to="/cart" className="account-link">
            Return to your order review
          </Link>
        </p>
      )}
    </>
  );
}
export function AddDish({
  dishId,
  restaurantId,
  name,
}: {
  dishId: string;
  restaurantId: string;
  name: string;
}) {
  const user = useAccount((s) => s.profile);
  const cart = useQuery(cartOptions(user));
  const { busy, chatting, uncertain, needsRefresh } = useCheckout();
  const { edit } = useCartOperations();
  const [replacement, setReplacement] = useState<Cart | null>(null);
  const disabled =
    busy || chatting || uncertain || needsRefresh || !cart.data || cart.isError;
  async function add(current: Cart, replace = false) {
    const ok = await edit(() =>
      changeItem({
        dish_id: dishId,
        quantity: 1,
        mode: "add",
        expected_version: current.version,
        replace_cart: replace,
      }),
    );
    if (ok) toast.success(name + " added to your cart");
    setReplacement(null);
  }
  return (
    <>
      <Button
        disabled={disabled}
        onClick={() => {
          if (!cart.data) return;
          if (
            cart.data.items.length &&
            cart.data.restaurant_id !== restaurantId
          )
            setReplacement(cart.data);
          else void add(cart.data);
        }}
        aria-label={"Add " + name}
      >
        <Plus size={17} />
        Add to cart
      </Button>
      {replacement && (
        <ConfirmDialog
          title="Start a new cart?"
          description={
            "Adding " +
            name +
            " from this restaurant will replace the food below. Your saved order limits will stay in place."
          }
          action="Replace cart"
          busy={busy}
          onClose={() => setReplacement(null)}
          onConfirm={() => void add(replacement, true)}
        >
          <ul className="replacement-items">
            {replacement.items.map((item) => (
              <li key={item.dish_id}>
                {item.quantity} × {item.name}
              </li>
            ))}
          </ul>
        </ConfirmDialog>
      )}
    </>
  );
}
export function CartItems({
  cart,
  compact = false,
}: {
  cart: Cart;
  compact?: boolean;
}) {
  const { busy, chatting, uncertain, needsRefresh } = useCheckout();
  const { edit } = useCartOperations();
  const locked = busy || chatting || uncertain || needsRefresh;
  const [clearing, setClearing] = useState(false);
  const change = (dish_id: string, quantity: number) =>
    edit(() =>
      changeItem({
        dish_id,
        quantity,
        mode: "set",
        replace_cart: false,
        expected_version: cart.version,
      }),
    );
  return (
    <>
      <ul className="cart-items">
        {cart.items.map((item) => (
          <li key={item.dish_id}>
            <div className="cart-item-name">
              <CuisineImage
                restaurantId={cart.restaurant_id ?? undefined}
                cuisine=""
              />
              <strong>{item.name}</strong>
              <small>{money(item.unit_price)} each</small>
            </div>
            <div className="cart-item-controls">
              <div className="quantity">
                <Button
                  variant="plain"
                  aria-label={"Decrease " + item.name}
                  disabled={locked}
                  onClick={() => void change(item.dish_id, item.quantity - 1)}
                >
                  <Minus size={16} />
                </Button>
                <span aria-label={item.name + " quantity"}>
                  {item.quantity}
                </span>
                <Button
                  variant="plain"
                  aria-label={"Increase " + item.name}
                  disabled={locked}
                  onClick={() => void change(item.dish_id, item.quantity + 1)}
                >
                  <Plus size={16} />
                </Button>
              </div>
              <strong>{money(item.line_total)}</strong>
              <Button
                variant="plain"
                aria-label={"Remove " + item.name}
                disabled={locked}
                onClick={() => void change(item.dish_id, 0)}
              >
                <Trash2 size={17} />
              </Button>
            </div>
          </li>
        ))}
      </ul>
      <Totals totals={cart.totals} />
      {cart.eta_minutes != null && (
        <p className="hint">
          {cart.approximate_eta ? "Approximate delivery" : "Estimated delivery"}
          : {cart.eta_minutes} min
        </p>
      )}
      <Warnings warnings={cart.warnings} />
      {cart.blocked_reasons.length > 0 && (
        <div className="food-warning" role="alert">
          <strong>Review these before ordering</strong>
          <ul>
            {[
              ...new Set(
                cart.blocked_reasons.map((r) => blockedReason(r.rule)),
              ),
            ].map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </div>
      )}
      {!compact && (
        <Button
          variant="plain"
          disabled={locked}
          onClick={() => setClearing(true)}
        >
          <Trash2 size={16} />
          Clear cart and order limits
        </Button>
      )}
      {clearing && (
        <ConfirmDialog
          title="Clear your cart?"
          description="This removes all dishes and limits saved for this order. Your profile’s diet and allergies stay unchanged."
          action="Clear cart"
          busy={busy}
          onClose={() => setClearing(false)}
          onConfirm={async () => {
            await edit(clearCart);
            setClearing(false);
          }}
        />
      )}
    </>
  );
}
export function MiniCart() {
  const user = useAccount((s) => s.profile);
  const cart = useQuery(cartOptions(user));
  return (
    <aside className="mini-cart surface">
      <h2>
        <ShoppingBag size={21} />
        Your cart
      </h2>
      {cart.isPending ? (
        <p role="status">Loading your cart…</p>
      ) : cart.isError ? (
        <div role="alert">
          <p>{message(cart.error)}</p>
          <Button onClick={() => cart.refetch()}>Try again</Button>
        </div>
      ) : cart.data.items.length ? (
        <>
          <CartItems cart={cart.data} compact />
          <Button asChild>
            <Link to="/cart">Review cart · {money(cart.data.total)}</Link>
          </Button>
        </>
      ) : (
        <p className="hint">Pick a dish to get started.</p>
      )}
    </aside>
  );
}

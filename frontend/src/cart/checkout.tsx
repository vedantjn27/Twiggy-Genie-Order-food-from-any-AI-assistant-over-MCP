import { useEffect, useState } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ShoppingBag } from "lucide-react";
import {
  cartOptions,
  clearCart,
  type Cart,
  type Preview,
  type Order,
} from "../api/commerce";
import { AccountError, message, useAccount } from "../api/session";
import { Button } from "../components/ui/button";
import { DiscoveryGate, money } from "../discovery/shared";
import { CartFeedback, CartItems } from "./cart";
import { Limits } from "./limits";
import { OrderSummary, ReceiptView } from "./receipt";
import { useCartOperations, useCheckout } from "./state";
import { ConfirmDialog } from "./dialog";
import { useHistory } from "../orders/data";

export function useRemaining(expires?: string) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!expires) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [expires]);
  return expires
    ? Math.max(0, Math.ceil((Date.parse(expires) - now) / 1000))
    : 0;
}
export function ExactTotal({
  value,
  setValue,
  total,
}: {
  value: string;
  setValue: (value: string) => void;
  total: number;
}) {
  return (
    <label className="field exact-total">
      For this order, type the total of {money(total)} to confirm
      <input
        inputMode="numeric"
        autoComplete="off"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        aria-label="Confirm exact order total"
      />
      <small>Enter the amount in rupees, without a currency symbol.</small>
    </label>
  );
}
export const exactAmount = (value: string, total: number) =>
  /^\d+$/.test(value.trim()) && Number(value) === total;
function Review({ preview, cart }: { preview: Preview; cart: Cart }) {
  const state = useCheckout();
  const user = useAccount((s) => s.profile)!;
  const ops = useCartOperations();
  const [amount, setAmount] = useState("");
  const remaining = useRemaining(preview.expires_at);
  const stale =
    state.cartVersion !== cart.version ||
    state.profileVersion !== user.profile_version;
  const expired = remaining === 0;
  return (
    <section
      className="checkout-review surface"
      aria-labelledby="review-heading"
    >
      <h2 id="review-heading">One last look</h2>
      <p className="hint">
        This is a simulated order. No payment is taken and no food is
        dispatched.
      </p>
      <OrderSummary order={preview} />
      {stale || expired ? (
        <div className="food-warning" role="alert">
          {stale
            ? "Your cart or preferences changed. Review the latest details."
            : "This review expired. Check the latest price and availability."}
          <Button disabled={state.busy} onClick={() => ops.review()}>
            Review again
          </Button>
        </div>
      ) : (
        <p className="review-timer">
          Review valid for {Math.floor(remaining / 60)}:
          {String(remaining % 60).padStart(2, "0")}
        </p>
      )}
      {preview.requires_ack && (
        <ExactTotal value={amount} setValue={setAmount} total={preview.total} />
      )}
      <Button
        disabled={
          state.chatting ||
          state.busy ||
          expired ||
          stale ||
          (preview.requires_ack && !exactAmount(amount, preview.total))
        }
        onClick={() =>
          ops.confirm(preview.requires_ack ? Number(amount) : undefined)
        }
      >
        {state.busy ? "Confirming…" : "Confirm order · " + money(preview.total)}
      </Button>
      <Button
        variant="plain"
        disabled={state.busy}
        onClick={() =>
          useCheckout.setState({ preview: null, allergy: null, error: null })
        }
      >
        Back to cart
      </Button>
    </section>
  );
}
export const statusNames: Record<Order["status"], string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
export const placedDate = (at: string) =>
  new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(at));
function RecentOrders({ onChoose }: { onChoose?: (order: Order) => void }) {
  const user = useAccount((s) => s.profile)!;
  const results = useHistory(user);
  const rows = results.data?.pages.flatMap((page) => page.items);
  return (
    <section className="recent-orders">
      <div className="actions">
        <h3>Recent orders</h3>
        <Button
          variant="plain"
          disabled={results.isFetching}
          onClick={() => results.refetch()}
        >
          Check again
        </Button>
      </div>
      {results.isPending && <p role="status">Checking your orders…</p>}
      {results.isError && <p role="alert">{message(results.error)}</p>}
      {rows?.length === 0 && (
        <p>
          No recent orders found yet. If you just confirmed, check again before
          starting another order.
        </p>
      )}
      {rows && (
        <ul>
          {rows.map((order) => (
            <li key={order.order_id}>
              <p>
                <strong>{money(order.total)}</strong> ·{" "}
                {statusNames[order.status]}
              </p>
              <p>{placedDate(order.placed_at)}</p>
              <p>
                {order.items
                  .map((item) => item.quantity + " × " + item.name)
                  .join(", ")}
              </p>
              {onChoose ? (
                <Button variant="outline" onClick={() => onChoose(order)}>
                  This is the order I placed
                </Button>
              ) : (
                <Link className="account-link" to={"/orders/" + order.order_id}>
                  View receipt
                </Link>
              )}
            </li>
          ))}
        </ul>
      )}
      {results.hasNextPage && (
        <Button
          disabled={results.isFetching}
          onClick={() => results.fetchNextPage()}
        >
          Show earlier orders
        </Button>
      )}
    </section>
  );
}
function Recovery() {
  const state = useCheckout();
  const { confirm } = useCartOperations();
  const [amount, setAmount] = useState("");
  const preview = state.preview;
  return (
    <section className="checkout-review surface">
      <h2>Let’s check your order</h2>
      <p>
        We didn’t receive a clear confirmation. Your order may already have been
        placed.
      </p>
      <p className="hint">
        Check the recent orders below. Only select one if it matches the order
        you just confirmed.
      </p>
      <RecentOrders
        onChoose={(order) =>
          useCheckout.setState({
            uncertain: false,
            preview: null,
            error: null,
            order,
          })
        }
      />
      {preview && (
        <>
          <h3>Your order review</h3>
          <OrderSummary order={preview} />
          <p className="hint">
            You can retry this same confirmation. It can only place one order.
          </p>
          {preview.requires_ack && (
            <ExactTotal
              value={amount}
              setValue={setAmount}
              total={preview.total}
            />
          )}
          <Button
            disabled={
              state.chatting ||
              state.busy ||
              (preview.requires_ack && !exactAmount(amount, preview.total))
            }
            onClick={() =>
              confirm(preview.requires_ack ? Number(amount) : undefined)
            }
          >
            {state.busy ? "Checking…" : "Retry this order confirmation"}
          </Button>
        </>
      )}
    </section>
  );
}
function AllergyAcknowledgement() {
  const { allergy, busy } = useCheckout();
  const { review } = useCartOperations();
  const [checked, setChecked] = useState(false);
  if (!allergy) return null;
  return (
    <section className="checkout-review surface">
      <h2>Please review your allergies</h2>
      <ReceiptView receipt={allergy} />
      <label className="acknowledgement">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
          disabled={busy}
        />
        <span>
          I understand these allergies cannot be verified, and I want to
          continue to the order review.
        </span>
      </label>
      <Button disabled={!checked || busy} onClick={() => review(true)}>
        {busy ? "Preparing review…" : "Continue to review"}
      </Button>
      <Button
        variant="plain"
        disabled={busy}
        onClick={() => useCheckout.setState({ allergy: null, error: null })}
      >
        Back to cart
      </Button>
    </section>
  );
}
function CartContent() {
  const { state: locationState } = useLocation();
  const user = useAccount((s) => s.profile)!;
  const cart = useQuery(cartOptions(user));
  const state = useCheckout();
  const ops = useCartOperations();
  const [recent, setRecent] = useState(false);
  const [clearUnavailable, setClearUnavailable] = useState(false);
  if (state.order)
    return <Navigate to={"/orders/" + state.order.order_id} replace />;
  return (
    <section className="page cart-page">
      <div className="discovery-heading">
        <h1>Your cart</h1>
        <Button asChild variant="plain">
          <Link to="/explore">
            <ArrowLeft size={17} />
            Keep exploring
          </Link>
        </Button>
      </div>
      {locationState?.reordered &&
        cart.data?.version === locationState.version && (
          <div className="food-warning" role="status">
            <strong>Your usual is in the cart.</strong>
            {locationState.changes.map((line: string) => (
              <p key={line}>{line}</p>
            ))}
          </div>
        )}
      <CartFeedback />
      {state.uncertain ? (
        <Recovery />
      ) : cart.isPending ? (
        <p className="browse-status" role="status">
          Loading your cart…
        </p>
      ) : cart.isError ? (
        <div role="alert" className="empty-food surface">
          <p>{message(cart.error)}</p>
          <Button onClick={() => cart.refetch()}>Reload cart</Button>
          {cart.error instanceof AccountError &&
            cart.error.code === "CATALOG_CHANGED" && (
              <Button
                variant="outline"
                disabled={state.busy}
                onClick={() => setClearUnavailable(true)}
              >
                Clear unavailable cart
              </Button>
            )}
        </div>
      ) : (
        <>
          {state.preview ? (
            <Review
              key={state.preview.confirmation_id}
              preview={state.preview}
              cart={cart.data}
            />
          ) : state.allergy ? (
            <AllergyAcknowledgement
              key={JSON.stringify(state.allergy.cannot_verify)}
            />
          ) : (
            <div className="cart-layout">
              <div className="cart-main surface">
                <h2>
                  <ShoppingBag size={22} />
                  Your meal
                </h2>
                {cart.data.items.length ? (
                  <>
                    <CartItems cart={cart.data} />
                    <div className="delivery-summary">
                      <h3>Deliver to</h3>
                      <p>
                        {user.address?.line ??
                          "Add your delivery address before checkout."}
                      </p>
                      <p>{user.city}</p>
                      <Link
                        className="account-link"
                        to="/profile"
                        state={{ next: "/cart" }}
                      >
                        Edit delivery details
                      </Link>
                    </div>
                    <Button
                      disabled={
                        state.chatting ||
                        state.busy ||
                        state.needsRefresh ||
                        cart.data.blocked_reasons.length > 0 ||
                        !user.address?.line
                      }
                      onClick={() => ops.review()}
                    >
                      {state.busy ? "Preparing review…" : "Review order"}
                    </Button>
                  </>
                ) : (
                  <div className="empty-cart">
                    <p>Your next meal starts with a craving.</p>
                    <Button asChild>
                      <Link to="/explore">Find something delicious</Link>
                    </Button>
                  </div>
                )}
              </div>
              <Limits key={cart.data.version} cart={cart.data} />
            </div>
          )}
        </>
      )}
      {!state.uncertain && (
        <div className="recent-toggle">
          <Button variant="plain" onClick={() => setRecent(!recent)}>
            {recent ? "Hide recent orders" : "Check recent orders"}
          </Button>
          {recent && <RecentOrders />}
        </div>
      )}
      {clearUnavailable && (
        <ConfirmDialog
          title="Clear unavailable food?"
          description="This clears all cart items and saved order limits. Your profile preferences stay unchanged."
          action="Clear cart"
          busy={state.busy}
          onClose={() => setClearUnavailable(false)}
          onConfirm={async () => {
            await ops.edit(clearCart, true);
            setClearUnavailable(false);
          }}
        />
      )}
    </section>
  );
}
export default function CartPage() {
  return (
    <DiscoveryGate>
      <CartContent />
    </DiscoveryGate>
  );
}

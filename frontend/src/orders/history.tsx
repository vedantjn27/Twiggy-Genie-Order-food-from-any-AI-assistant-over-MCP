import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Clock3, RotateCcw, ShoppingBag } from "lucide-react";
import { useAccount, message } from "../api/session";
import { cartOptions, type Cart } from "../api/commerce";
import { useCartOperations, useCheckout } from "../cart/state";
import { ConfirmDialog } from "../cart/dialog";
import { CartFeedback } from "../cart/cart";
import { placedDate, statusNames } from "../cart/checkout";
import { Button } from "../components/ui/button";
import { DiscoveryGate, money } from "../discovery/shared";
import {
  repeatDish,
  useHistory,
  useUsuals,
  usualsKey,
  type Usual,
} from "./data";
import "./orders.css";

function Usuals() {
  const user = useAccount((s) => s.profile)!;
  const client = useQueryClient();
  const navigate = useNavigate();
  const cart = useQuery(cartOptions(user));
  const usuals = useUsuals(user, cart.data);
  const { edit } = useCartOperations();
  const { busy, chatting, uncertain, needsRefresh } = useCheckout();
  const [choice, setChoice] = useState<{ usual: Usual; cart: Cart } | null>(
    null,
  );
  const disabled =
    busy || chatting || uncertain || needsRefresh || !cart.data || cart.isError;
  async function rebuild(selected: NonNullable<typeof choice>) {
    let changes: string[] = [];
    const success = await edit(async () => {
      const data = await repeatDish(selected.usual, selected.cart);
      changes = data.changes;
      return data.cart;
    });
    setChoice(null);
    void client.invalidateQueries({ queryKey: usualsKey(user.id) });
    if (success)
      navigate("/cart", {
        state: {
          reordered: true,
          changes,
          version: client.getQueryData<Cart>(["cart", user.id])?.version,
        },
      });
  }
  return (
    <section className="usuals">
      <h2>Your usuals</h2>
      <p className="hint">
        Pick a dish to add your last quantity to a new cart. You’ll review it
        before ordering.
      </p>
      <CartFeedback />
      {cart.isError && (
        <p role="alert">
          {message(cart.error)}{" "}
          <Button onClick={() => cart.refetch()}>Reload cart</Button>
        </p>
      )}
      {usuals.isPending ? (
        <p role="status">Finding your usuals…</p>
      ) : usuals.isError ? (
        <p role="alert">
          {message(usuals.error)}{" "}
          <Button onClick={() => usuals.refetch()}>Try again</Button>
        </p>
      ) : !usuals.data.length ? (
        <p className="hint">
          Your past dishes will appear here after you order.
        </p>
      ) : (
        <div className="usual-grid">
          {usuals.data.map((usual) => (
            <article className="usual-card surface" key={usual.item.dish_id}>
              <div className="card-title">
                <h3>{usual.item.name}</h3>
                {usual.current_price != null && (
                  <strong>{money(usual.current_price)}</strong>
                )}
              </div>
              <p>{usual.restaurant}</p>
              <p className="hint">
                {usual.item.quantity}{" "}
                {usual.item.quantity === 1 ? "portion" : "portions"} last time ·
                Ordered {usual.count} {usual.count === 1 ? "time" : "times"}
              </p>
              {usual.changes.map((change) => (
                <p key={change} className="usual-note">
                  {change}
                </p>
              ))}
              {usual.blocked.length > 0 || usual.current_price == null ? (
                <div className="dish-reasons">
                  <strong>Unavailable for this order</strong>
                  {usual.blocked.map((reason) => (
                    <p key={reason}>
                      {reason
                        .replaceAll("tree_nut", "tree nut")
                        .replace("Diet: veg.", "Your diet is vegetarian.")
                        .replace("Diet: jain.", "Your diet is Jain.")}
                    </p>
                  ))}
                </div>
              ) : (
                <Button
                  disabled={disabled}
                  onClick={() => {
                    if (cart.data) setChoice({ usual, cart: cart.data });
                  }}
                  aria-label={"Order " + usual.item.name + " again"}
                >
                  <RotateCcw size={16} />
                  Order again
                </Button>
              )}
            </article>
          ))}
        </div>
      )}
      {choice && (
        <ConfirmDialog
          title={
            choice.cart.items.length ? "Replace your cart?" : "Add your usual?"
          }
          description={
            choice.usual.item.quantity +
            " × " +
            choice.usual.item.name +
            " from " +
            choice.usual.restaurant +
            " at " +
            money(choice.usual.current_price!) +
            " each. Your order limits still apply."
          }
          action={choice.cart.items.length ? "Replace cart" : "Add to cart"}
          busy={busy}
          disabled={disabled || cart.data?.version !== choice.cart.version}
          onClose={() => setChoice(null)}
          onConfirm={() => void rebuild(choice)}
        >
          {choice.cart.items.length > 0 && (
            <>
              <p>These dishes will be removed</p>
              <ul className="replacement-items">
                {choice.cart.items.map((item) => (
                  <li key={item.dish_id}>
                    {item.quantity} × {item.name}
                  </li>
                ))}
              </ul>
            </>
          )}
        </ConfirmDialog>
      )}
    </section>
  );
}
function History() {
  const user = useAccount((s) => s.profile)!;
  const history = useHistory(user);
  const [tab, setTab] = useState<"history" | "usuals">("history");
  const orders = [
    ...new Map(
      history.data?.pages
        .flatMap((page) => page.items)
        .map((order) => [order.order_id, order]),
    ).values(),
  ];
  return (
    <section className="page orders-page">
      <div className="discovery-heading">
        <h1>Your orders</h1>
        <Button asChild variant="outline">
          <Link to="/explore">Explore food</Link>
        </Button>
      </div>
      <div className="order-switch" role="group" aria-label="Orders">
        <Button
          variant="plain"
          aria-pressed={tab === "history"}
          onClick={() => setTab("history")}
        >
          Order history
        </Button>
        <Button
          variant="plain"
          aria-pressed={tab === "usuals"}
          onClick={() => setTab("usuals")}
        >
          Your usuals
        </Button>
      </div>
      {tab === "usuals" ? (
        <Usuals />
      ) : (
        <>
          {history.isPending && <p role="status">Loading your orders…</p>}
          {history.isError && (
            <p role="alert">
              {message(history.error)}{" "}
              <Button onClick={() => history.refetch()}>Refresh orders</Button>
            </p>
          )}
          {history.isSuccess && !orders.length && (
            <div className="empty-food surface">
              <ShoppingBag size={34} />
              <h2>Ready for your first order?</h2>
              <Button asChild>
                <Link to="/genie">Ask Genie</Link>
              </Button>
            </div>
          )}
          {orders.length > 0 && (
            <ul className="history-list">
              {orders.map((order) => (
                <li key={order.order_id}>
                  <Link
                    className="history-card surface"
                    to={"/orders/" + order.order_id}
                  >
                    <div>
                      <p className="hint">{placedDate(order.placed_at)}</p>
                      <h2>
                        {order.items
                          .map((item) => item.quantity + " × " + item.name)
                          .join(" · ")}
                      </h2>
                      <p className="hint">{order.address.city}</p>
                    </div>
                    <div className="history-summary">
                      <span className={"order-status " + order.status}>
                        {statusNames[order.status]}
                      </span>
                      <strong>{money(order.total)}</strong>
                      <span className="history-action">
                        {order.status === "CANCELLED" ||
                        order.status === "DELIVERED" ? (
                          "View receipt"
                        ) : (
                          <>
                            <Clock3 size={15} />
                            Track order
                          </>
                        )}
                        <ArrowUpRight size={16} />
                      </span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {history.hasNextPage && (
            <Button
              disabled={history.isFetching}
              onClick={() => history.fetchNextPage()}
            >
              {history.isFetchingNextPage ? "Loading…" : "Show earlier orders"}
            </Button>
          )}
        </>
      )}
    </section>
  );
}
export default function Orders() {
  return (
    <DiscoveryGate>
      <History />
    </DiscoveryGate>
  );
}

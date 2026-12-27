import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import {
  ArrowLeft,
  Check,
  Clock3,
  MapPin,
  Store,
  Bike,
  ChefHat,
  ShoppingBag,
  X,
  House,
} from "lucide-react";
import { useAccount, AccountError, message } from "../api/session";
import { getOrder, type Order } from "../api/commerce";
import { useCheckout } from "../cart/state";
import { OrderSummary } from "../cart/receipt";
import { placedDate, statusNames } from "../cart/checkout";
import { ConfirmDialog } from "../cart/dialog";
import { DiscoveryGate } from "../discovery/shared";
import { Button } from "../components/ui/button";
import { followOrders } from "../chat/stream";
import { useChat } from "../chat/state";
import { cancelOrder, orderKey, historyKey, usualsKey } from "./data";
import "./orders.css";
import { CuisineImage } from "../discovery/shared";
import { GenieMascot } from "../components/genie-mascot";

const icons = {
  PLACED: ShoppingBag,
  ACCEPTED: Check,
  PREPARING: ChefHat,
  OUT_FOR_DELIVERY: Bike,
  DELIVERED: House,
  CANCELLED: X,
};
const headings = {
  PLACED: "Your order is in",
  ACCEPTED: "The restaurant accepted your order",
  PREPARING: "Your food is being prepared",
  OUT_FOR_DELIVERY: "Your order is on its way",
  DELIVERED: "Your order has arrived",
  CANCELLED: "Your order was cancelled",
};
function Timeline({ order }: { order: Order }) {
  return (
    <ol aria-label="Order progress" className="delivery-steps">
      {order.timeline.map((step) => {
        const Icon = icons[step.status];
        return (
          <li
            key={step.status}
            className={step.status + (step.reached ? " reached" : "")}
            aria-current={order.status === step.status ? "step" : undefined}
          >
            <span className="step-icon">
              <Icon size={21} aria-hidden="true" />
            </span>
            <strong>{statusNames[step.status]}</strong>
            {step.reached && (
              <time dateTime={step.at}>
                {new Date(step.at).toLocaleTimeString("en-IN", {
                  hour: "numeric",
                  minute: "2-digit",
                })}
              </time>
            )}
          </li>
        );
      })}
    </ol>
  );
}
function RouteIllustration({ status }: { status: Order["status"] }) {
  return (
    <div className={"route-picture " + status} aria-hidden="true">
      <span className="route-label">
        <MapPin size={15} />
        Illustrative route
      </span>
      <div className="route-line" />
      <span className="route-start">
        <Store size={27} />
      </span>
      <span className="route-end">
        <MapPin size={28} />
      </span>
      {status === "OUT_FOR_DELIVERY" && (
        <span className="route-bike">
          <Bike size={29} />
        </span>
      )}
    </div>
  );
}
function Tracking({ id }: { id: string }) {
  const user = useAccount((s) => s.profile)!;
  const client = useQueryClient();
  const key = orderKey(user.id, id);
  const [confirm, setConfirm] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);
  const order = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => getOrder(id, signal),
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
    refetchInterval: reconnecting ? 15000 : false,
  });
  const data = order.data;
  const terminal = data?.status === "DELIVERED" || data?.status === "CANCELLED";
  const tracking = !!data && !terminal;
  useEffect(() => {
    if (useCheckout.getState().order?.order_id === id)
      useCheckout.setState({ order: null });
  }, [id]);
  useEffect(() => {
    if (!tracking) return;
    const controller = new AbortController();
    void followOrders(
      id,
      controller.signal,
      (event) => {
        setReconnecting(false);
        void client.invalidateQueries({ queryKey: orderKey(user.id, id) });
        void client.invalidateQueries({ queryKey: historyKey(user.id) });
        if (event.status === "CANCELLED")
          void client.invalidateQueries({ queryKey: usualsKey(user.id) });
        if (useChat.getState().tracked === id)
          useChat.setState({ latest: event });
      },
      "order",
      () => setReconnecting(true),
    );
    return () => controller.abort();
  }, [id, user.id, client, tracking]);
  const cancel = useMutation({
    mutationFn: () => cancelOrder(id),
    retry: false,
    onSuccess: async (result) => {
      await client.cancelQueries({ queryKey: key });
      if (useAccount.getState().profile?.id !== user.id) return;
      client.setQueryData(key, result);
      if (useChat.getState().tracked === id)
        useChat.setState({ latest: result });
    },
    onSettled: () => {
      setConfirm(false);
      if (useAccount.getState().profile?.id !== user.id) return;
      void client.invalidateQueries({ queryKey: key });
      void client.invalidateQueries({ queryKey: historyKey(user.id) });
      void client.invalidateQueries({ queryKey: usualsKey(user.id) });
    },
  });
  return (
    <section className="page orders-page">
      <Button variant="plain" asChild>
        <Link to="/orders">
          <ArrowLeft size={17} />
          All orders
        </Link>
      </Button>
      {order.isPending ? (
        <p role="status">Finding your order…</p>
      ) : !data ? (
        <p role="alert">
          {message(order.error)}{" "}
          <Button onClick={() => order.refetch()}>Try again</Button>
        </p>
      ) : (
        <>
          <div className="tracking-title">
            <h1 aria-live="polite">{headings[data.status]}</h1>
            <p className="hint">
              Placed {placedDate(data.placed_at)} · Simulated delivery
            </p>
            <p className="hint">
              Order reference:{" "}
              <span style={{ overflowWrap: "anywhere" }}>{data.order_id}</span>
            </p>
          </div>
          <Timeline order={data} />
          {order.isError && (
            <p role="alert">
              We couldn’t refresh this order. Check again for the latest status.
            </p>
          )}
          {cancel.isError && data.status !== "CANCELLED" && (
            <p role="alert">
              {cancel.error instanceof AccountError
                ? message(cancel.error)
                : "We couldn’t confirm the cancellation. Check the latest status before trying again."}
            </p>
          )}
          <div className="tracking-grid">
            <section className="tracking-receipt surface">
              <h2>Your order</h2>
              <div className="tracking-food">
                <CuisineImage restaurantId={data.restaurant_id} cuisine="" />
                <div>
                  <strong>A little something delicious.</strong>
                  <p>{data.items.map((item) => item.name).join(" · ")}</p>
                </div>
              </div>
              <OrderSummary order={data} />
              <Button asChild variant="outline">
                <Link to="/orders">See other orders</Link>
              </Button>
            </section>
            <aside className="tracking-side">
              {!terminal && <RouteIllustration status={data.status} />}
              <div className="tracking-info surface">
                {!terminal && (
                  <div className="delivery-time">
                    <Clock3 size={27} />
                    <div>
                      <p>
                        {data.approximate_eta
                          ? "Approximate delivery time"
                          : "Estimated delivery time"}
                      </p>
                      <strong>{data.eta_minutes} min from ordering</strong>
                    </div>
                  </div>
                )}
                <p className="hint">
                  This order is simulated. No payment or delivery will take
                  place.
                </p>
                {reconnecting && !terminal && (
                  <p role="status">Reconnecting to order updates…</p>
                )}
                <Button
                  variant="outline"
                  disabled={order.isFetching}
                  onClick={() => order.refetch()}
                >
                  Refresh status
                </Button>
                {data.cancellable && !order.isError && (
                  <Button
                    variant="plain"
                    disabled={cancel.isPending || order.isFetching}
                    onClick={() => setConfirm(true)}
                  >
                    Cancel order
                  </Button>
                )}
                <Link className="tracking-genie" to="/genie">
                  <GenieMascot />
                  <span>
                    <strong>Got a craving or a question?</strong>
                    <small>Chat with Genie →</small>
                  </span>
                </Link>
              </div>
            </aside>
          </div>
          {confirm && (
            <ConfirmDialog
              title="Cancel this order?"
              description={
                data.cancellable
                  ? "You can cancel until the restaurant starts preparing your food."
                  : "Preparation has started. This order can no longer be cancelled."
              }
              action="Cancel order"
              disabled={!data.cancellable || order.isFetching || order.isError}
              busy={cancel.isPending}
              onClose={() => setConfirm(false)}
              onConfirm={() => {
                if (data.cancellable && !order.isFetching && !order.isError)
                  cancel.mutate();
              }}
            />
          )}
        </>
      )}
    </section>
  );
}
export default function OrderReceiptPage() {
  const { orderId = "" } = useParams();
  return (
    <DiscoveryGate>
      {/^[a-f0-9]{32}$/.test(orderId) ? (
        <Tracking key={orderId} id={orderId} />
      ) : (
        <p role="alert">
          This order isn’t available.{" "}
          <Link className="account-link" to="/orders">
            See your orders
          </Link>
        </p>
      )}
    </DiscoveryGate>
  );
}

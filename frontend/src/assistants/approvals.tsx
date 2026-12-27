import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import { Button } from "../components/ui/button";
import { useAccount, AccountError, message } from "../api/session";
import { OrderSummary } from "../cart/receipt";
import { ExactTotal, exactAmount, useRemaining } from "../cart/checkout";
import { useCheckout } from "../cart/state";
import { ConfirmDialog } from "../cart/dialog";
import { money } from "../discovery/shared";
import { approvalOptions, decideOrder, type Approval } from "./data";
import "./assistants.css";

function ApprovalCard({ item }: { item: Approval }) {
  const user = useAccount((s) => s.profile)!;
  const client = useQueryClient();
  const navigate = useNavigate();
  const checkout = useCheckout();
  const [busy, setBusy] = useState(false);
  const [reject, setReject] = useState(false);
  const [checked, setChecked] = useState(false);
  const [amount, setAmount] = useState("");
  const [error, setError] = useState("");
  const remaining = useRemaining(item.expires_at);
  const allergy = item.receipt.warnings.includes("UNVERIFIABLE_ALLERGY");
  const disabled =
    busy ||
    checkout.busy ||
    checkout.chatting ||
    checkout.uncertain ||
    !remaining;
  async function decide(allow: boolean) {
    if (disabled) return;
    setBusy(true);
    setError("");
    try {
      const order = await decideOrder(
        item,
        allow,
        checked,
        item.requires_ack ? Number(amount) : undefined,
      );
      if (useAccount.getState().profile?.id !== user.id) return;
      if (order) {
        client.setQueryData(["order", user.id, order.order_id], order);
        useCheckout.setState({ preview: null, allergy: null });
        navigate("/orders/" + order.order_id);
      } else toast.success("Order rejected");
    } catch (error) {
      setError(
        error instanceof AccountError
          ? message(error)
          : "Couldn’t confirm the result. Check your orders before trying again.",
      );
    } finally {
      setReject(false);
      setBusy(false);
      if (useAccount.getState().profile?.id === user.id) {
        for (const key of [
          "approvals",
          "cart",
          "recent-orders",
          "usuals",
          "menu",
          "restaurants",
        ])
          void client.invalidateQueries({ queryKey: [key, user.id] });
      }
    }
  }
  return (
    <article className="assistant-box surface">
      <h2>{item.client_label} wants to place an order</h2>
      <p className="hint">
        This is a simulated order. No payment or delivery will take place.
      </p>
      <OrderSummary order={{ ...item.snapshot, receipt: item.receipt }} />
      {remaining ? (
        <>
          <p className="hint">
            Review valid for {Math.floor(remaining / 60)}:
            {String(remaining % 60).padStart(2, "0")}
          </p>
          {allergy && (
            <label className="acknowledgement">
              <input
                type="checkbox"
                checked={checked}
                onChange={(e) => setChecked(e.target.checked)}
              />
              I understand that some allergies can’t be verified.
            </label>
          )}
          {item.requires_ack && (
            <ExactTotal
              total={item.total}
              value={amount}
              setValue={setAmount}
            />
          )}
          <div className="actions">
            <Button
              variant="outline"
              disabled={disabled}
              onClick={() => setReject(true)}
            >
              Reject order
            </Button>
            <Button
              disabled={
                disabled ||
                (allergy && !checked) ||
                (item.requires_ack && !exactAmount(amount, item.total))
              }
              onClick={() => decide(true)}
            >
              {busy ? "Updating…" : "Approve order · " + money(item.total)}
            </Button>
          </div>
        </>
      ) : (
        <p role="status">
          This request expired. Ask your assistant to prepare a fresh review.
        </p>
      )}
      {error && (
        <p role="alert">
          {error}{" "}
          <Link to="/orders" className="account-link">
            Check your orders
          </Link>
        </p>
      )}
      {reject && (
        <ConfirmDialog
          title="Reject this order?"
          description="The order won’t be placed. Your cart will still be available to edit."
          action="Reject order"
          busy={busy}
          disabled={disabled}
          onClose={() => setReject(false)}
          onConfirm={() => decide(false)}
        />
      )}
    </article>
  );
}
export default function Approvals() {
  const user = useAccount((s) => s.profile)!;
  const approvals = useQuery(approvalOptions(user.id));
  return (
    <section className="page assistant-page">
      <div className="discovery-heading">
        <h1>Order approvals</h1>
        <Button asChild variant="outline">
          <Link to="/assistants">Connected assistants</Link>
        </Button>
      </div>
      <div className="actions">
        <p className="hint">Review orders requested by your assistants.</p>
        <Button
          variant="plain"
          disabled={approvals.isFetching}
          onClick={() => approvals.refetch()}
        >
          Refresh
        </Button>
      </div>
      {approvals.isPending ? (
        <p role="status">Checking for orders…</p>
      ) : approvals.isError ? (
        <p role="alert">{message(approvals.error)}</p>
      ) : approvals.data.length ? (
        approvals.data.map((item) => (
          <ApprovalCard key={item.approval_id} item={item} />
        ))
      ) : (
        <div className="assistant-box surface">
          <h2>No orders waiting</h2>
          <p>
            {user.settings?.phone_approval
              ? "New requests will appear here."
              : "Turn on order approvals to review requests here."}
          </p>
          <Button asChild>
            <Link to="/assistants">Manage approvals</Link>
          </Button>
        </div>
      )}
    </section>
  );
}

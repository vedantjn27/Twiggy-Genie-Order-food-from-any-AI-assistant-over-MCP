import { useState } from "react";
import { Button } from "../components/ui/button";
import { OrderSummary } from "../cart/receipt";
import { ExactTotal, exactAmount, useRemaining } from "../cart/checkout";
import { money } from "../discovery/shared";
import type { Group, GroupPreview } from "./data";

export function Review({
  group,
  preview,
  disabled,
  place,
  close,
}: {
  group: Group;
  preview: GroupPreview;
  disabled: boolean;
  place: (amount?: number) => void;
  close: () => void;
}) {
  const [amount, setAmount] = useState("");
  const remaining = useRemaining(preview.expires_at);
  return (
    <section className="group-box surface">
      <h2>Review your group order</h2>
      <p className="hint">
        This is a simulated order. No payment or delivery will take place.
      </p>
      <OrderSummary order={{ ...preview.snapshot, receipt: preview.receipt }} />
      <h3>Each person’s share</h3>
      <p className="hint">
        Personal dishes go to the person who chose them. Shared food, delivery
        and taxes are split evenly, with any extra rupees assigned in joining
        order.
      </p>
      <dl className="cart-totals">
        {preview.split.map((part) => (
          <div key={part.member_id}>
            <dt>
              {group.members.find((m) => m.id === part.member_id)?.name}
              {part.member_id === group.my_member_id ? " (you)" : ""}
            </dt>
            <dd>{money(part.amount)}</dd>
          </div>
        ))}
      </dl>
      {remaining > 0 ? (
        <>
          <p className="hint">
            Review valid for {Math.floor(remaining / 60)}:
            {String(remaining % 60).padStart(2, "0")}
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
              disabled ||
              (preview.requires_ack && !exactAmount(amount, preview.total))
            }
            onClick={() =>
              place(preview.requires_ack ? Number(amount) : undefined)
            }
          >
            Confirm group order · {money(preview.total)}
          </Button>
        </>
      ) : (
        <p role="alert">
          This review expired. Return to your group and review it again.
        </p>
      )}
      <Button variant="plain" disabled={disabled} onClick={close}>
        Back to group
      </Button>
    </section>
  );
}
export function AllergyConsent({
  disabled,
  accept,
  close,
}: {
  disabled: boolean;
  accept: () => void;
  close: () => void;
}) {
  const [checked, setChecked] = useState(false);
  return (
    <section className="group-box surface">
      <h2>Check allergies before continuing</h2>
      <p className="food-warning">
        We can’t verify some members’ allergies with the available ingredient
        information. Kitchen cross-contact is also unknown.
      </p>
      <label className="acknowledgement">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
        />
        I understand these allergies can’t be verified and want to review the
        order.
      </label>
      <Button disabled={!checked || disabled} onClick={accept}>
        Continue to review
      </Button>
      <Button disabled={disabled} variant="plain" onClick={close}>
        Back to group
      </Button>
    </section>
  );
}

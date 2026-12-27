import { Check, Info } from "lucide-react";
import type { Cart, Order, Receipt } from "../api/commerce";
import { money } from "../discovery/shared";
export function Totals({ totals }: { totals: Cart["totals"] }) {
  return (
    <dl className="cart-totals">
      <div>
        <dt>Items</dt>
        <dd>{money(totals.subtotal)}</dd>
      </div>
      <div>
        <dt>Delivery</dt>
        <dd>{money(totals.delivery_fee)}</dd>
      </div>
      <div>
        <dt>Taxes</dt>
        <dd>{money(totals.tax)}</dd>
      </div>
      <div className="grand-total">
        <dt>Total</dt>
        <dd>{money(totals.total)}</dd>
      </div>
    </dl>
  );
}
export const warningText: Record<string, string> = {
  OVER_DEFAULT_BUDGET: "This total is above your usual budget.",
  APPROXIMATE_ETA: "Delivery time is an estimate for your city.",
  UNVERIFIABLE_ALLERGY:
    "Some of your allergies cannot be checked with the available ingredient information.",
  HIGH_VALUE_ACK_REQUIRED: "You’ll be asked to confirm the exact total.",
};
export function Warnings({ warnings }: { warnings: string[] }) {
  return (
    warnings.length > 0 && (
      <ul className="food-warning">
        {warnings.map((w) => (
          <li key={w}>
            {warningText[w] ??
              "Please review your order details before continuing."}
          </li>
        ))}
      </ul>
    )
  );
}
export function ReceiptView({ receipt }: { receipt: Receipt }) {
  const labels: Record<string, string> = {
    group:
      "Personal dishes checked for their owners and shared dishes checked for everyone",
    restaurant: "All dishes are from one restaurant",
    diet: "Your dietary preferences",
    allergen: "Your listed allergen exclusions",
    city: "Your delivery city",
    open: "Restaurant availability",
    max_total: "Your order budget",
    max_eta_minutes: "Your delivery time limit",
    min_spice: "Your minimum spice level",
    max_spice: "Your maximum spice level",
    unverifiable_allergies: "Allergies we cannot verify",
    default_budget: "Your usual budget",
    eta_source: "Approximate delivery time",
  };
  return (
    <section className="receipt-checks">
      <h3>Your food preferences</h3>
      <ul>
        {receipt.checks.map((check, i) => (
          <li key={check.rule + i}>
            <span aria-hidden="true">
              {check.status === "pass" ? (
                <Check size={17} />
              ) : (
                <Info size={17} />
              )}
            </span>
            <span>
              {labels[check.rule] ?? "Food preferences"}
              <small>
                {check.status === "pass"
                  ? "Checked"
                  : check.status === "fail"
                    ? "Needs changing"
                    : "Please review"}
              </small>
            </span>
          </li>
        ))}
      </ul>
      <div className="food-warning">
        {receipt.cannot_verify.map((note, i) => (
          <p key={i}>
            {note
              .replace(
                "The catalog cannot verify some members' allergies.",
                "Some members’ allergies cannot be verified.",
              )
              .replace(
                "The catalog cannot verify:",
                "Ingredient information is missing for:",
              )
              .replace(
                "Acknowledgement is required.",
                "Please review before continuing.",
              )
              .replace(
                "Only declared allergens are checked. Kitchen cross-contact is not in the data.",
                "We check listed allergens only. We can’t verify whether food comes into contact with allergens in the kitchen.",
              )}
          </p>
        ))}
      </div>
      <Warnings warnings={receipt.warnings} />
    </section>
  );
}
export function OrderSummary({
  order,
}: {
  order: Pick<
    Order,
    | "items"
    | "totals"
    | "address"
    | "eta_minutes"
    | "approximate_eta"
    | "receipt"
  >;
}) {
  return (
    <>
      <ul className="receipt-items">
        {order.items.map((item) => (
          <li key={item.dish_id}>
            <span>
              {item.quantity} × {item.name}
              <small>{money(item.unit_price)} each</small>
            </span>
            <strong>{money(item.line_total)}</strong>
          </li>
        ))}
      </ul>
      <Totals totals={order.totals} />
      <div className="delivery-summary">
        <h3>Deliver to</h3>
        <p>{order.address.line}</p>
        <p>{order.address.city}</p>
        <p>
          {order.approximate_eta
            ? "Approximate delivery"
            : "Estimated delivery"}
          : {order.eta_minutes} min
        </p>
      </div>
      <ReceiptView receipt={order.receipt} />
    </>
  );
}

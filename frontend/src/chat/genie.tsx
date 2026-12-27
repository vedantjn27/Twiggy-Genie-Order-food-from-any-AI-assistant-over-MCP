import { RequestContext } from "./request-context";
import { GenieMascot } from "../components/genie-mascot";
import { CuisineImage } from "../discovery/shared";
import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import {
  ArrowUp,
  Plus,
  Square,
  MapPin,
  ShoppingBag,
  Mic,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useAccount, profilePreferences } from "../api/session";
import { cartOptions } from "../api/commerce";
import { useMeal, mealRequest } from "../meal";
import { Button } from "../components/ui/button";
import { MiniCart, CartFeedback } from "../cart/cart";
import { useCheckout } from "../cart/state";
import { OrderSummary, ReceiptView } from "../cart/receipt";
import {
  ExactTotal,
  exactAmount,
  statusNames,
  useRemaining,
} from "../cart/checkout";
import { money, AllergyNote } from "../discovery/shared";
import { followOrders, type Input } from "./stream";
import {
  useChat,
  send,
  stop,
  resume,
  newChat,
  reconcile,
  type Turn,
} from "./state";
import "./genie.css";
import { VoiceDialog } from "./voice-dialog";
import { useSpeech } from "./speech";

type Reply = (input: Input, label: string) => void;
function Review({
  turn,
  reply,
  stale,
  remaining,
}: {
  turn: Turn;
  reply: Reply;
  stale: boolean;
  remaining: number;
}) {
  const review = turn.review!;
  const [value, setValue] = useState("");
  const [checked, setChecked] = useState(false);
  return (
    <div className="genie-review">
      <h3>Review your order</h3>
      <p className="hint">
        This is a simulated order. No payment or delivery will take place.
      </p>
      <OrderSummary order={review} />
      {stale || !remaining ? (
        <p role="alert">
          {stale ? "Your cart changed." : "This review expired."}{" "}
          <Link className="account-link" to="/cart">
            Review your latest cart
          </Link>{" "}
          <Button
            variant="plain"
            onClick={() => reply({ text: "no" }, "Keep my cart")}
          >
            Dismiss review
          </Button>
        </p>
      ) : (
        <>
          <p className="hint">
            Review valid for {Math.floor(remaining / 60)}:
            {String(remaining % 60).padStart(2, "0")}
          </p>
          {turn.amount ? (
            <>
              <ExactTotal
                value={value}
                setValue={setValue}
                total={turn.amount}
              />
              <Button
                disabled={!exactAmount(value, turn.amount)}
                onClick={() =>
                  reply(
                    { acknowledged_total: Number(value) },
                    "I confirm " + money(turn.amount!),
                  )
                }
              >
                Confirm total and place order
              </Button>
            </>
          ) : (
            <>
              {review.receipt.warnings.includes("UNVERIFIABLE_ALLERGY") && (
                <label className="acknowledgement">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) => setChecked(e.target.checked)}
                  />
                  I understand that some allergies can’t be checked.
                </label>
              )}
              <Button
                disabled={
                  review.receipt.warnings.includes("UNVERIFIABLE_ALLERGY") &&
                  !checked
                }
                onClick={() =>
                  reply({ text: "yes" }, "Yes, confirm " + money(review.total))
                }
              >
                {review.requires_ack
                  ? "Continue to amount confirmation"
                  : "Confirm order · " + money(review.total)}
              </Button>
            </>
          )}
          <Button
            variant="plain"
            onClick={() => reply({ text: "no" }, "No, keep my cart")}
          >
            Don't order
          </Button>
        </>
      )}
    </div>
  );
}
function Warning({ turn, reply }: { turn: Turn; reply: Reply }) {
  const [checked, setChecked] = useState(false);
  return (
    <div className="genie-review">
      <ReceiptView receipt={turn.warning!} />
      <label className="acknowledgement">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
        />
        I understand that these allergies can’t be verified. I want to review
        the order.
      </label>
      <Button
        disabled={!checked}
        onClick={() =>
          reply(
            { acknowledge_unverifiable: true },
            "I understand the allergy warning",
          )
        }
      >
        Continue to review
      </Button>
      <Button
        variant="plain"
        onClick={() => reply({ text: "no" }, "No, keep my cart")}
      >
        Don't order
      </Button>
    </div>
  );
}
function display(text: string) {
  return text
    .replaceAll(
      "Delivery estimates use the city's restaurant centroid.",
      "Delivery times are approximate for your city.",
    )
    .replaceAll("OUT_FOR_DELIVERY", "Out for delivery")
    .replace(
      /\b(PLACED|ACCEPTED|PREPARING|DELIVERED|CANCELLED)\b/g,
      (s) => s[0] + s.slice(1).toLowerCase(),
    )
    .replace(/\b(?:D\d{4}|R\d{3}|[a-f0-9]{32})\b/g, "")
    .replaceAll("ETA", "Estimated delivery");
}
function ReplyCard({
  turn,
  reply,
  stale,
  remaining,
}: {
  turn: Turn;
  reply?: Reply;
  stale: boolean;
  remaining: number;
}) {
  const latest = useChat((s) => s.latest);
  const order = latest?.order_id === turn.order?.order_id ? latest : turn.order;
  return (
    <article className={"genie-message " + turn.role}>
      {turn.role === "assistant" && (
        <span className="genie-icon">
          <GenieMascot />
        </span>
      )}
      <div className="genie-bubble">
        <p className="genie-text">
          {turn.role === "assistant" ? display(turn.text) : turn.text}
        </p>
        {turn.options?.map((option, index) => (
          <div key={option.id} className="genie-option">
            <CuisineImage restaurantId={option.restaurant_id} cuisine="" />
            <div>
              <strong>{option.name}</strong>
              <small>
                {option.restaurant} · {money(option.price)} each
              </small>
            </div>
            {reply && (
              <Button
                variant="outline"
                onClick={() =>
                  reply(
                    { text: "option " + (index + 1) },
                    "Add " + option.name + " from " + option.restaurant,
                  )
                }
              >
                Add
              </Button>
            )}
            <Link
              className="account-link"
              to={"/explore/" + option.restaurant_id}
            >
              Menu
            </Link>
          </div>
        ))}
        <AllergyNote items={turn.allergies ?? []} />
        {turn.blocked?.blocked_by?.map(({ constraint, nearest_available }) => {
          const hint: Record<string, string> = {
            max_price: "Dish price from ₹",
            max_eta_minutes: "Delivery from (minutes) ",
            min_rating: "Rating up to ",
            min_spice: "Spice up to ",
            max_spice: "Spice from ",
            cuisine: "Other cuisine available: ",
          };
          return (
            hint[constraint] && (
              <p key={constraint} className="hint">
                {hint[constraint]}
                {nearest_available}
              </p>
            )
          );
        })}
        {turn.steps.length > 0 && (
          <details className="genie-steps">
            <summary>How Genie helped</summary>
            <ol>
              {turn.steps.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          </details>
        )}
        {reply && turn.warning && <Warning turn={turn} reply={reply} />}
        {reply && turn.review && (
          <Review
            turn={turn}
            reply={reply}
            stale={stale}
            remaining={remaining}
          />
        )}
        {order && (
          <Link className="genie-order" to={"/orders/" + order.order_id}>
            {statusNames[order.status]} · View order
          </Link>
        )}
      </div>
    </article>
  );
}
export default function Genie() {
  const user = useAccount((s) => s.profile)!;
  const client = useQueryClient();
  const chat = useChat();
  const { busy, uncertain, needsRefresh } = useCheckout();
  const cart = useQuery(cartOptions(user));
  const { craving, setCraving, preferences, setPreferences } = useMeal();
  const bottom = useRef<HTMLDivElement>(null);
  const last = chat.turns.at(-1);
  const ready = chat.mode === "ready" && !busy && !uncertain && !needsRefresh;
  const stale =
    chat.cartVersion !== cart.data?.version ||
    chat.profileVersion !== user.profile_version ||
    cart.isError ||
    !cart.data;
  const draft =
    JSON.stringify(preferences) !== JSON.stringify(profilePreferences(user));
  const text = draft ? mealRequest(craving, preferences) : craving.trim();
  const blocked = chat.pending || !!last?.review || !!last?.warning;
  const [voiceOpen, setVoiceOpen] = useState(false);
  const speech = useSpeech(last, chat.mode === "ready" && !voiceOpen);
  const remaining = useRemaining(last?.review?.expires_at);
  const voiceAllowed =
    ready &&
    !chat.pending &&
    !last?.warning &&
    !last?.amount &&
    (!last?.review ||
      (!stale &&
        remaining > 0 &&
        !last.review.receipt.warnings.includes("UNVERIFIABLE_ALLERGY")));
  useEffect(() => {
    void resume();
  }, [user.id]);
  useEffect(() => {
    if (!chat.id) return;
    const controller = new AbortController();
    void followOrders(chat.id, controller.signal, (event) => {
      useChat.setState({ latest: event, tracked: event.order_id });
      if (event.status === "CANCELLED")
        void client.invalidateQueries({ queryKey: ["usuals", user.id] });
      void client.invalidateQueries({
        queryKey: ["order", user.id, event.order_id],
      });
      void client.invalidateQueries({ queryKey: ["recent-orders", user.id] });
    });
    return () => controller.abort();
  }, [chat.id, user.id, client]);
  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: "nearest" });
  }, [chat.turns.length, chat.mode]);
  const reply: Reply = (input, label) => {
    if (ready) void send(client, input, label);
  };
  return (
    <section className="genie-layout">
      <div className="genie-panel surface">
        <div className="genie-header">
          <div>
            <h1>Ask Genie</h1>
            <Link to="/profile" className="genie-city">
              <MapPin size={15} />
              {user.city}
            </Link>
          </div>
          <Button
            variant="outline"
            disabled={chat.mode !== "ready"}
            onClick={newChat}
          >
            <Plus size={16} />
            New chat
          </Button>
        </div>
        <div
          className="genie-thread"
          role="log"
          aria-label="Conversation with Genie"
          aria-live="polite"
          aria-relevant="additions"
        >
          {!chat.turns.length && chat.mode === "ready" && (
            <div className="genie-intro">
              <GenieMascot />
              <h2>What are you craving?</h2>
              <p>
                Tell me what you like, how hungry you are and what you’d like to
                spend.
              </p>
              <Button asChild variant="outline">
                <Link to="/explore">Explore restaurants</Link>
              </Button>
            </div>
          )}
          {chat.turns.map((turn, index) => (
            <ReplyCard
              key={index}
              turn={turn}
              stale={stale}
              remaining={remaining}
              reply={
                ready && turn === last && !chat.pending ? reply : undefined
              }
            />
          ))}
          {chat.mode === "sending" && (
            <p role="status">{last?.steps.at(-1) ?? "Thinking"}…</p>
          )}
          {chat.mode === "restoring" && <p role="status">Opening your chat…</p>}
          {chat.mode === "checking" && (
            <p role="status">Checking your cart and recent orders…</p>
          )}
          {chat.error && (
            <p role="alert">
              {chat.error}{" "}
              <Link to="/cart" className="account-link">
                Check recent orders
              </Link>
            </p>
          )}
          {chat.mode === "interrupted" && (
            <Button onClick={() => reconcile(client)}>Check again</Button>
          )}
          {chat.pending && (
            <div className="food-warning">
              Review your cart again before ordering.{" "}
              <Link className="account-link" to="/cart">
                Open cart
              </Link>{" "}
              or start a new chat.
            </div>
          )}
          {chat.tracked &&
            !chat.turns.some((t) => t.order?.order_id === chat.tracked) && (
              <Link className="genie-order" to={"/orders/" + chat.tracked}>
                {chat.latest ? statusNames[chat.latest.status] + " · " : ""}View
                order
              </Link>
            )}
          <CartFeedback />
          <div ref={bottom} />
        </div>
        <div className="genie-footer">
          {draft && <RequestContext preferences={preferences} />}
          {chat.mode === "ready" && !blocked && cart.data?.items.length ? (
            <div className="genie-suggestions">
              <Button
                variant="outline"
                disabled={!ready}
                onClick={() => reply({ text: "make it two" }, "Make it two")}
              >
                Make it two
              </Button>
              <Button
                variant="outline"
                disabled={!ready}
                onClick={() => reply({ text: "less spicy" }, "Less spicy")}
              >
                Less spicy
              </Button>
              <Button asChild variant="outline">
                <Link to="/cart">Review cart</Link>
              </Button>
            </div>
          ) : null}
          {speech.error && <p role="alert">{speech.error}</p>}
          {draft && craving.trim() && <p className="hint">{text}</p>}
          {text.length > 2000 && (
            <p role="alert">Shorten your request to 2,000 characters.</p>
          )}
          <form
            className="genie-composer"
            onSubmit={(event) => {
              event.preventDefault();
              if (!ready || !craving.trim() || text.length > 2000 || blocked)
                return;
              reply({ text }, text);
              if (draft) setPreferences(profilePreferences(user));
            }}
          >
            <Button
              type="button"
              variant="plain"
              aria-label="Talk to Genie"
              disabled={!voiceAllowed}
              onClick={() => {
                speech.stop();
                setVoiceOpen(true);
              }}
            >
              <Mic size={21} />
            </Button>
            <textarea
              aria-label="Message Genie"
              placeholder={
                blocked ? "Review your order above" : "Ask Genie about food…"
              }
              rows={2}
              maxLength={2000}
              disabled={!ready || blocked}
              value={craving}
              onChange={(e) => setCraving(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
            />
            {chat.mode === "sending" ? (
              <Button type="button" aria-label="Stop reply" onClick={stop}>
                <Square size={18} />
              </Button>
            ) : (
              <Button
                aria-label="Send message"
                type="submit"
                disabled={
                  !ready || blocked || !craving.trim() || text.length > 2000
                }
              >
                <ArrowUp size={21} />
              </Button>
            )}
          </form>
          <div className="genie-links">
            <Link to="/preferences">Food preferences</Link>
            {speech.supported && (
              <button
                type="button"
                aria-pressed={speech.enabled}
                onClick={speech.toggle}
              >
                {speech.enabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
                {speech.playing ? "Stop speaking" : "Speak replies"}
              </button>
            )}
            <Link to="/cart">
              <ShoppingBag size={15} />
              Your cart {cart.data?.items.length ? money(cart.data.total) : ""}
            </Link>
          </div>
        </div>
      </div>
      <MiniCart />
      {voiceOpen && (
        <VoiceDialog
          reviewing={!!last?.review}
          onClose={() => setVoiceOpen(false)}
          disabled={!voiceAllowed}
          compose={(value) =>
            draft && !last?.review
              ? mealRequest(value, preferences)
              : value.trim()
          }
          onSend={(value, language) => {
            if (!voiceAllowed) return;
            setVoiceOpen(false);
            void send(
              client,
              { text: value, input_mode: "voice" },
              value,
              language,
            );
            if (draft && !last?.review)
              setPreferences(profilePreferences(user));
          }}
        />
      )}
    </section>
  );
}

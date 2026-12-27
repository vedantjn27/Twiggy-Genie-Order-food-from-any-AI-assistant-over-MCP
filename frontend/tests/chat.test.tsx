// @vitest-environment node
import { it, expect, vi, beforeEach, afterEach } from "vitest";
import { QueryClient } from "@tanstack/react-query";
import { accountStream, accountRequest, useAccount } from "../src/api/session";
import { sendTurn, followOrders } from "../src/chat/stream";
import { send, useChat } from "../src/chat/state";
import { cartKey } from "../src/api/commerce";
import { useCheckout } from "../src/cart/state";

vi.mock("../src/api/session", async (original) => ({
  ...(await original<typeof import("../src/api/session")>()),
  accountStream: vi.fn(),
  accountRequest: vi.fn(),
}));
const id = "a".repeat(32);
const stream = vi.mocked(accountStream);
const request = vi.mocked(accountRequest);
function body(...events: [string, unknown][]) {
  const raw =
    ": heartbeat\r\n\r\n" +
    events
      .map(
        ([name, value]) =>
          "event: " + name + "\r\ndata: " + JSON.stringify(value) + "\r\n\r\n",
      )
      .join("");
  const bytes = new TextEncoder().encode(raw);
  return new ReadableStream<Uint8Array<ArrayBuffer>>({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  });
}
const session = {
  id,
  state: "IDLE",
  messages: [],
  focus_dish_ids: [],
  tracked_order_id: null,
  updated_at: new Date().toISOString(),
  pending_total: null,
  expires_at: null,
};
const cart = {
  restaurant_id: "R001",
  items: [
    {
      dish_id: "D0001",
      name: "Dosa",
      quantity: 1,
      unit_price: 200,
      line_total: 200,
    },
  ],
  totals: { subtotal: 200, delivery_fee: 20, tax: 10, total: 230 },
  total: 230,
  eta_minutes: 25,
  approximate_eta: false,
  version: 2,
  contract: { exclude_allergens: [], unverifiable_allergies: [] },
  warnings: [],
  blocked_reasons: [],
};
const review = {
  ...cart,
  prep_minutes: 10,
  travel_minutes: 15,
  address: {
    city: "Pune",
    line: "Test street",
    lat: 18,
    lng: 73,
    source: "user_coordinates" as const,
  },
  receipt: {
    checks: [],
    cannot_verify: [],
    warnings: ["HIGH_VALUE_ACK_REQUIRED"],
    cart_fingerprint: "test",
  },
  expires_at: new Date(Date.now() + 60000).toISOString(),
  requires_ack: true,
};
const client = new QueryClient();
beforeEach(() => {
  useAccount.setState(
    {
      status: "ready",
      profile: {
        id: "owner",
        name: "Test",
        city: "Pune",
        diet: "veg",
        allergens: [],
        unverifiable_allergies: [],
        profile_version: 1,
        settings: { phone_approval: true },
      },
    },
    true,
  );
  request.mockImplementation(async (path) =>
    path === "cart/items"
      ? cart
      : path.startsWith("orders?")
        ? { items: [], next_cursor: null }
        : session,
  );
});
afterEach(() => {
  useAccount.setState({ status: "guest", profile: null }, true);
  client.clear();
  vi.resetAllMocks();
  vi.useRealTimers();
});
it("joins fragmented Unicode, preserves spaces and handles heartbeat comments", async () => {
  stream.mockResolvedValueOnce(
    body(
      ["token", { text: "Total " }],
      ["token", { text: "₹230" }],
      ["done", {}],
    ),
  );
  let reply = "";
  await sendTurn(
    id,
    { text: "cart" },
    new AbortController().signal,
    (event) => {
      if (event.name === "token") reply += event.data.text;
    },
  );
  expect(reply).toBe("Total ₹230");
});
it("does not accept a failed or truncated turn as completed", async () => {
  stream
    .mockResolvedValueOnce(
      body(["error", { code: "TURN_TIMEOUT" }], ["done", {}]),
    )
    .mockResolvedValueOnce(body(["token", { text: "partial" }]));
  const turn = () =>
    sendTurn(id, { text: "test" }, new AbortController().signal, vi.fn());
  await expect(turn()).rejects.toThrow("TURN_TIMEOUT");
  await expect(turn()).rejects.toThrow("Interrupted reply");
});
it("keeps the original review for a second confirmation and rejects a mismatched total", async () => {
  stream
    .mockResolvedValueOnce(
      body(
        ["cart_updated", cart],
        ["preview", review],
        ["token", { text: "Confirm?" }],
        ["done", {}],
      ),
    )
    .mockResolvedValueOnce(
      body(
        ["high_value_ack", { total: 230 }],
        ["token", { text: "Check total" }],
        ["done", {}],
      ),
    )
    .mockResolvedValueOnce(
      body(
        [
          "order_placed",
          {
            order_id: id,
            status: "PLACED",
            eta_minutes: 25,
            approximate_eta: false,
            simulated: true,
          },
        ],
        ["token", { text: "Placed" }],
        ["done", {}],
      ),
    );
  await send(client, { text: "Order dosa" }, "Order dosa");
  expect(client.getQueryData(cartKey("owner"))).toEqual(cart);
  await send(client, { text: "haan", input_mode: "voice" }, "haan", "hi");
  expect(stream.mock.calls[1]?.[2]).toEqual({
    text: "haan",
    input_mode: "voice",
  });
  await send(client, { text: "yes, ₹230", input_mode: "voice" }, "yes, ₹230");
  expect(useChat.getState().turns.at(-1)?.review?.total).toBe(230);
  await send(client, { acknowledged_total: 229 }, "Wrong amount");
  expect(stream).toHaveBeenCalledTimes(2);
  await send(client, { acknowledged_total: 230 }, "Confirm amount");
  expect(stream.mock.calls[2]?.[2]).toEqual({ acknowledged_total: 230 });
  expect(useChat.getState().tracked).toBe(id);
});
it("checks session, cart and orders after a lost confirmation without sending it twice", async () => {
  useChat.setState({
    id,
    cartVersion: 2,
    profileVersion: 1,
    turns: [
      { role: "assistant", text: "Review", steps: [], review, amount: 230 },
    ],
  });
  client.setQueryData(cartKey("owner"), cart);
  stream.mockRejectedValueOnce(new Error("Lost connection"));
  await send(client, { acknowledged_total: 230 }, "Confirm");
  expect(stream).toHaveBeenCalledTimes(1);
  expect(request.mock.calls.map((call) => call[0])).toEqual([
    "chat/sessions/" + id,
    "cart/items",
    "orders?limit=10",
  ]);
  expect(useCheckout.getState().chatting).toBe(false);
  expect(useChat.getState().mode).toBe("ready");
});
it("resumes order updates with the last event ID", async () => {
  vi.useFakeTimers();
  const controller = new AbortController();
  const raw =
    "id: " +
    id +
    ":PLACED\nevent: order_status\ndata: " +
    JSON.stringify({
      order_id: id,
      status: "PLACED",
      eta_minutes: 25,
      approximate_eta: false,
      simulated: true,
    }) +
    "\n\n";
  stream
    .mockResolvedValueOnce(
      new ReadableStream({
        start(c) {
          c.enqueue(new TextEncoder().encode(raw));
          c.close();
        },
      }),
    )
    .mockImplementationOnce(async () => {
      controller.abort();
      return body();
    });
  const task = followOrders(id, controller.signal, vi.fn());
  await vi.advanceTimersByTimeAsync(1100);
  await task;
  expect(stream.mock.calls[1]?.[3]).toBe(id + ":PLACED");
});
it("ends a delivery stream at the final status instead of reconnecting", async () => {
  const controller = new AbortController();
  const receive = vi.fn();
  stream.mockResolvedValueOnce(
    body([
      "order_status",
      {
        order_id: id,
        status: "DELIVERED",
        eta_minutes: 25,
        approximate_eta: false,
        simulated: true,
      },
    ]),
  );
  await followOrders(id, controller.signal, receive, "order");
  expect(receive).toHaveBeenCalledTimes(1);
  expect(stream).toHaveBeenCalledWith(
    "orders/" + id + "/events",
    controller.signal,
    undefined,
    "",
  );
});

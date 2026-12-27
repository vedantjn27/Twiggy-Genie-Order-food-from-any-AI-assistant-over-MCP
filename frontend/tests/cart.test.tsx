import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  act,
  cleanup,
  render,
  renderHook,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router";
import type { ReactNode } from "react";
import { AccountError, accountRequest, useAccount } from "../src/api/session";
import {
  cartKey,
  placeOrder,
  saveLimits,
  type Cart,
  type Preview,
  type Order,
  type Receipt,
} from "../src/api/commerce";
import { useCartOperations, useCheckout } from "../src/cart/state";
import { AddDish } from "../src/cart/cart";
import CartPage from "../src/cart/checkout";
import { Limits } from "../src/cart/limits";
import Orders from "../src/orders/history";
import Tracking from "../src/orders/tracking";
import { orderKey } from "../src/orders/data";
vi.mock("../src/chat/stream", () => ({ followOrders: vi.fn() }));
vi.mock("../src/api/session", async (original) => ({
  ...(await original<typeof import("../src/api/session")>()),
  accountRequest: vi.fn(),
}));
vi.mock("../src/api/catalog", () => ({
  catalog: {
    queryKey: ["test-meta"],
    queryFn: async () => ({
      diets: ["veg", "jain"],
      allergens: ["peanut", "dairy"],
    }),
  },
}));
const user = {
  id: "test-cart-user",
  name: "Test User",
  city: "Pune",
  diet: "veg" as const,
  allergens: ["peanut" as const],
  unverifiable_allergies: [],
  profile_version: 1,
  settings: { phone_approval: true },
  address: { line: "Test address", lat: 18.5, lng: 73.8 },
};
const cart: Cart = {
  restaurant_id: "R001",
  items: [
    {
      dish_id: "D0001",
      name: "Test Paneer",
      unit_price: 240,
      quantity: 1,
      line_total: 240,
    },
  ],
  totals: { subtotal: 240, delivery_fee: 30, tax: 12, total: 282 },
  total: 282,
  eta_minutes: 30,
  approximate_eta: false,
  version: 2,
  contract: { exclude_allergens: [], unverifiable_allergies: [] },
  warnings: [],
  blocked_reasons: [],
};
const receipt: Receipt = {
  checks: [{ rule: "diet", status: "pass", detail: "Test diet check" }],
  cannot_verify: [
    "Only declared allergens are checked. Kitchen cross-contact is not in the data.",
  ],
  warnings: [],
  cart_fingerprint: "test-only-fingerprint",
};
const makePreview = (): Preview => ({
  restaurant_id: "R001",
  items: cart.items,
  totals: cart.totals,
  total: cart.total,
  eta_minutes: 30,
  approximate_eta: false,
  address: {
    city: "Pune",
    line: "Test address",
    lat: 18.5,
    lng: 73.8,
    source: "user_coordinates",
  },
  receipt,
  prep_minutes: 20,
  travel_minutes: 10,
  confirmation_id: "test-only-confirmation",
  expires_at: new Date(Date.now() + 60000).toISOString(),
  requires_ack: false,
});
let preview: Preview;
let order: Order;
let client: QueryClient;
const request = vi.mocked(accountRequest);
function wrapper({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/cart"]}>{children}</MemoryRouter>
    </QueryClientProvider>
  );
}
function mountCart() {
  render(
    <Routes>
      <Route path="/cart" element={<CartPage />} />
      <Route path="/orders/:id" element={<p>Order saved</p>} />
    </Routes>,
    { wrapper },
  );
}
const writes = () =>
  request.mock.calls.filter(
    ([path, method]) => path === "orders" && method === "POST",
  );
beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  });
  useAccount.setState({ status: "ready", profile: user }, true);
  useCheckout.setState(useCheckout.getInitialState(), true);
  preview = makePreview();
  order = {
    ...preview,
    order_id: "a".repeat(32),
    status: "PLACED",
    placed_at: new Date().toISOString(),
    timeline: [],
    cancellable: true,
    simulated: true,
  };
  client.setQueryData(cartKey(user.id), cart);
  request.mockImplementation(async (path, method) => {
    if (path === "cart/items" && method === "GET") return cart;
    if (path === "cart/items" && method === "POST")
      return { ...cart, version: 3 };
    if (path.startsWith("cart/constraints/")) return cart;
    if (path === "orders/preview") return preview;
    if (path === "orders" && method === "POST") return order;
    if (path.startsWith("orders?")) return { items: [], next_cursor: null };
    if (path.startsWith("orders/")) return order;
    if (path === "restaurants/search") return { restaurants: [] };
    throw new Error("Unexpected test request: " + path);
  });
});
afterEach(() => {
  cleanup();
  client.clear();
  request.mockReset();
  useCheckout.setState(useCheckout.getInitialState(), true);
});
describe("Cart and checkout", () => {
  it("stops a cancellation if preparation begins while the dialog is open", async () => {
    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={["/orders/" + order.order_id]}>
          <Routes>
            <Route path="/orders/:orderId" element={<Tracking />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    await userEvent.click(
      await screen.findByRole("button", { name: "Cancel order" }),
    );
    expect(screen.getByRole("dialog")).toBeTruthy();
    act(() =>
      client.setQueryData(orderKey(user.id, order.order_id), {
        ...order,
        status: "PREPARING",
        cancellable: false,
      }),
    );
    await waitFor(() =>
      expect(
        (
          screen.getByRole("button", {
            name: "Cancel order",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(true),
    );
    expect(request.mock.calls.some(([path]) => path.endsWith("/cancel"))).toBe(
      false,
    );
  });
  it("shows a changed price, blocks unavailable usuals and asks before replacing the cart", async () => {
    const usual = {
      restaurant_id: "R002",
      restaurant: "Test Kitchen",
      item: { ...cart.items[0], dish_id: "D0002", name: "Test Dosa" },
      count: 2,
      current_price: 250,
      changes: ["Price changed from ₹240 to ₹250 per portion."],
      blocked: [],
    };
    const original = request.getMockImplementation()!;
    request.mockImplementation(async (...args) => {
      if (args[0] === "preferences/usuals")
        return [
          usual,
          {
            ...usual,
            item: { ...usual.item, dish_id: "D0003", name: "Peanut curry" },
            changes: [],
            blocked: ["Declared allergens: peanut."],
          },
        ];
      if (args[0] === "preferences/usuals/reorder")
        return {
          cart: { ...cart, version: 3, items: [usual.item] },
          changes: usual.changes,
        };
      return original(...args);
    });
    render(
      <Routes>
        <Route path="/cart" element={<Orders />} />
      </Routes>,
      { wrapper },
    );
    await userEvent.click(screen.getByRole("button", { name: "Your usuals" }));
    expect(await screen.findByText(usual.changes[0]!)).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Order Peanut curry again" }),
    ).toBeNull();
    await userEvent.click(
      screen.getByRole("button", { name: "Order Test Dosa again" }),
    );
    expect(screen.getByRole("dialog").textContent).toContain("Test Paneer");
    expect(request.mock.calls.some(([path]) => path.endsWith("/reorder"))).toBe(
      false,
    );
    await userEvent.click(screen.getByRole("button", { name: "Replace cart" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "preferences/usuals/reorder",
        "POST",
        { dish_id: "D0002", expected_version: 2, replace_cart: true },
      ),
    );
    expect(writes()).toHaveLength(0);
  });
  it("does not replace another restaurant’s cart until explicit confirmation", async () => {
    render(<AddDish dishId="D0002" restaurantId="R002" name="Test Dosa" />, {
      wrapper,
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Add Test Dosa" }),
    );
    expect(screen.getByRole("dialog").textContent).toContain("Test Paneer");
    expect(request).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Replace cart" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith("cart/items", "POST", {
        dish_id: "D0002",
        quantity: 1,
        mode: "add",
        expected_version: 2,
        replace_cart: true,
      }),
    );
  });
  it("uses an expected cart version for quantity changes and displays server totals", async () => {
    mountCart();
    await userEvent.click(
      screen.getByRole("button", { name: "Increase Test Paneer" }),
    );
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith("cart/items", "POST", {
        dish_id: "D0001",
        quantity: 2,
        mode: "set",
        expected_version: 2,
        replace_cart: false,
      }),
    );
    expect(screen.getByText("₹282")).toBeTruthy();
  });
  it("requires consent before removing a saved limit", async () => {
    render(
      <Limits
        cart={{ ...cart, contract: { ...cart.contract, max_total: 300 } }}
      />,
      { wrapper },
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Remove Order total" }),
    );
    expect(request).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Remove limit" }));
    await waitFor(() =>
      expect(request).toHaveBeenCalledWith(
        "cart/constraints/max_total",
        "DELETE",
      ),
    );
  });
  it("reads back saved order limits even when the search finds no matches", async () => {
    const limits = { ...cart.contract, max_total: 100 };
    await saveLimits(limits);
    expect(request.mock.calls[0]).toEqual([
      "restaurants/search",
      "POST",
      { constraints: limits },
    ]);
    expect(request.mock.calls[1]?.[0]).toBe("cart/items");
  });
  it("requires the exact amount for a high-value confirmation", async () => {
    preview.requires_ack = true;
    useCheckout.setState({
      preview,
      cartVersion: cart.version,
      profileVersion: user.profile_version,
    });
    mountCart();
    const button = screen.getByRole("button", {
      name: "Confirm order · ₹282",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    await userEvent.type(
      screen.getByLabelText("Confirm exact order total"),
      "281",
    );
    expect(button.disabled).toBe(true);
    await userEvent.clear(screen.getByLabelText("Confirm exact order total"));
    await userEvent.type(
      screen.getByLabelText("Confirm exact order total"),
      "282",
    );
    await userEvent.click(button);
    expect(await screen.findByText("Order saved")).toBeTruthy();
    expect(writes()).toHaveLength(1);
    expect(writes()[0]?.[2]).toEqual({
      confirmation_id: preview.confirmation_id,
      acknowledged_total: 282,
    });
  });
  it("blocks expired reviews and changed cart versions before sending an order", async () => {
    preview.expires_at = new Date(Date.now() - 1000).toISOString();
    useCheckout.setState({ preview, cartVersion: 2, profileVersion: 1 });
    const { result } = renderHook(() => useCartOperations(), { wrapper });
    await act(async () => result.current.confirm());
    expect(writes()).toHaveLength(0);
    useCheckout.setState({ preview: makePreview(), cartVersion: 1 });
    await act(async () => result.current.confirm());
    expect(writes()).toHaveLength(0);
  });
  it("requires an explicit checkbox before acknowledging unverified allergies", async () => {
    const unknown = {
      ...receipt,
      cannot_verify: [
        "The catalog cannot verify: mustard. Acknowledgement is required.",
      ],
    };
    request.mockImplementation(async (path) => {
      if (path === "cart/items") return cart;
      if (path === "orders/preview")
        throw new AccountError(409, "Please review allergies", "ACK_REQUIRED", {
          receipt: unknown,
        });
      throw new Error("Unexpected test request");
    });
    mountCart();
    await userEvent.click(screen.getByRole("button", { name: "Review order" }));
    expect(
      await screen.findByRole("heading", {
        name: "Please review your allergies",
      }),
    ).toBeTruthy();
    const next = screen.getByRole("button", {
      name: "Continue to review",
    }) as HTMLButtonElement;
    expect(next.disabled).toBe(true);
    expect(
      request.mock.calls.filter(([path]) => path === "orders/preview"),
    ).toHaveLength(1);
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(next);
    await waitFor(() =>
      expect(
        request.mock.calls.filter(
          ([path]) => path === "orders/preview",
        )[1]?.[2],
      ).toEqual({ acknowledge_unverifiable: true }),
    );
    expect(writes()).toHaveLength(0);
  });
  it("never automatically repeats an uncertain order, and retries only the same confirmation on request", async () => {
    useCheckout.setState({ preview, cartVersion: 2, profileVersion: 1 });
    const original = request.getMockImplementation()!;
    request.mockImplementation(async (...args) => {
      if (args[0] === "orders") throw new TypeError("Connection lost");
      return original(...args);
    });
    const { result } = renderHook(() => useCartOperations(), { wrapper });
    await act(async () => result.current.confirm());
    expect(useCheckout.getState().uncertain).toBe(true);
    expect(writes()).toHaveLength(1);
    const edit = vi.fn(async () => cart);
    await act(async () => {
      await result.current.edit(edit);
      await result.current.review();
    });
    expect(edit).not.toHaveBeenCalled();
    expect(writes()).toHaveLength(1);
    request.mockImplementation(original);
    await act(async () => result.current.confirm());
    expect(writes()).toHaveLength(2);
    expect(writes()[0]?.[2]).toEqual(writes()[1]?.[2]);
    expect(useCheckout.getState().order?.order_id).toBe(order.order_id);
  });
  it("recovers an already-used confirmation through its actual order ID", async () => {
    request
      .mockRejectedValueOnce(
        new AccountError(409, "Already ordered", "CONFIRMATION_ALREADY_USED", {
          order_id: order.order_id,
        }),
      )
      .mockResolvedValueOnce(order);
    expect((await placeOrder(preview)).order_id).toBe(order.order_id);
    expect(request.mock.calls[1]?.[0]).toBe("orders/" + order.order_id);
  });
  it("serializes edits and discards results when the account changes", async () => {
    let finish!: (value: Cart) => void;
    const operation = vi.fn(
      () =>
        new Promise<Cart>((resolve) => {
          finish = resolve;
        }),
    );
    const { result } = renderHook(() => useCartOperations(), { wrapper });
    let pending!: Promise<boolean>;
    await act(async () => {
      pending = result.current.edit(operation);
    });
    await act(async () => {
      await result.current.edit(operation);
    });
    expect(operation).toHaveBeenCalledTimes(1);
    act(() => useAccount.setState({ status: "guest", profile: null }, true));
    await act(async () => {
      finish({ ...cart, version: 3 });
      await pending;
    });
    expect(useCheckout.getState()).toMatchObject({
      busy: false,
      preview: null,
      order: null,
    });
    expect(client.getQueryData<Cart>(cartKey(user.id))?.version).toBe(2);
  });
  it("reloads the cart after a rejected edit without silently replaying it", async () => {
    const operation = vi.fn(async () => {
      throw new AccountError(409, "Cart changed", "CART_CHANGED");
    });
    const { result } = renderHook(() => useCartOperations(), { wrapper });
    await act(async () => {
      await result.current.edit(operation);
    });
    expect(operation).toHaveBeenCalledTimes(1);
    expect(request).toHaveBeenCalledWith(
      "cart/items",
      "GET",
      undefined,
      undefined,
    );
    expect(useCheckout.getState().needsRefresh).toBe(false);
    expect(useCheckout.getState().error).toBeInstanceOf(AccountError);
  });
});

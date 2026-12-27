import { afterEach, beforeEach, it, expect, vi } from "vitest";
import { render, screen, cleanup, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { accountRequest, useAccount } from "../src/api/session";
import { destination } from "../src/account/destination";
import {
  decideConsent,
  inspectConsent,
  decideOrder,
  type Approval,
} from "../src/assistants/data";
import Connections from "../src/assistants/connections";
import Approvals from "../src/assistants/approvals";
import Consent from "../src/assistants/consent";
import type { ReactNode } from "react";
vi.mock("../src/api/session", async (original) => ({
  ...(await original<typeof import("../src/api/session")>()),
  accountRequest: vi.fn(),
}));
const api = vi.mocked(accountRequest);
const id = "a".repeat(32);
const user = {
  id: "owner",
  name: "Test",
  city: "Pune",
  diet: "veg" as const,
  allergens: [],
  unverifiable_allergies: [],
  profile_version: 2,
  settings: { phone_approval: true },
};
const expiry = () => new Date(Date.now() + 60000).toISOString();
const token = {
  id,
  label: "Test assistant",
  created_at: new Date().toISOString(),
  expires_at: expiry(),
  token: "private-test-key",
};
const details = {
  client_id: "Test assistant",
  redirect_uri: "https://assistant.example/return",
  resource: "https://twiggy.example/mcp",
  scope: "mcp" as const,
};
const approval: Approval = {
  approval_id: id,
  client_label: token.label,
  expires_at: expiry(),
  total: 120,
  requires_ack: true,
  snapshot: {
    restaurant_id: "R001",
    address: {
      city: "Pune",
      line: "Test address",
      lat: 18,
      lng: 73,
      source: "city_centroid",
    },
    items: [
      {
        dish_id: "D0001",
        name: "Dosa",
        quantity: 1,
        line_total: 100,
        unit_price: 100,
      },
    ],
    totals: { subtotal: 100, delivery_fee: 20, tax: 0, total: 120 },
    eta_minutes: 25,
    approximate_eta: true,
    prep_minutes: 10,
    travel_minutes: 15,
  },
  receipt: {
    checks: [],
    cannot_verify: ["Mustard"],
    warnings: ["UNVERIFIABLE_ALLERGY"],
    cart_fingerprint: "test",
  },
};
const client = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});
function mount(component: ReactNode, path = "/") {
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>{component}</MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  useAccount.setState({ status: "ready", profile: user }, true);
  api.mockImplementation(async (path, method) => {
    if (path.startsWith("tokens?"))
      return { items: [token], next_cursor: null };
    if (path === "tokens" && method === "POST") return token;
    if (path === "approvals") return [approval];
    if (path.startsWith("oauth/requests/")) return details;
    return undefined;
  });
});
afterEach(() => {
  cleanup();
  client.clear();
  api.mockReset();
});
it("keeps connection secrets out of the list and cache, then hides the key permanently", async () => {
  mount(<Connections />);
  await screen.findByText(token.label);
  expect(screen.queryByText(token.token)).toBeNull();
  await userEvent.type(screen.getByLabelText("Assistant name"), token.label);
  await userEvent.click(
    screen.getByRole("button", { name: "Create connection key" }),
  );
  expect(await screen.findByText(token.token)).toBeTruthy();
  expect(
    JSON.stringify(client.getQueryData(["connections", user.id])),
  ).not.toContain(token.token);
  await userEvent.click(screen.getByRole("button", { name: "Done, hide key" }));
  expect(screen.queryByText(token.token)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Disconnect" }));
  expect(api.mock.calls.some((c) => c[1] === "DELETE")).toBe(false);
  await userEvent.click(
    screen.getByRole("button", { name: "Disconnect", hidden: false }),
  );
  await waitFor(() =>
    expect(api).toHaveBeenCalledWith("tokens", "DELETE", { id }),
  );
});
it("requires the exact total and a separate allergy acknowledgement before approval", async () => {
  mount(<Approvals />);
  const button = (await screen.findByRole("button", {
    name: "Approve order · ₹120",
  })) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  await userEvent.type(
    screen.getByLabelText("Confirm exact order total"),
    "120",
  );
  expect(button.disabled).toBe(true);
  await userEvent.click(screen.getByRole("checkbox"));
  expect(button.disabled).toBe(false);
  await expect(
    decideOrder(
      { ...approval, expires_at: new Date(0).toISOString() },
      true,
      true,
      120,
    ),
  ).rejects.toThrow();
  expect(api.mock.calls.some((c) => c[1] === "POST")).toBe(false);
  await userEvent.click(screen.getByRole("button", { name: "Reject order" }));
  await userEvent.click(screen.getByRole("button", { name: "Reject order" }));
  await waitFor(() =>
    expect(api).toHaveBeenCalledWith("approvals/" + id + "/reject", "POST"),
  );
});
it("shows a registered assistant and its return destination before consent", async () => {
  const path = "/oauth/consent?request_id=" + id;
  expect(destination(path)).toBe(path);
  expect(destination(path + "&next=https://other.example")).toBe("/");
  mount(<Consent />, path);
  expect(await screen.findByText(details.redirect_uri)).toBeTruthy();
  expect(screen.getByText(details.resource)).toBeTruthy();
  expect(
    screen.getByRole("heading", { name: "Connect Test assistant?" }),
  ).toBeTruthy();
  expect(api.mock.calls.some((c) => c[1] === "POST")).toBe(false);
});
it("accepts the registered return address only and respects the explicit decision", async () => {
  const request = await inspectConsent(id);
  api.mockResolvedValueOnce({
    redirect_uri: details.redirect_uri + "?error=access_denied&state=test",
  });
  expect(await decideConsent(id, request, false)).toContain("access_denied");
  expect(api.mock.calls.at(-1)?.[2]).toEqual({ allow: false });
  for (const redirect_uri of [
    "https://other.example/return?code=abc",
    "https://assistant.example/different?code=abc",
    "https://assistant.example/return?code=abc&code=def",
  ]) {
    api.mockResolvedValueOnce({ redirect_uri });
    await expect(decideConsent(id, request, true)).rejects.toThrow();
  }
  api.mockResolvedValueOnce({
    ...details,
    redirect_uri: "http://assistant.example/return",
  });
  await expect(inspectConsent(id)).rejects.toThrow();
});

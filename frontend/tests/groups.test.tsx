import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { render, screen, cleanup, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  accountRequest,
  request,
  useAccount,
  AccountError,
} from "../src/api/session";
import { GroupRoom } from "../src/groups/room";
import {
  joinGroup,
  startGroup,
  readGroup,
  change,
  edit,
  forget,
  review,
  confirm,
  type Group,
} from "../src/groups/data";
vi.mock("../src/api/session", async (original) => ({
  ...(await original<typeof import("../src/api/session")>()),
  accountRequest: vi.fn(),
  request: vi.fn(),
}));
const host = "a".repeat(32),
  guest = "b".repeat(32),
  id = "c".repeat(32);
const expires = () => new Date(Date.now() + 60000).toISOString();
const group: Group = {
  id,
  restaurant_id: "R001",
  restaurant: "Kitchen",
  expires_at: expires(),
  members: [
    { id: host, name: "Host" },
    { id: guest, name: "Guest" },
  ],
  items: [{ member_id: host, dish_id: "D0001", quantity: 1, shared: true }],
  status: "OPEN",
  is_host: true,
  my_member_id: host,
  version: 3,
  conflicts: [],
  order_id: null,
};
const menu = {
  items: [{ dish_id: "D0001", name: "Dosa", price: 100, shared_allowed: true }],
  unverifiable_allergies: [],
};
const receipt = {
  checks: [],
  warnings: [],
  cannot_verify: [],
  cart_fingerprint: "test",
};
const preview = {
  snapshot: {
    restaurant_id: "R001",
    items: [
      {
        dish_id: "D0001",
        name: "Dosa",
        unit_price: 100,
        quantity: 1,
        line_total: 100,
      },
    ],
    totals: { subtotal: 100, delivery_fee: 20, tax: 0, total: 120 },
    address: {
      city: "Pune",
      line: "Test street",
      source: "city_centroid" as const,
      lat: 18,
      lng: 73,
    },
    eta_minutes: 20,
    approximate_eta: true,
    prep_minutes: 12,
    travel_minutes: 8,
  },
  receipt,
  split: [
    { member_id: host, amount: 60 },
    { member_id: guest, amount: 60 },
  ],
  total: 120,
  expires_at: expires(),
  confirmation_id: "confirmation-test-only",
  requires_ack: true,
};
const api = vi.mocked(accountRequest);
const guestRequest = vi.mocked(request);
const client = new QueryClient();
beforeEach(() => {
  useAccount.setState(
    {
      status: "ready",
      profile: {
        id: "owner",
        name: "Host",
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
  api.mockImplementation(async (path) =>
    path.endsWith("/menu") ? menu : group,
  );
});
afterEach(() => {
  cleanup();
  forget(id);
  client.clear();
  sessionStorage.clear();
  vi.resetAllMocks();
  useAccount.setState({ status: "guest", profile: null }, true);
});
function mount() {
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <GroupRoom id={id} onForget={() => forget(id)} />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
it("keeps the host invitation out of stored group data and uses versioned removals", async () => {
  const code = "invitation-test-only";
  api.mockResolvedValueOnce({ group, code });
  await startGroup("R001");
  expect(sessionStorage.getItem("twiggy.groups.owner")).not.toContain(code);
  await edit(group, "D0001", 0, true, guest);
  expect(api.mock.calls.at(-1)?.slice(0, 3)).toEqual([
    "groups/" + id + "/members/" + guest + "/items",
    "PUT",
    { expected_version: 3, quantity: 0, dish_id: "D0001", shared: true },
  ]);
  await expect(edit(group, "D0001", 1, true, guest)).rejects.toThrow();
});
it("isolates guest access and ends it on leaving", async () => {
  useAccount.setState({ status: "guest", profile: null }, true);
  const view = { ...group, is_host: false, my_member_id: guest };
  const token = "tgg_test_guest";
  guestRequest
    .mockResolvedValueOnce({ group: view, token })
    .mockResolvedValueOnce(view)
    .mockResolvedValueOnce(undefined);
  await joinGroup({
    code: "invitation-test-only",
    name: "Guest",
    diet: "veg",
    allergens: ["peanut"],
  });
  await readGroup(id);
  expect(guestRequest.mock.calls[1]?.[3]).toBe(token);
  await expect(change(view, "lock")).rejects.toThrow();
  await expect(edit(view, "D0001", 0, true, host)).rejects.toThrow();
  await change(view, "leave");
  expect(guestRequest.mock.calls[2]?.slice(0, 4)).toEqual([
    "groups/" + id + "/leave",
    "POST",
    { expected_version: 3 },
    token,
  ]);
  expect(sessionStorage.length).toBe(0);
  expect(api).not.toHaveBeenCalled();
});
it("blocks shared items and locking when a new member has a conflict", async () => {
  api.mockImplementation(async (path) =>
    path.endsWith("/menu")
      ? { ...menu, items: [{ ...menu.items[0], shared_allowed: false }] }
      : {
          ...group,
          conflicts: [
            { member_id: guest, dish_id: "D0001", code: "ALLERGEN_BLOCKED" },
          ],
        },
  );
  mount();
  await userEvent.click(
    await screen.findByRole("button", { name: "For everyone" }),
  );
  expect(screen.getByText("Not suitable for everyone")).toBeTruthy();
  expect(screen.getByText(/Guest · An allergen/)).toBeTruthy();
  expect(
    (screen.getByRole("button", { name: "Lock choices" }) as HTMLButtonElement)
      .disabled,
  ).toBe(true);
});
it("refreshes a stale group without retrying the edit", async () => {
  let changed = false;
  api.mockImplementation(async (path, method) => {
    if (method === "PUT") {
      changed = true;
      throw new AccountError(409, "Refresh choices", "GROUP_CHANGED");
    }
    if (path.endsWith("/menu")) return menu;
    return changed ? { ...group, version: 4, items: [] } : group;
  });
  mount();
  await userEvent.click(
    await screen.findByRole("button", { name: "Add Dosa" }),
  );
  await waitFor(() => expect(screen.queryByText("1 × Dosa")).toBeNull());
  expect(api.mock.calls.filter((call) => call[1] === "PUT")).toHaveLength(1);
});
it("requires allergy consent and the exact total, and rejects any inconsistent split", async () => {
  const locked = { ...group, status: "LOCKED" as const };
  api.mockImplementation(async (path, method, body) => {
    if (path.endsWith("/menu")) return menu;
    if (path.endsWith("/preview") && method === "POST") {
      if (
        !(body as { acknowledge_unverifiable: boolean })
          .acknowledge_unverifiable
      )
        throw new AccountError(409, "Review allergies", "ACK_REQUIRED");
      return preview;
    }
    return locked;
  });
  mount();
  await userEvent.click(
    await screen.findByRole("button", { name: "Review group order" }),
  );
  const next = (await screen.findByRole("button", {
    name: "Continue to review",
  })) as HTMLButtonElement;
  expect(next.disabled).toBe(true);
  await userEvent.click(screen.getByRole("checkbox"));
  await userEvent.click(next);
  const place = (await screen.findByRole("button", {
    name: "Confirm group order · ₹120",
  })) as HTMLButtonElement;
  expect(place.disabled).toBe(true);
  await userEvent.type(
    screen.getByLabelText("Confirm exact order total"),
    "120",
  );
  expect(place.disabled).toBe(false);
  await expect(confirm(locked, preview, 119)).rejects.toThrow();
  api.mockResolvedValueOnce({
    ...preview,
    split: [{ member_id: host, amount: 1 }],
  });
  await expect(review(locked, true)).rejects.toThrow();
  expect(api.mock.calls.some(([path]) => path.endsWith("/confirm"))).toBe(
    false,
  );
});

import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes, useLocation } from "react-router";
import { catalog } from "../src/api/catalog";
import { useMeal } from "../src/meal";
import { useAccount } from "../src/api/session";
import Landing from "../src/landing/landing";

vi.mock("motion/react", () => ({ useReducedMotion: () => true }));
vi.mock("gsap", () => ({ gsap: { registerPlugin: vi.fn() } }));
vi.mock("@gsap/react", () => ({ useGSAP: vi.fn() }));
const client = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});
function Destination() {
  const { search } = useLocation();
  return <p>Chosen destination{search}</p>;
}
function show() {
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/genie" element={<p>Genie opened</p>} />
          <Route path="/explore" element={<Destination />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
beforeEach(() => {
  client.setQueryData(catalog.queryKey, {
    cuisines: ["Biryani", "New seasonal cuisine"],
    cities: ["Pune"],
    diets: ["veg"],
    allergens: [],
    high_value_threshold: 1000,
    confirmation_ttl_seconds: 120,
  });
  useMeal.setState(useMeal.getInitialState());
  useAccount.setState(useAccount.getInitialState());
});
afterEach(() => {
  cleanup();
  client.clear();
  vi.restoreAllMocks();
});

it("keeps all content and stills accessible without starting video for reduced motion", () => {
  const worker = vi.fn();
  vi.stubGlobal("Worker", worker);
  const { container } = show();
  expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
    "Your cravings.",
  );
  expect(container.querySelectorAll("video[src]")).toHaveLength(0);
  expect(worker).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: "Pause animations" })).toBeNull();
  expect(
    screen.getByText(
      "Orders and delivery progress are simulated. No real food is dispatched.",
    ),
  ).toBeTruthy();
  vi.unstubAllGlobals();
});
it("preserves an actual visitor's craving when opening Genie", async () => {
  show();
  const user = userEvent.setup();
  await user.type(
    screen.getByLabelText("Tell Genie what you feel like eating"),
    "Dinner for four with no peanuts",
  );
  await user.click(screen.getByRole("button", { name: "Ask Genie" }));
  expect(screen.getByText("Genie opened")).toBeTruthy();
  expect(useMeal.getState().craving).toBe("Dinner for four with no peanuts");
});
it("builds cuisine links from the catalog, including unfamiliar cuisines", async () => {
  show();
  await userEvent
    .setup()
    .click(screen.getByRole("link", { name: /New seasonal cuisine/ }));
  expect(
    screen.getByText("Chosen destination?cuisine=New+seasonal+cuisine"),
  ).toBeTruthy();
});

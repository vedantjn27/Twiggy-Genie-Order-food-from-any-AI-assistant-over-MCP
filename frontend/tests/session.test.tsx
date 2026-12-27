// @vitest-environment node
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { QueryClient } from "@tanstack/react-query";
import {
  restoreAccount,
  signIn,
  signOut,
  saveProfile,
  useAccount,
  profilePreferences,
  accountRequest,
} from "../src/api/session";
import { useMeal } from "../src/meal";
import { transcribe, maxBytes } from "../src/chat/voice";

const user = {
  id: "owner",
  name: "Anu",
  email: "anu@example.com",
  city: "Pune",
  diet: "veg" as const,
  allergens: ["peanut" as const],
  unverifiable_allergies: ["mustard"],
  address: { line: "12 Main Street", lat: 18.5, lng: 73.8 },
  default_budget: 450,
  profile_version: 1,
  settings: { phone_approval: true },
};
const grant = (token: string) =>
  Response.json({ access_token: token, token_type: "bearer", expires_in: 900 });
const rejected = () =>
  Response.json({ error: { code: "UNAUTHORIZED" } }, { status: 401 });
const client = new QueryClient();
const fetchMock = vi.fn<typeof fetch>();
beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  useAccount.setState(useAccount.getInitialState(), true);
  useMeal.setState(useMeal.getInitialState());
});
afterEach(() => {
  client.clear();
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

it("uploads a single authenticated recording as multipart and rejects oversized recordings locally", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("first"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(
      Response.json({
        text: "  do paneer wali cheez  ",
        language: "hi",
        provider: "groq",
      }),
    );
  await restoreAccount(client);
  const signal = new AbortController().signal;
  const audio = new Blob(["voice"], { type: "audio/webm;codecs=opus" });
  expect((await transcribe(audio, signal)).text).toBe("do paneer wali cheez");
  const [url, init] = fetchMock.mock.calls[2]!;
  expect(String(url)).toMatch(/\/voice\/transcribe$/);
  const headers = new Headers(init?.headers);
  expect(headers.get("Authorization")).toBe("Bearer first");
  expect(headers.has("Content-Type")).toBe(false);
  const file = (init?.body as FormData).get("file") as File;
  expect(file.type).toBe(audio.type);
  expect(file.size).toBe(audio.size);
  await expect(
    transcribe(new Blob([new Uint8Array(maxBytes + 1)]), signal),
  ).rejects.toThrow();
  expect(fetchMock).toHaveBeenCalledTimes(3);
});
it("restores once across simultaneous requests and sends the cookie only to authentication", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("first"))
    .mockResolvedValueOnce(Response.json(user));
  await Promise.all([restoreAccount(client), restoreAccount(client)]);
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(fetchMock.mock.calls[0]?.[1]?.credentials).toBe("include");
  expect(fetchMock.mock.calls[1]?.[1]?.credentials).toBe("omit");
  expect(
    new Headers(fetchMock.mock.calls[1]?.[1]?.headers).get("Authorization"),
  ).toBe("Bearer first");
  expect(useAccount.getState().profile).toEqual(user);
  expect(useMeal.getState().preferences.allergens).toEqual([
    "peanut",
    "mustard",
  ]);
});
it("allows a visitor to sign up, then clears the account, draft and cached data on logout", async () => {
  fetchMock
    .mockResolvedValueOnce(rejected())
    .mockResolvedValueOnce(grant("fresh"))
    .mockResolvedValueOnce(Response.json({ ...user, city: null, diet: null }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  await restoreAccount(client);
  expect(useAccount.getState().status).toBe("guest");
  await signIn({
    action: "signup",
    body: {
      email: user.email,
      name: user.name,
      password: "valid test password",
    },
  });
  expect(String(fetchMock.mock.calls[1]?.[0])).toMatch(/\/auth\/signup$/);
  useMeal.getState().setCraving("Lunch");
  client.setQueryData(["private"], user);
  await signOut();
  expect(useAccount.getState().profile).toBeNull();
  expect(useMeal.getState().craving).toBe("");
  expect(client.getQueryData(["private"])).toBeUndefined();
  expect(fetchMock.mock.calls[3]?.[1]?.credentials).toBe("include");
});
it("refreshes an expired session once and retries a profile edit for the same owner", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("old"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(rejected())
    .mockResolvedValueOnce(grant("new"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(
      Response.json({ ...user, name: "Anu Rao", profile_version: 2 }),
    );
  await restoreAccount(client);
  const data = {
    name: "Anu Rao",
    diet: user.diet,
    city: user.city,
    address: user.address,
    allergens: profilePreferences(user).allergens,
    default_budget: user.default_budget,
  };
  await saveProfile(data);
  expect(fetchMock).toHaveBeenCalledTimes(6);
  expect(
    new Headers(fetchMock.mock.calls[5]?.[1]?.headers).get("Authorization"),
  ).toBe("Bearer new");
  expect(JSON.parse(String(fetchMock.mock.calls[5]?.[1]?.body))).toEqual(data);
  expect(useAccount.getState().profile?.name).toBe("Anu Rao");
});
it("never replays a profile update if the refreshed account belongs to someone else", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("old"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(rejected())
    .mockResolvedValueOnce(grant("new"))
    .mockResolvedValueOnce(
      Response.json({ ...user, id: "other", name: "Sam" }),
    );
  await restoreAccount(client);
  useMeal.getState().setCraving("My lunch");
  await expect(
    saveProfile({ city: user.city, diet: user.diet }),
  ).rejects.toThrow();
  expect(fetchMock).toHaveBeenCalledTimes(5);
  expect(useAccount.getState().profile?.id).toBe("other");
  expect(useMeal.getState().craving).toBe("");
});
it("returns to login after an expired refresh cookie", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("old"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(rejected())
    .mockResolvedValueOnce(rejected());
  await restoreAccount(client);
  await expect(
    saveProfile({ city: user.city, diet: user.diet }),
  ).rejects.toThrow();
  expect(useAccount.getState()).toMatchObject({
    status: "guest",
    expired: true,
  });
});
it("keeps someone signed out after a rejected login", async () => {
  fetchMock.mockResolvedValueOnce(rejected()).mockResolvedValueOnce(rejected());
  await restoreAccount(client);
  await expect(
    signIn({ action: "login", body: { email: user.email, password: "wrong" } }),
  ).rejects.toThrow("Check your email and password");
  expect(useAccount.getState().status).toBe("guest");
});
it("shares one session refresh between concurrent protected reads", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("old"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(rejected())
    .mockResolvedValueOnce(rejected())
    .mockResolvedValueOnce(grant("new"))
    .mockResolvedValueOnce(Response.json(user))
    .mockResolvedValueOnce(Response.json({ restaurants: [] }))
    .mockResolvedValueOnce(Response.json({ dishes: [] }));
  await restoreAccount(client);
  const values = await Promise.all([
    accountRequest("restaurants"),
    accountRequest("restaurants/R001/menu"),
  ]);
  expect(values).toHaveLength(2);
  expect(
    fetchMock.mock.calls.filter(([url]) =>
      String(url).endsWith("/auth/refresh"),
    ),
  ).toHaveLength(2);
  expect(
    fetchMock.mock.calls
      .slice(-2)
      .every(
        ([, init]) =>
          new Headers(init?.headers).get("Authorization") === "Bearer new",
      ),
  ).toBe(true);
});
it("discards a catalog response that arrives after sign-out", async () => {
  let finish: (response: Response) => void = () => {
    throw new Error("Request not started");
  };
  fetchMock
    .mockResolvedValueOnce(grant("old"))
    .mockResolvedValueOnce(Response.json(user))
    .mockImplementationOnce(
      () =>
        new Promise<Response>((resolve) => {
          finish = resolve;
        }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  await restoreAccount(client);
  const response = accountRequest("restaurants");
  const rejectedRead = expect(response).rejects.toThrow("Please log in again.");
  await signOut();
  finish(Response.json({ restaurants: ["private result"] }));
  await rejectedRead;
});
it("propagates cancelled reads without replaying them", async () => {
  fetchMock
    .mockResolvedValueOnce(grant("old"))
    .mockResolvedValueOnce(Response.json(user))
    .mockImplementationOnce(async (_url, init) => {
      init?.signal?.throwIfAborted();
      return Response.json({});
    });
  await restoreAccount(client);
  const controller = new AbortController();
  controller.abort();
  await expect(
    accountRequest("restaurants", "GET", undefined, controller.signal),
  ).rejects.toThrow();
  expect(fetchMock).toHaveBeenCalledTimes(3);
});

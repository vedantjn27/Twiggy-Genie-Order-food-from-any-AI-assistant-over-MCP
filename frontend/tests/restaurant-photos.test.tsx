// @vitest-environment node
import { readFile, access } from "node:fs/promises";
import { expect, it } from "vitest";
import { restaurantPhotos } from "../src/discovery/restaurant-photos";
it("gives every open Bengaluru restaurant a distinct existing thumbnail", async () => {
  const restaurants = JSON.parse(
    await readFile(
      new URL("../../backend/data/restaurants.json", import.meta.url),
      "utf8",
    ),
  ) as { id: string; city: string; is_open: boolean }[];
  const open = restaurants.filter((r) => r.city === "Bengaluru" && r.is_open);
  expect(open).toHaveLength(18);
  const pictures = open.map((r) => restaurantPhotos[r.id]);
  expect(pictures.every(Boolean)).toBe(true);
  expect(new Set(pictures).size).toBe(open.length);
  for (const picture of pictures) {
    const suffix = picture!.startsWith("food/restaurants/") ? ".png" : ".webp";
    await access(
      new URL("../public/assets/" + picture + suffix, import.meta.url),
    );
  }
});

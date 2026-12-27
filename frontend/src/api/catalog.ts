import { queryOptions } from "@tanstack/react-query";
import { z } from "zod";
import type { components } from "./schema";
import { origin } from "./origin";
export type Metadata = components["schemas"]["Metadata"];
const metadata: z.ZodType<Metadata> = z.object({
  cities: z.array(z.string().min(1)),
  cuisines: z.array(z.string().min(1)),
  diets: z.array(z.enum(["veg", "jain", "eggetarian", "nonveg"])),
  allergens: z.array(
    z.enum([
      "dairy",
      "gluten",
      "soy",
      "egg",
      "peanut",
      "tree_nut",
      "shellfish",
    ]),
  ),
  confirmation_ttl_seconds: z.number().positive(),
  high_value_threshold: z.number().positive(),
});
export const catalog = queryOptions({
  queryKey: ["catalog", "metadata"],
  staleTime: 300000,
  queryFn: async ({ signal }) => {
    const response = await fetch(new URL("/api/meta", origin), { signal });
    if (!response.ok) throw new Error("We couldn't load the food choices.");
    return metadata.parse(await response.json());
  },
});

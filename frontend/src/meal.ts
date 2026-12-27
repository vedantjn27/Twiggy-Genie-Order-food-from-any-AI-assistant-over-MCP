import { create } from "zustand";
import { z } from "zod";
import type { Metadata } from "./api/catalog";
export const preferences = z.object({
  city: z.string(),
  diet: z.string(),
  allergens: z.array(z.string()),
  budget: z
    .string()
    .refine(
      (value) =>
        value === "" ||
        (/^[1-9]\d*$/.test(value) && Number.isSafeInteger(Number(value))),
      "Enter a whole amount above zero.",
    ),
});
export type Preferences = z.infer<typeof preferences>;
export const dietNames: Record<Metadata["diets"][number], string> = {
  veg: "Vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
  nonveg: "Non-vegetarian",
};
export const readable = (name: string) => name.replaceAll("_", " ");
type Meal = {
  craving: string;
  preferences: Preferences;
  setCraving: (craving: string) => void;
  setPreferences: (preferences: Preferences) => void;
};
export const useMeal = create<Meal>((set) => ({
  craving: "",
  preferences: { city: "", diet: "", allergens: [], budget: "" },
  setCraving: (craving) => set({ craving }),
  setPreferences: (preferences) => set({ preferences }),
}));
export function mealRequest(craving: string, prefs: Preferences) {
  const diet = dietNames[prefs.diet as keyof typeof dietNames];
  const details = [
    prefs.city && "in " + prefs.city,
    diet,
    prefs.budget && "up to ₹" + prefs.budget,
    prefs.allergens.length &&
      "avoid " + prefs.allergens.map(readable).join(", "),
  ];
  return [craving.trim(), ...details].filter(Boolean).join(" · ");
}

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { catalog } from "../api/catalog";
import {
  clearLimit,
  saveLimits,
  type Cart,
  type ConstraintKey,
} from "../api/commerce";
import { Button } from "../components/ui/button";
import { money } from "../discovery/shared";
import { useCartOperations, useCheckout } from "./state";
import { ConfirmDialog } from "./dialog";
const number = (min: number, max = Number.MAX_SAFE_INTEGER) =>
  z
    .string()
    .refine(
      (v) =>
        v === "" || (/^\d+$/.test(v) && Number(v) >= min && Number(v) <= max),
      "Enter a whole number in the shown range.",
    );
const fields = z
  .object({
    max_total: number(1),
    max_eta_minutes: number(1),
    min_spice: number(0, 5),
    max_spice: number(0, 5),
    diet: z.enum(["", "veg", "jain", "eggetarian", "nonveg"]),
    exclude_allergens: z.array(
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
    unknown: z.string().max(4800),
  })
  .refine(
    (v) =>
      !v.min_spice ||
      !v.max_spice ||
      Number(v.min_spice) <= Number(v.max_spice),
    {
      path: ["max_spice"],
      message: "Maximum spice must be at least the minimum.",
    },
  );
const dietNames = {
  veg: "Vegetarian",
  jain: "Jain",
  eggetarian: "Vegetarian with eggs",
  nonveg: "All diets",
};
const labels: Record<ConstraintKey, string> = {
  max_total: "Order total",
  max_eta_minutes: "Delivery time",
  min_spice: "Minimum spice",
  max_spice: "Maximum spice",
  diet: "Diet for this order",
  exclude_allergens: "Allergens avoided for this order",
  unverifiable_allergies: "Other allergies for this order",
};
export function Limits({ cart }: { cart: Cart }) {
  const options = useQuery(catalog);
  const { busy, chatting, uncertain, needsRefresh } = useCheckout();
  const { edit } = useCartOperations();
  const [remove, setRemove] = useState<ConstraintKey | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm<z.infer<typeof fields>>({
    resolver: zodResolver(fields),
    defaultValues: {
      max_total: "",
      max_eta_minutes: "",
      min_spice: "",
      max_spice: "",
      diet: "",
      exclude_allergens: [],
      unknown: "",
    },
  });
  const active = (
    Object.entries(cart.contract) as [ConstraintKey, unknown][]
  ).filter(
    ([, value]) => value != null && (!Array.isArray(value) || value.length > 0),
  );
  const disabled = busy || chatting || uncertain || needsRefresh;
  return (
    <section className="order-limits surface">
      <h2>Your order limits</h2>
      <p className="hint">
        These apply to the whole order. Your profile’s diet and allergies always
        apply too.
      </p>
      {active.length ? (
        <ul className="saved-limits">
          {active.map(([key, value]) => (
            <li key={key}>
              <span>
                <strong>{labels[key]}</strong>
                <small>
                  {key === "max_total"
                    ? money(Number(value))
                    : key === "diet"
                      ? dietNames[value as keyof typeof dietNames]
                      : Array.isArray(value)
                        ? value
                            .map((v) => String(v).replaceAll("_", " "))
                            .join(", ")
                        : String(value) +
                          (key === "max_eta_minutes" ? " min" : "/5")}
                </small>
              </span>
              <Button
                variant="plain"
                disabled={disabled}
                onClick={() => setRemove(key)}
                aria-label={"Remove " + labels[key]}
              >
                Remove
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="hint">No extra limits saved for this order.</p>
      )}
      <details>
        <summary>Add or tighten a limit</summary>
        <p className="hint">
          To increase a saved budget or allow more time, remove that limit
          first. Empty fields leave existing limits unchanged.
        </p>
        <form
          onSubmit={handleSubmit(async (values) => {
            const unknown = values.unknown
              .split(/[,\n]/)
              .map((v) => v.trim())
              .filter(Boolean);
            if (unknown.length > 40 || unknown.some((v) => v.length > 120)) {
              setError("unknown", {
                message: "Use up to 40 allergies, each up to 120 characters.",
              });
              return;
            }
            if (
              !values.max_total &&
              !values.max_eta_minutes &&
              !values.min_spice &&
              !values.max_spice &&
              !values.diet &&
              !values.exclude_allergens.length &&
              !unknown.length
            ) {
              setError("root", {
                message: "Choose at least one limit to save.",
              });
              return;
            }
            if (
              await edit(() =>
                saveLimits({
                  ...(values.max_total
                    ? { max_total: Number(values.max_total) }
                    : {}),
                  ...(values.max_eta_minutes
                    ? { max_eta_minutes: Number(values.max_eta_minutes) }
                    : {}),
                  ...(values.min_spice
                    ? { min_spice: Number(values.min_spice) }
                    : {}),
                  ...(values.max_spice
                    ? { max_spice: Number(values.max_spice) }
                    : {}),
                  ...(values.diet ? { diet: values.diet } : {}),
                  exclude_allergens: values.exclude_allergens,
                  unverifiable_allergies: unknown,
                }),
              )
            )
              reset();
          })}
        >
          <fieldset disabled={disabled} className="limit-fields">
            <div className="fields">
              <label>
                Order total, up to ₹
                <input
                  type="number"
                  min={1}
                  step={1}
                  {...register("max_total")}
                />
                {errors.max_total && (
                  <small role="alert">{errors.max_total.message}</small>
                )}
              </label>
              <label>
                Delivery within (minutes)
                <input
                  type="number"
                  min={1}
                  step={1}
                  {...register("max_eta_minutes")}
                />
                {errors.max_eta_minutes && (
                  <small role="alert">{errors.max_eta_minutes.message}</small>
                )}
              </label>
              <label>
                Diet for this order
                <select {...register("diet")}>
                  <option value="">Use existing preferences</option>
                  {options.data?.diets.map((diet) => (
                    <option key={diet} value={diet}>
                      {dietNames[diet]}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Minimum spice (0–5)
                <input
                  type="number"
                  min={0}
                  max={5}
                  step={1}
                  {...register("min_spice")}
                />
                {errors.min_spice && (
                  <small role="alert">{errors.min_spice.message}</small>
                )}
              </label>
              <label>
                Maximum spice (0–5)
                <input
                  type="number"
                  min={0}
                  max={5}
                  step={1}
                  {...register("max_spice")}
                />
                {errors.max_spice && (
                  <small role="alert">{errors.max_spice.message}</small>
                )}
              </label>
            </div>
            <fieldset>
              <legend>Also avoid</legend>
              <div className="chips">
                {options.data?.allergens.map((allergen) => (
                  <label key={allergen}>
                    <input
                      type="checkbox"
                      value={allergen}
                      {...register("exclude_allergens")}
                    />
                    <span>{allergen.replaceAll("_", " ")}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="field">
              Other allergies (separate with commas)
              <input {...register("unknown")} maxLength={4800} />
              {errors.unknown && (
                <small role="alert">{errors.unknown.message}</small>
              )}
            </label>
            {errors.root && <p role="alert">{errors.root.message}</p>}
            <Button type="submit">Save order limits</Button>
          </fieldset>
        </form>
        {options.isError && (
          <p role="alert">
            We couldn’t load dietary choices.{" "}
            <Button variant="plain" onClick={() => options.refetch()}>
              Try again
            </Button>
          </p>
        )}
      </details>
      {remove && (
        <ConfirmDialog
          title={"Remove " + labels[remove].toLowerCase() + "?"}
          description="This relaxes the extra restriction for this order. Your saved profile preferences still apply."
          action="Remove limit"
          busy={busy}
          onClose={() => setRemove(null)}
          onConfirm={async () => {
            await edit(() => clearLimit(remove));
            setRemove(null);
          }}
        />
      )}
    </section>
  );
}

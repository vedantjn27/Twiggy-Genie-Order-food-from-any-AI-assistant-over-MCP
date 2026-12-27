import { useQuery } from "@tanstack/react-query";
import {
  useForm,
  type FieldErrors,
  type UseFormRegister,
} from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Link, useNavigate } from "react-router";
import { useAccount } from "./api/session";
import { Check } from "lucide-react";
import { catalog, type Metadata } from "./api/catalog";
import {
  dietNames,
  preferences,
  readable,
  useMeal,
  type Preferences,
} from "./meal";
import { Button } from "./components/ui/button";
export default function PreferencesPage() {
  const options = useQuery(catalog);
  const navigate = useNavigate();
  const user = useAccount((s) => s.profile);
  const current = useMeal((s) => s.preferences);
  const setPreferences = useMeal((s) => s.setPreferences);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<Preferences>({
    resolver: zodResolver(preferences),
    defaultValues: current,
  });
  return (
    <section className="page">
      <h1>Food preferences</h1>
      <p className="muted">
        Add your preferences to this request.{" "}
        <Link
          className="account-link"
          to={user ? "/profile" : "/login"}
          state={{ next: "/preferences" }}
        >
          {user ? "Edit saved profile" : "Log in to save preferences"}
        </Link>
      </p>
      {options.isPending ? (
        <p role="status">Loading your choices…</p>
      ) : options.isError ? (
        <p role="alert">
          We couldn’t load your choices.{" "}
          <Button onClick={() => options.refetch()}>Try again</Button>
        </p>
      ) : (
        <form
          className="prefs surface"
          onSubmit={handleSubmit((values) => {
            setPreferences(values);
            navigate("/genie");
          })}
        >
          <FoodFields
            options={options.data}
            register={register}
            errors={errors}
          />
          <div className="actions">
            <Button type="submit">
              <Check size={18} />
              Apply to request
            </Button>
            <Button
              type="button"
              variant="plain"
              onClick={() =>
                reset({ city: "", diet: "", allergens: [], budget: "" })
              }
            >
              Clear
            </Button>
          </div>
        </form>
      )}
    </section>
  );
}

export function FoodFields({
  options,
  register,
  errors,
  required = false,
  onCityChange,
}: {
  options: Metadata;
  register: UseFormRegister<Preferences>;
  errors: FieldErrors<Preferences>;
  required?: boolean;
  onCityChange?: () => void;
}) {
  return (
    <>
      <div className="fields">
        <label>
          City
          <select
            required={required}
            {...register("city", { onChange: onCityChange })}
          >
            <option value="">Choose a city</option>
            {options.cities.map((city) => (
              <option key={city}>{city}</option>
            ))}
          </select>
        </label>
        <label>
          Diet
          <select required={required} {...register("diet")}>
            <option value="">{required ? "Choose a diet" : "Any diet"}</option>
            {options.diets.map((diet) => (
              <option key={diet} value={diet}>
                {dietNames[diet]}
              </option>
            ))}
          </select>
        </label>
        <label>
          Budget (₹)
          <input
            placeholder="Any amount"
            inputMode="numeric"
            aria-invalid={!!errors.budget}
            {...register("budget")}
          />
          {errors.budget && <span role="alert">{errors.budget.message}</span>}
        </label>
      </div>
      <fieldset>
        <legend>Allergens to avoid</legend>
        <div className="chips">
          {options.allergens.map((tag) => (
            <label key={tag}>
              <input type="checkbox" value={tag} {...register("allergens")} />
              <span>{readable(tag)}</span>
            </label>
          ))}
        </div>
      </fieldset>
    </>
  );
}

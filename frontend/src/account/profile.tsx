import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Check, LocateFixed, LogOut } from "lucide-react";
import { toast } from "sonner";
import { catalog, type Metadata } from "../api/catalog";
import {
  message,
  profilePreferences,
  saveProfile,
  signOut,
  useAccount,
  type Profile,
} from "../api/session";
import { Button } from "../components/ui/button";
import { preferences, useMeal, type Preferences } from "../meal";
import { FoodFields } from "../preferences";

import { destination } from "./destination";

function useLogout() {
  const navigate = useNavigate();
  const [leaving, setLeaving] = useState(false);
  async function logout() {
    setLeaving(true);
    try {
      await signOut();
      navigate("/", { replace: true });
      toast.success("Logged out");
    } catch {
      toast.error("We couldn’t log you out. Please try again.");
      setLeaving(false);
    }
  }
  return { leaving, logout };
}
function ProfileForm({ user, options }: { user: Profile; options: Metadata }) {
  const navigate = useNavigate();
  const { state } = useLocation();
  const [name, setName] = useState(user.name);
  const [address, setAddress] = useState(user.address?.line ?? "");
  const [other, setOther] = useState(
    user.unverifiable_allergies?.join(", ") ?? "",
  );
  const [point, setPoint] = useState(
    user.address?.lat != null && user.address.lng != null
      ? { lat: user.address.lat, lng: user.address.lng }
      : null,
  );
  const [locating, setLocating] = useState(false);
  const [locationError, setLocationError] = useState("");
  const { leaving, logout } = useLogout();
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    setError,
  } = useForm<Preferences>({
    resolver: zodResolver(preferences),
    defaultValues: {
      city: user.city ?? "",
      diet: user.diet ?? "",
      budget: user.default_budget?.toString() ?? "",
      allergens: user.allergens ?? [],
    },
  });
  const busy = isSubmitting || locating || leaving;
  const onboarding = !user.city || !user.diet;
  function locate() {
    setLocationError("");
    if (!navigator.geolocation) {
      setLocationError("Location is unavailable. Enter your address instead.");
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setPoint({ lat: coords.latitude, lng: coords.longitude });
        setLocating(false);
      },
      () => {
        setLocationError(
          "We couldn’t get your location. You can still enter your address.",
        );
        setLocating(false);
      },
      { timeout: 12000, maximumAge: 0 },
    );
  }
  async function submit(values: Preferences) {
    const diet = options.diets.find((item) => item === values.diet);
    if (!diet || !options.cities.includes(values.city)) {
      setError("root", { message: "Choose a city and diet." });
      return;
    }
    const extra = other
      .split(/[,\n]/)
      .map((x) => x.trim())
      .filter(Boolean);
    const allergens = [...new Set([...values.allergens, ...extra])];
    if (allergens.length > 40 || allergens.some((item) => item.length > 120)) {
      setError("root", {
        message: "Use up to 40 allergens, with at most 120 characters each.",
      });
      return;
    }
    if (!name.trim() || (point && !address.trim())) {
      setError("root", {
        message: !name.trim()
          ? "Enter your name."
          : "Add a delivery address to use your location.",
      });
      return;
    }
    try {
      const saved = await saveProfile({
        name: name.trim(),
        city: values.city,
        diet,
        allergens,
        default_budget: values.budget ? Number(values.budget) : null,
        address: address.trim() ? { line: address.trim(), ...point } : null,
      });
      if (!onboarding || !useMeal.getState().craving.trim())
        useMeal.getState().setPreferences(profilePreferences(saved));
      toast.success("Profile saved");
      if (onboarding || destination(state?.next) !== "/")
        navigate(destination(state?.next ?? "/genie"), { replace: true });
    } catch (error) {
      setError("root", { message: message(error) });
    }
  }
  return (
    <section className="page">
      <h1>{onboarding ? "Set up your profile" : "Your profile"}</h1>
      <p className="muted">{user.email}</p>
      {!onboarding && (
        <div className="actions mb-6 max-w-[900px]">
          <Button asChild variant="outline">
            <Link to="/assistants">Connected assistants</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/approvals">Order approvals</Link>
          </Button>
        </div>
      )}
      <form className="prefs surface" onSubmit={handleSubmit(submit)}>
        <fieldset disabled={busy} className="profile-fields">
          <label className="field">
            Name
            <input
              required
              maxLength={120}
              autoComplete="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <FoodFields
            options={options}
            register={register}
            errors={errors}
            required
            onCityChange={() => setPoint(null)}
          />
          <label className="field">
            Other allergies
            <input
              value={other}
              placeholder="Separate with commas"
              onChange={(e) => setOther(e.target.value)}
            />
          </label>
          {user.unverifiable_allergies?.length ? (
            <p className="warning" role="status">
              We can’t check these allergies against the menu:{" "}
              {user.unverifiable_allergies.join(", ")}.
            </p>
          ) : null}
          <label className="field">
            Delivery address
            <input
              value={address}
              maxLength={300}
              autoComplete="street-address"
              placeholder="House number, street and area"
              onChange={(e) => {
                setAddress(e.target.value);
                setPoint(null);
                setLocationError("");
              }}
            />
          </label>
          <div className="location-actions">
            <Button
              type="button"
              variant="outline"
              onClick={locate}
              disabled={!address.trim() || busy}
            >
              <LocateFixed size={18} />
              {locating
                ? "Finding location…"
                : point
                  ? "Update location"
                  : "Use my location"}
            </Button>
            {point && (
              <Button
                type="button"
                variant="plain"
                onClick={() => setPoint(null)}
              >
                Clear location
              </Button>
            )}
          </div>
          {point ? (
            <p role="status">Location added to this address.</p>
          ) : (
            <p className="hint">
              Add an address to use your location. You can also add it later.
            </p>
          )}
          {locationError && <p role="alert">{locationError}</p>}
          {errors.root && <p role="alert">{errors.root.message}</p>}
          <div className="actions">
            <Button type="submit" disabled={busy}>
              <Check size={18} />
              {isSubmitting ? "Saving…" : "Save profile"}
            </Button>
            <Button
              type="button"
              variant="plain"
              disabled={busy}
              onClick={logout}
            >
              <LogOut size={18} />
              {leaving ? "Logging out…" : "Log out"}
            </Button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}
export default function ProfilePage() {
  const user = useAccount((s) => s.profile);
  const options = useQuery(catalog);
  const { leaving, logout } = useLogout();
  if (!user) return null;
  if (!options.data)
    return (
      <section className="account-status">
        {options.isPending ? (
          <p role="status">Loading your choices…</p>
        ) : (
          <p role="alert">
            We couldn’t load your choices.{" "}
            <Button onClick={() => options.refetch()}>Try again</Button>
          </p>
        )}
        <Button variant="outline" disabled={leaving} onClick={logout}>
          Log out
        </Button>
      </section>
    );
  return (
    <ProfileForm
      key={user.id + "-" + user.profile_version}
      user={user}
      options={options.data}
    />
  );
}

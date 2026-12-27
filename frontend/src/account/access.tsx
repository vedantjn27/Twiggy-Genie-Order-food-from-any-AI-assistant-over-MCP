import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, ArrowRight } from "lucide-react";
import { z } from "zod";
import { Button } from "../components/ui/button";
import { message, signIn, useAccount } from "../api/session";

import { destination } from "./destination";

const fields = z.object({
  email: z.string().trim().pipe(z.email("Enter a valid email address.")),
  password: z
    .string()
    .min(1, "Enter your password.")
    .max(128, "Use up to 128 characters."),
  name: z.string().trim().max(120, "Use up to 120 characters."),
});
type Fields = z.infer<typeof fields>;
export default function AccessPage({ signup = false }: { signup?: boolean }) {
  const { state } = useLocation();
  const account = useAccount();
  const [show, setShow] = useState(false);
  const next = destination(state?.next ?? "/genie");
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Fields>({
    resolver: zodResolver(fields),
    defaultValues: { name: "", email: "", password: "" },
  });
  if (account.profile)
    return (
      <Navigate
        replace
        to={account.profile.city && account.profile.diet ? next : "/profile"}
        state={{ next }}
      />
    );
  async function submit({ email, password, name }: Fields) {
    if (signup && !name) {
      setError("name", { message: "Enter your name." }, { shouldFocus: true });
      return;
    }
    if (signup && password.length < 15) {
      setError(
        "password",
        { message: "Use at least 15 characters." },
        { shouldFocus: true },
      );
      return;
    }
    try {
      await signIn(
        signup
          ? { action: "signup", body: { name, email, password } }
          : { action: "login", body: { email, password } },
      );
    } catch (error) {
      setError("root", { message: message(error) });
    }
  }
  return (
    <section className="access-layout">
      <div className="access-card surface">
        <h1>{signup ? "Create your account" : "Welcome back"}</h1>
        <p className="muted">
          {signup
            ? "Save your food preferences and delivery address."
            : "Log in to see your saved preferences."}
        </p>
        {account.status === "guest" && account.expired && (
          <p role="status">Your session ended. Please log in again.</p>
        )}
        <form onSubmit={handleSubmit(submit)} noValidate>
          <fieldset disabled={isSubmitting} className="fields access-fields">
            {signup && (
              <label>
                Name
                <input
                  autoComplete="name"
                  {...register("name")}
                  aria-invalid={!!errors.name}
                />
                {errors.name && <span role="alert">{errors.name.message}</span>}
              </label>
            )}
            <label>
              Email
              <input
                type="email"
                autoComplete="email"
                {...register("email")}
                aria-invalid={!!errors.email}
              />
              {errors.email && <span role="alert">{errors.email.message}</span>}
            </label>
            <div className="password-field">
              <label htmlFor="password">Password</label>
              <div className="password-input">
                <input
                  id="password"
                  type={show ? "text" : "password"}
                  autoComplete={signup ? "new-password" : "current-password"}
                  {...register("password")}
                  aria-invalid={!!errors.password}
                />
                <button
                  type="button"
                  onClick={() => setShow(!show)}
                  aria-label={show ? "Hide password" : "Show password"}
                >
                  {show ? <EyeOff size={20} /> : <Eye size={20} />}
                </button>
              </div>
              {errors.password ? (
                <span role="alert">{errors.password.message}</span>
              ) : (
                signup && <small>Use 15 to 128 characters.</small>
              )}
            </div>
            {errors.root && <p role="alert">{errors.root.message}</p>}
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting
                ? "Please wait…"
                : signup
                  ? "Create account"
                  : "Log in"}
              <ArrowRight size={18} />
            </Button>
          </fieldset>
        </form>
        <p className="switch-access">
          {signup ? "Already have an account?" : "New to Twiggy Genie?"}{" "}
          <Link to={signup ? "/login" : "/signup"} state={{ next }}>
            {signup ? "Log in" : "Sign up"}
          </Link>
        </p>
      </div>
      <img
        className="access-photo"
        alt=""
        src="/assets/food/indian-thali-spread.webp"
      />
    </section>
  );
}

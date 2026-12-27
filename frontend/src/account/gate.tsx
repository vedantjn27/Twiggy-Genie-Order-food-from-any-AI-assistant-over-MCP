import { useEffect, useState, type ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { Button } from "../components/ui/button";
import { restoreAccount, useAccount } from "../api/session";
export function AccountStatus({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const { pathname } = useLocation();
  const status = useAccount((s) => s.status);
  const [retrying, setRetrying] = useState(false);
  useEffect(() => {
    void restoreAccount(client).catch(() => {});
  }, [client]);
  if (
    !["/genie", "/login", "/signup", "/profile", "/cart", "/orders"].includes(
      pathname,
    ) &&
    !["/assistants", "/approvals", "/oauth/consent", "/consent"].includes(
      pathname,
    ) &&
    !pathname.startsWith("/groups/") &&
    !pathname.startsWith("/orders/") &&
    !pathname.startsWith("/explore")
  )
    return children;
  if (status === "checking")
    return (
      <p className="account-status" role="status">
        Getting things ready…
      </p>
    );
  if (status === "unavailable")
    return (
      <section className="account-status" role="alert">
        <p>We couldn’t check your sign-in. Please try again.</p>
        <Button
          disabled={retrying}
          onClick={async () => {
            setRetrying(true);
            try {
              await restoreAccount(client);
            } catch {
              // The unavailable state keeps the retry action visible.
            } finally {
              setRetrying(false);
            }
          }}
        >
          Try again
        </Button>
      </section>
    );
  return children;
}

export function ProfileGate({ children }: { children: ReactNode }) {
  const account = useAccount();
  const { pathname, search } = useLocation();
  if (!account.profile)
    return <Navigate to="/login" state={{ next: pathname + search }} replace />;
  return children;
}

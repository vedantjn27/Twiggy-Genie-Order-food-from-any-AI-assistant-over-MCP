import { useState } from "react";
import { Link, useLocation } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { useAccount, AccountError, message } from "../api/session";
import { Button } from "../components/ui/button";
import { inspectConsent, decideConsent } from "./data";
import "./assistants.css";

function Request({ id }: { id: string }) {
  const user = useAccount((s) => s.profile)!;
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const request = useQuery({
    queryKey: ["consent", user.id, id],
    queryFn: ({ signal }) => inspectConsent(id, signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  const details = request.data;
  async function decide(allow: boolean) {
    if (!details || sending || error) return;
    setSending(true);
    try {
      const url = await decideConsent(id, details, allow);
      if (useAccount.getState().profile?.id === user.id)
        window.location.replace(url);
    } catch {
      setError(
        "We couldn’t complete this request. Return to the assistant and start again.",
      );
      setSending(false);
    }
  }
  if (request.isPending)
    return <p role="status">Checking the connection request…</p>;
  if (!details)
    return (
      <div role="alert">
        <p>
          {request.error instanceof AccountError && request.error.status === 404
            ? "This request has expired or is unavailable. Start again from your assistant."
            : message(request.error)}
        </p>
        <Button variant="outline" onClick={() => request.refetch()}>
          Check again
        </Button>
      </div>
    );
  return (
    <>
      <ShieldCheck size={32} />
      <h1>Connect {details.client_id}?</h1>
      <p>Signed in as {user.email ?? user.name}</p>
      <p>
        This assistant can search menus, see and change your cart, and place,
        track or cancel orders for you.
      </p>
      <p className="food-warning">
        {user.settings?.phone_approval
          ? "You’ll review orders here before the assistant can place them."
          : "The assistant can place orders without a separate approval here."}
      </p>
      <dl className="connection-details">
        <div>
          <dt>Access</dt>
          <dd>Food ordering ({details.scope.toUpperCase()})</dd>
        </div>
        <div>
          <dt>Twiggy Genie service</dt>
          <dd>{details.resource}</dd>
        </div>
        <div>
          <dt>Return to</dt>
          <dd>{details.redirect_uri}</dd>
        </div>
      </dl>
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <Button
          variant="outline"
          disabled={sending || !!error}
          onClick={() => decide(false)}
        >
          Decline
        </Button>
        <Button disabled={sending || !!error} onClick={() => decide(true)}>
          {sending ? "Returning…" : "Allow access"}
        </Button>
      </div>
      <Link to="/assistants" className="account-link">
        Manage assistant access
      </Link>
    </>
  );
}
export default function ConsentPage() {
  const { pathname, search } = useLocation();
  const user = useAccount((s) => s.profile);
  const ids = new URLSearchParams(search).getAll("request_id");
  const id = ids[0] ?? "";
  return (
    <section className="page assistant-page">
      <div className="assistant-box surface consent-box">
        {ids.length !== 1 || !/^[a-f0-9]{32}$/.test(id) ? (
          <p role="alert">
            This invitation isn’t valid. Start again from your assistant.
          </p>
        ) : !user ? (
          <>
            <h1>Connect an assistant</h1>
            <p>Log in to review the requested access.</p>
            <Button asChild>
              <Link
                to="/login"
                state={{ next: pathname + "?request_id=" + id }}
              >
                Log in to continue
              </Link>
            </Button>
          </>
        ) : (
          <Request id={id} key={user.id + id} />
        )}
      </div>
    </section>
  );
}

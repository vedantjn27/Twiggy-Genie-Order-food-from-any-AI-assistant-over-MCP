import { useState } from "react";
import { Link } from "react-router";
import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { message, useAccount, setPhoneApproval } from "../api/session";
import { origin } from "../api/origin";
import { Button } from "../components/ui/button";
import { ConfirmDialog } from "../cart/dialog";
import { placedDate } from "../cart/checkout";
import {
  connections,
  createConnection,
  disconnect,
  type Connection,
} from "./data";
import "./assistants.css";

function CopyButton({ value, label }: { value: string; label: string }) {
  return (
    <Button
      variant="outline"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          toast.success("Copied");
        } catch {
          toast.error("Select the text to copy it manually.");
        }
      }}
    >
      <Copy size={16} />
      {label}
    </Button>
  );
}
function Settings() {
  const user = useAccount((s) => s.profile)!;
  const client = useQueryClient();
  const key = ["connections", user.id];
  const list = useInfiniteQuery({
    queryKey: key,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => connections(pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
  });
  const [name, setName] = useState("");
  const [secret, setSecret] = useState<Awaited<
    ReturnType<typeof createConnection>
  > | null>(null);
  const [dialog, setDialog] = useState<"setting" | Connection | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [show, setShow] = useState(false);
  const approval = user.settings?.phone_approval;
  const address = new URL("/mcp", origin).href;
  const rows = list.data?.pages.flatMap((p) => p.items) ?? [];
  async function run(operation: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await operation();
    } catch (error) {
      setError(message(error));
    } finally {
      setBusy(false);
      setDialog(null);
      if (useAccount.getState().profile?.id === user.id) {
        void client.invalidateQueries({ queryKey: key });
        void client.invalidateQueries({ queryKey: ["approvals", user.id] });
      }
    }
  }
  return (
    <section className="page assistant-page">
      <div className="discovery-heading">
        <h1>Connected assistants</h1>
        <Button variant="outline" asChild>
          <Link to="/approvals">Order approvals</Link>
        </Button>
      </div>
      <div className="assistant-box surface">
        <ShieldCheck size={30} />
        <h2>Ask me before an assistant places an order</h2>
        <p>
          {approval
            ? "You’ll review each requested order here before it’s placed."
            : "Assistants can place orders without a separate approval here."}
        </p>
        <Button
          variant="outline"
          aria-pressed={approval}
          disabled={busy}
          onClick={() => setDialog("setting")}
        >
          {approval ? "Turn off approvals" : "Turn on approvals"}
        </Button>
      </div>
      {error && (
        <p className="food-warning" role="alert">
          {error}
        </p>
      )}
      <div className="assistant-box surface">
        <h2>Connect an assistant</h2>
        <p>
          Only connect assistants you trust. They can view and edit your cart,
          place orders, track them and cancel eligible orders.
        </p>
        {secret ? (
          <div className="key-details">
            <h3>Save your key now</h3>
            <p>
              Shown once for {secret.label}. Keep it private and use it only in
              your assistant’s connection settings.
            </p>
            <code>{secret.token}</code>
            <CopyButton value={secret.token} label="Copy key" />
            <p className="hint">Expires {placedDate(secret.expires_at)}</p>
            <Button onClick={() => setSecret(null)}>Done, hide key</Button>
          </div>
        ) : (
          <form
            className="connection-form"
            onSubmit={(event) => {
              event.preventDefault();
              if (!name.trim()) return;
              void run(async () => {
                const connection = await createConnection(name.trim());
                setSecret(connection);
                setName("");
                setShow(true);
              });
            }}
          >
            <label className="field">
              Assistant name
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                maxLength={120}
                disabled={busy}
              />
            </label>
            <Button type="submit" disabled={busy || !name.trim()}>
              <KeyRound size={18} />
              {busy ? "Working…" : "Create connection key"}
            </Button>
          </form>
        )}
        <Button
          variant="plain"
          onClick={() => setShow(!show)}
          aria-expanded={show}
        >
          {show ? "Hide setup details" : "How to connect"}
        </Button>
        {show && (
          <section className="key-details">
            <p>
              In your assistant’s MCP settings, choose Streamable HTTP and enter
              this address.
            </p>
            <code>{address}</code>
            <CopyButton label="Copy address" value={address} />
            <p>
              Choose Bearer authentication and paste the key. If your assistant
              asks for an Authorization header, enter the word Bearer, a space,
              then your key.
            </p>
          </section>
        )}
      </div>
      <div className="assistant-box surface">
        <h2>Active connections</h2>
        {list.isPending ? (
          <p role="status">Loading assistants…</p>
        ) : list.isError ? (
          <p role="alert">
            {message(list.error)}{" "}
            <Button onClick={() => list.refetch()}>Try again</Button>
          </p>
        ) : !rows.length ? (
          <p className="hint">You haven’t connected any assistants yet.</p>
        ) : (
          <ul className="connection-list">
            {rows.map((row) => (
              <li key={row.id}>
                <div>
                  <strong>{row.label}</strong>
                  <p className="hint">Added {placedDate(row.created_at)}</p>
                  <p className="hint">Expires {placedDate(row.expires_at)}</p>
                </div>
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => setDialog(row)}
                >
                  Disconnect
                </Button>
              </li>
            ))}
          </ul>
        )}
        {list.hasNextPage && (
          <Button
            disabled={list.isFetching}
            onClick={() => list.fetchNextPage()}
          >
            Show more
          </Button>
        )}
      </div>
      {dialog && (
        <ConfirmDialog
          title={
            dialog === "setting"
              ? approval
                ? "Turn off approvals?"
                : "Turn on approvals?"
              : "Disconnect " + dialog.label + "?"
          }
          description={
            dialog === "setting"
              ? approval
                ? "Assistants can place orders without a separate review here. Pending requests will expire."
                : "New orders from assistants will need your approval here. Existing reviews will expire."
              : "This assistant will lose access and any pending order from it will expire."
          }
          action={
            dialog === "setting"
              ? approval
                ? "Turn off"
                : "Turn on"
              : "Disconnect"
          }
          busy={busy}
          onClose={() => setDialog(null)}
          onConfirm={() =>
            run(async () => {
              if (dialog === "setting") await setPhoneApproval(!approval);
              else {
                await disconnect(dialog.id);
                if (secret?.id === dialog.id) setSecret(null);
              }
            })
          }
        />
      )}
    </section>
  );
}
export default function Assistants() {
  const user = useAccount((s) => s.profile)!;
  return <Settings key={user.id} />;
}

import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";
import { Copy, LockKeyhole, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { useAccount, message, AccountError } from "../api/session";
import { Button } from "../components/ui/button";
import { ConfirmDialog } from "../cart/dialog";
import { useRemaining } from "../cart/checkout";
import { Choices } from "./choices";
import { Review, AllergyConsent } from "./review";
import {
  readGroup,
  readMenu,
  change,
  edit,
  review,
  confirm,
  type Group,
  type GroupPreview,
} from "./data";

export function GroupRoom({
  id,
  code,
  onForget,
}: {
  id: string;
  code?: string;
  onForget: () => void;
}) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const owner = useAccount((s) => s.profile);
  const key = ["group", id, owner?.id] as const;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [dialog, setDialog] = useState<"leave" | "lock" | null>(null);
  const [approval, setApproval] = useState<{
    version: number;
    profile?: number;
    preview?: GroupPreview;
  } | null>(null);
  const group = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => readGroup(id, signal),
    retry: false,
    refetchInterval: (query) =>
      busy ||
      query.state.data?.status === "PLACED" ||
      (query.state.error instanceof AccountError &&
        query.state.error.status === 404)
        ? false
        : 5000,
  });
  const data = group.data;
  const menu = useQuery({
    queryKey: [...key, "menu", data?.version, owner?.profile_version],
    queryFn: ({ signal }) => readMenu(id, signal),
    enabled: !!data && data.status !== "PLACED",
    retry: false,
    refetchInterval: busy ? false : 5000,
  });
  const remaining = useRemaining(data?.expires_at);
  const blocked =
    busy || group.isError || menu.isError || !menu.data || !remaining;
  const current =
    approval &&
    approval.version === data?.version &&
    approval.profile === owner?.profile_version &&
    !data?.conflicts.length &&
    data?.status === "LOCKED";
  async function run(action: () => Promise<Group | void>, placing = false) {
    if (busy || !data || !remaining) return;
    setBusy(true);
    setError("");
    try {
      await client.cancelQueries({ queryKey: key });
      const result = await action();
      if (result && useAccount.getState().profile?.id === owner?.id)
        client.setQueryData(key, result);
    } catch (error) {
      if (placing) setApproval(null);
      if (placing && !(error instanceof AccountError && error.status < 500))
        setError(
          "We couldn’t confirm the result. Check your group and recent orders before trying again.",
        );
      else setError(message(error));
    } finally {
      setDialog(null);
      setBusy(false);
      void client.invalidateQueries({ queryKey: key });
    }
  }
  async function preview(acknowledge = false) {
    if (!data || !data.is_host || blocked) return;
    await run(async () => {
      const version = data.version;
      const profile = owner?.profile_version;
      try {
        const result = await review(data, acknowledge);
        setApproval({ version, profile, preview: result });
      } catch (error) {
        if (
          !acknowledge &&
          error instanceof AccountError &&
          error.code === "ACK_REQUIRED"
        )
          setApproval({ version, profile });
        else throw error;
      }
    });
  }
  async function place(amount?: number) {
    if (!data || !approval?.preview || !current || blocked) return;
    const pending = approval.preview;
    await run(async () => {
      const order = await confirm(data, pending, amount);
      if (useAccount.getState().profile?.id !== owner?.id) return;
      client.setQueryData(["order", owner?.id, order.order_id], order);
      void client.invalidateQueries({ queryKey: ["recent-orders", owner?.id] });
      void client.invalidateQueries({ queryKey: ["usuals", owner?.id] });
      setApproval(null);
      navigate("/orders/" + order.order_id);
    }, true);
  }
  function exit() {
    onForget();
    client.removeQueries({ queryKey: key });
    navigate("/groups", { replace: true });
  }
  if (group.isPending)
    return (
      <p role="status" className="browse-status">
        Opening your group…
      </p>
    );
  if (
    !data ||
    (group.error instanceof AccountError && group.error.status === 404) ||
    !remaining
  )
    return (
      <section className="page groups-page">
        <h1>Group unavailable</h1>
        <p className="muted">
          {!data &&
          !(group.error instanceof AccountError && group.error.status === 404)
            ? message(group.error)
            : "This group expired or you no longer have access."}
        </p>
        <div className="actions">
          <Button onClick={() => group.refetch()}>Check again</Button>
          <Button variant="outline" onClick={exit}>
            Return to groups
          </Button>
        </div>
      </section>
    );
  const host = data.is_host;
  const open = data.status === "OPEN";
  return (
    <section className="page groups-page">
      <Button asChild variant="plain">
        <Link to="/groups">All groups</Link>
      </Button>
      <div className="discovery-heading">
        <h1>{data.restaurant}</h1>
        <span className="order-status">
          {open
            ? "Choosing dishes"
            : data.status === "LOCKED"
              ? "Locked for review"
              : "Order placed"}
        </span>
      </div>
      <p className="hint">
        {host ? "You’re hosting" : "You’re a guest"} · {data.members.length}{" "}
        {data.members.length === 1 ? "person" : "people"} · Expires{" "}
        {new Date(data.expires_at).toLocaleString("en-IN")}
      </p>
      {data.status === "PLACED" ? (
        <div className="group-box surface">
          <h2>Your group order is placed</h2>
          {host && data.order_id ? (
            <Button asChild>
              <Link to={"/orders/" + data.order_id}>Track order</Link>
            </Button>
          ) : (
            <p>Your host can follow the order and share updates.</p>
          )}
        </div>
      ) : (
        <>
          {host && open && (
            <div className="group-invite surface">
              <div>
                <strong>Invite friends</strong>
                <p className="hint">
                  Share this code privately. Guests enter it under Groups.
                </p>
              </div>
              {code ? (
                <>
                  <span className="invitation">{code}</span>
                  <Button
                    variant="outline"
                    onClick={async () => {
                      try {
                        await navigator.clipboard.writeText(code);
                        toast.success("Invitation copied");
                      } catch {
                        toast.error("Select the code to copy it.");
                      }
                    }}
                  >
                    <Copy size={16} />
                    Copy code
                  </Button>
                </>
              ) : (
                <p className="hint">
                  The invitation was shown when you created this group. Ask
                  guests to use the code you shared.
                </p>
              )}
            </div>
          )}
          {error && (
            <div role="alert" className="food-warning">
              {error}{" "}
              {host && (
                <Link to="/orders" className="account-link">
                  Check orders
                </Link>
              )}
              {host && (
                <Link to="/profile" className="account-link">
                  Edit profile
                </Link>
              )}
            </div>
          )}
          {(group.isError || menu.isError) && (
            <p role="alert">
              We couldn’t update your group. Refresh to see the latest choices.
            </p>
          )}
          {approval && !current && (
            <p role="alert">
              Your group or profile changed. Review the latest choices again.
            </p>
          )}
          {current && approval?.preview ? (
            <Review
              group={data}
              preview={approval.preview}
              place={place}
              disabled={blocked}
              close={() => setApproval(null)}
            />
          ) : current ? (
            <AllergyConsent
              disabled={blocked}
              accept={() => preview(true)}
              close={() => setApproval(null)}
            />
          ) : (
            <>
              <div className="group-controls">
                <Button
                  variant="outline"
                  disabled={busy || group.isFetching || menu.isFetching}
                  onClick={() => {
                    void group.refetch();
                    void menu.refetch();
                  }}
                >
                  <RefreshCw size={16} />
                  Refresh
                </Button>
                {host ? (
                  open ? (
                    <Button
                      disabled={
                        blocked || !data.items.length || !!data.conflicts.length
                      }
                      onClick={() => setDialog("lock")}
                    >
                      <LockKeyhole size={16} />
                      Lock choices
                    </Button>
                  ) : (
                    <>
                      <Button
                        variant="outline"
                        disabled={busy || group.isError}
                        onClick={() => run(() => change(data, "unlock"))}
                      >
                        Unlock choices
                      </Button>
                      <Button
                        disabled={
                          blocked ||
                          !!data.conflicts.length ||
                          !data.items.length
                        }
                        onClick={() => preview()}
                      >
                        Review group order
                      </Button>
                    </>
                  )
                ) : open ? (
                  <Button
                    variant="plain"
                    disabled={busy || group.isError}
                    onClick={() => setDialog("leave")}
                  >
                    Leave group
                  </Button>
                ) : (
                  <p className="hint">Your host is reviewing the order.</p>
                )}
              </div>
              {menu.data ? (
                <Choices
                  group={data}
                  menu={menu.data}
                  disabled={blocked}
                  update={(dish, quantity, shared, member) =>
                    run(() => edit(data, dish, quantity, shared, member))
                  }
                />
              ) : (
                menu.isPending && <p role="status">Loading the menu…</p>
              )}
            </>
          )}
          {dialog && (
            <ConfirmDialog
              title={
                dialog === "lock"
                  ? "Lock everyone’s choices?"
                  : "Leave this group?"
              }
              description={
                dialog === "lock"
                  ? "Guests can’t join or change dishes until you unlock the group. You can still review the order before confirming."
                  : "Your dishes will be removed. You’ll need the invitation code to join again."
              }
              action={dialog === "lock" ? "Lock choices" : "Leave group"}
              busy={busy}
              disabled={
                !open ||
                group.isError ||
                (dialog === "lock" && !!data.conflicts.length)
              }
              onClose={() => setDialog(null)}
              onConfirm={() =>
                run(async () => {
                  if (dialog === "lock") return change(data, "lock");
                  await change(data, "leave");
                  exit();
                })
              }
            />
          )}
        </>
      )}
    </section>
  );
}

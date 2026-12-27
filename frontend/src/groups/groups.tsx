import { useState } from "react";
import { useLocation, useNavigate, useParams, Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { UsersRound, ArrowRight } from "lucide-react";
import { Button } from "../components/ui/button";
import { useAccount, message, AccountError } from "../api/session";
import { catalog } from "../api/catalog";
import { dietNames, readable } from "../meal";
import { joinGroup, startGroup, useRooms, forget } from "./data";
import { GroupRoom } from "./room";
import "./groups.css";

function Lobby() {
  const user = useAccount((s) => s.profile);
  const { state } = useLocation();
  const navigate = useNavigate();
  const options = useQuery(catalog);
  const rooms = useRooms((s) => s.rooms);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [join, setJoin] = useState(!state?.restaurantId);
  async function run(operation: () => Promise<{ id: string }>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const group = await operation();
      navigate("/groups/" + group.id, { replace: true });
    } catch (error) {
      setError(
        error instanceof AccountError && error.status === 404
          ? "Check the invitation code. The group may have expired."
          : message(error),
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="page groups-page">
      <h1>Group orders</h1>
      {rooms.length > 0 && (
        <section className="group-list">
          <h2>Your groups in this tab</h2>
          {rooms.map((room) => (
            <Link
              className="surface group-entry"
              to={"/groups/" + room.id}
              key={room.id}
            >
              <div>
                <strong>{room.restaurant}</strong>
                <p className="hint">
                  {room.owner ? "Host" : "Guest"} · Until{" "}
                  {new Date(room.expires).toLocaleString("en-IN")}
                </p>
              </div>
              <ArrowRight size={19} />
            </Link>
          ))}
        </section>
      )}
      <div className="group-grid">
        <section className="group-box surface">
          <UsersRound size={28} />
          <h2>Start a group</h2>
          <p>
            Choose one restaurant, invite friends and review everyone’s choices
            before ordering.
          </p>
          {user &&
          state?.restaurantId &&
          /^R\d{3}$/.test(state.restaurantId) ? (
            <>
              <strong>{state.restaurant}</strong>
              <Button
                disabled={busy}
                onClick={() => run(() => startGroup(state.restaurantId))}
              >
                {busy ? "Working…" : "Create group"}
              </Button>
            </>
          ) : (
            <Button asChild>
              <Link to="/explore">
                {user ? "Choose a restaurant" : "Log in to choose a restaurant"}
              </Link>
            </Button>
          )}
        </section>
        <section className="group-box surface">
          <h2>Join a group</h2>
          {!join ? (
            <Button variant="outline" onClick={() => setJoin(true)}>
              Enter an invitation code
            </Button>
          ) : options.isError ? (
            <p role="alert">
              We couldn’t load food preferences.{" "}
              <Button onClick={() => options.refetch()}>Try again</Button>
            </p>
          ) : !options.data ? (
            <p role="status">Loading choices…</p>
          ) : (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const data = new FormData(event.currentTarget);
                const diet = options.data?.diets.find(
                  (d) => d === data.get("diet"),
                );
                const name = String(data.get("name")).trim();
                const code = String(data.get("code")).trim();
                const allergens = [
                  ...new Set([
                    ...data.getAll("allergens").map(String),
                    ...String(data.get("extra"))
                      .split(/[,\n]/)
                      .map((item) => item.trim())
                      .filter(Boolean),
                  ]),
                ];
                if (!diet || !name || code.length < 16) {
                  setError("Enter your name, diet and full invitation code.");
                  return;
                }
                if (
                  allergens.length > 40 ||
                  allergens.some((a) => a.length > 120)
                ) {
                  setError(
                    "Use up to 40 allergies, each up to 120 characters.",
                  );
                  return;
                }
                void run(() => joinGroup({ name, code, diet, allergens }));
              }}
            >
              <fieldset className="group-fields" disabled={busy}>
                <label>
                  Invitation code
                  <input
                    autoComplete="off"
                    name="code"
                    required
                    minLength={16}
                    maxLength={128}
                    spellCheck={false}
                  />
                </label>
                <label>
                  Your name
                  <input
                    name="name"
                    autoComplete="name"
                    required
                    maxLength={120}
                  />
                </label>
                <label>
                  Diet
                  <select name="diet" required defaultValue="">
                    <option value="">Choose a diet</option>
                    {options.data.diets.map((d) => (
                      <option value={d} key={d}>
                        {dietNames[d]}
                      </option>
                    ))}
                  </select>
                </label>
                <fieldset>
                  <legend>Allergens to avoid</legend>
                  <div className="chips">
                    {options.data.allergens.map((a) => (
                      <label key={a}>
                        <input type="checkbox" name="allergens" value={a} />
                        <span>{readable(a)}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
                <label>
                  Other allergies, separated by commas
                  <input name="extra" maxLength={4800} />
                </label>
                <p className="hint">
                  Keep this tab open. Refreshing it ends your guest access.
                </p>
                <Button type="submit">
                  {busy ? "Joining…" : "Join group"}
                </Button>
              </fieldset>
            </form>
          )}
        </section>
      </div>
      {error && (
        <p role="alert" className="food-warning">
          {error}
        </p>
      )}
    </section>
  );
}
export default function Groups() {
  const { groupId } = useParams();
  const room = useRooms((s) => s.rooms.find((r) => r.id === groupId));
  const user = useAccount((s) => s.profile);
  if (!groupId) return <Lobby />;
  if (!/^[a-f0-9]{32}$/.test(groupId) || (!room && !user))
    return (
      <section className="page">
        <h1>Open your group</h1>
        <p className="muted">
          Guests need an invitation code to join. Hosts can log in to return to
          their group.
        </p>
        <div className="actions">
          <Button asChild>
            <Link to="/groups">Join with a code</Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/login" state={{ next: "/groups/" + groupId }}>
              Log in as host
            </Link>
          </Button>
        </div>
      </section>
    );
  return (
    <GroupRoom
      key={groupId + (user?.id ?? "guest")}
      id={groupId}
      code={room?.code}
      onForget={() => forget(groupId)}
    />
  );
}

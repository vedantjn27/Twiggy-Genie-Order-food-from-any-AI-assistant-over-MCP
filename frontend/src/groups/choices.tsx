import { useState } from "react";
import { Minus, Plus, Trash2 } from "lucide-react";
import { Button } from "../components/ui/button";
import { money, AllergyNote } from "../discovery/shared";
import type { Group, Menu } from "./data";
type Edit = (
  dish: string,
  quantity: number,
  shared: boolean,
  member?: string,
) => void;
const reasons: Record<string, string> = {
  ALLERGEN_BLOCKED: "An allergen is listed",
  DIET_BLOCKED: "Doesn’t match the selected diet",
  RESTAURANT_CLOSED: "Restaurant closed",
  CATALOG_CHANGED: "Dish unavailable",
};
export function Choices({
  group,
  menu,
  update,
  disabled,
}: {
  group: Group;
  menu: Menu;
  update: Edit;
  disabled: boolean;
}) {
  const [search, setSearch] = useState("");
  const [shared, setShared] = useState(false);
  const open = group.status === "OPEN";
  const dishes = menu.items.filter((d) =>
    d.name.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const name = (id: string) => group.members.find((m) => m.id === id)?.name;
  return (
    <div className="group-grid">
      {open && (
        <section className="group-box surface">
          <h2>Choose dishes</h2>
          <AllergyNote items={menu.unverifiable_allergies} />
          <div className="order-switch" role="group" aria-label="Who is eating">
            <Button
              variant="plain"
              aria-pressed={!shared}
              onClick={() => setShared(false)}
            >
              For me
            </Button>
            <Button
              variant="plain"
              aria-pressed={shared}
              onClick={() => setShared(true)}
            >
              For everyone
            </Button>
          </div>
          <input
            type="search"
            className="group-search"
            aria-label="Search group menu"
            placeholder="Search dishes"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          {dishes.length === 0 && (
            <p className="hint">No available dishes match this search.</p>
          )}
          <ul className="group-items">
            {dishes.map((d) => {
              const count =
                group.items.find(
                  (i) =>
                    i.member_id === group.my_member_id &&
                    i.dish_id === d.dish_id &&
                    i.shared === shared,
                )?.quantity ?? 0;
              return (
                <li key={d.dish_id}>
                  <div>
                    <strong>{d.name}</strong>
                    <p className="hint">{money(d.price)} each</p>
                  </div>
                  {shared && !d.shared_allowed ? (
                    <p className="dish-reasons">Not suitable for everyone</p>
                  ) : (
                    <Button
                      variant="outline"
                      disabled={disabled}
                      aria-label={"Add " + d.name}
                      onClick={() => update(d.dish_id, count + 1, shared)}
                    >
                      <Plus size={16} />
                      Add
                    </Button>
                  )}
                </li>
              );
            })}
          </ul>
        </section>
      )}
      <section className="group-box surface">
        <h2>Everyone’s choices</h2>
        {group.conflicts.length > 0 && (
          <p role="alert" className="food-warning">
            Some dishes don’t fit everyone’s preferences. Remove the affected
            choices before checkout.
          </p>
        )}
        {group.members.map((member) => {
          const mine = member.id === group.my_member_id;
          const items = group.items.filter((i) => i.member_id === member.id);
          return (
            <div className="group-member" key={member.id}>
              <h3>
                {member.name}
                {mine ? " (you)" : ""}
                {member.id === group.members[0]?.id ? " · Host" : ""}
              </h3>
              {!items.length ? (
                <p className="hint">No dishes yet</p>
              ) : (
                <ul className="group-items">
                  {items.map((item) => {
                    const dish = menu.items.find(
                      (d) => d.dish_id === item.dish_id,
                    );
                    const label = dish?.name ?? "Dish outside your preferences";
                    const conflicts = group.conflicts.filter(
                      (c) =>
                        c.dish_id === item.dish_id &&
                        (item.shared || c.member_id === member.id),
                    );
                    return (
                      <li key={item.dish_id + item.shared}>
                        <div>
                          <strong>
                            {item.quantity} × {label}
                          </strong>
                          <p className="hint">
                            {item.shared ? "For everyone" : "Personal"}
                            {dish
                              ? " · " + money(dish.price * item.quantity)
                              : ""}
                          </p>
                          {conflicts.map((c, index) => (
                            <p className="dish-reasons" key={index}>
                              {name(c.member_id)} ·{" "}
                              {reasons[c.code] ?? "Please review this dish"}
                            </p>
                          ))}
                        </div>
                        {open && (mine || group.is_host) && (
                          <div className="actions">
                            {mine && (
                              <Button
                                variant="plain"
                                aria-label={"Decrease " + label}
                                disabled={disabled}
                                onClick={() =>
                                  update(
                                    item.dish_id,
                                    item.quantity - 1,
                                    item.shared,
                                  )
                                }
                              >
                                <Minus size={16} />
                              </Button>
                            )}
                            <Button
                              variant="plain"
                              aria-label={
                                "Remove " + label + " for " + member.name
                              }
                              disabled={disabled}
                              onClick={() =>
                                update(item.dish_id, 0, item.shared, member.id)
                              }
                            >
                              <Trash2 size={16} />
                            </Button>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          );
        })}
      </section>
    </div>
  );
}

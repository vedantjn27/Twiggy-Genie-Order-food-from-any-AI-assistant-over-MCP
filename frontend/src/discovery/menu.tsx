import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router";
import { ArrowLeft, Search, Star, Clock3, Leaf } from "lucide-react";
import { getMenu, blockedReason } from "../api/discovery";
import { AccountError, message, useAccount } from "../api/session";
import { Button } from "../components/ui/button";
import { AddDish, CartFeedback, MiniCart } from "../cart/cart";
import {
  AllergyNote,
  CuisineImage,
  DeliveryNote,
  DiscoveryGate,
  money,
} from "./shared";

function MenuContent() {
  const { restaurantId = "" } = useParams();
  const [params] = useSearchParams();
  const user = useAccount((s) => s.profile)!;
  const [term, setTerm] = useState("");
  const [showBlocked, setShowBlocked] = useState(true);
  const menu = useQuery({
    queryKey: ["menu", user.id, user.profile_version, restaurantId],
    queryFn: ({ signal }) => getMenu(restaurantId, signal),
    enabled: /^R[0-9]{3}$/.test(restaurantId),
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
  });
  const data = menu.data;
  const rows = data?.dishes.filter(
    (row) =>
      (showBlocked || row.allowed) &&
      (row.dish.name
        .toLocaleLowerCase()
        .includes(term.trim().toLocaleLowerCase()) ||
        row.dish.base_name
          .toLocaleLowerCase()
          .includes(term.trim().toLocaleLowerCase())),
  );
  return (
    <section className="page discovery">
      <Button asChild variant="plain">
        <Link to={"/explore?" + params}>
          <ArrowLeft size={17} />
          Back to restaurants
        </Link>
      </Button>
      {!/^R[0-9]{3}$/.test(restaurantId) ? (
        <p role="alert">This restaurant isn’t available.</p>
      ) : menu.isPending ? (
        <p className="browse-status" role="status">
          Opening the menu…
        </p>
      ) : menu.isError ? (
        <div className="browse-status" role="alert">
          <p>{message(menu.error)}</p>
          <Button onClick={() => menu.refetch()}>Try again</Button>
        </div>
      ) : (
        data && (
          <>
            <div className="menu-heading surface">
              <CuisineImage
                cuisine={data.restaurant.cuisine}
                restaurantId={data.restaurant.id}
              />
              <div>
                <p className="eyebrow">{data.restaurant.cuisine}</p>
                <h1>{data.restaurant.name}</h1>
                <div className="restaurant-facts">
                  <span className="rating">
                    <Star size={16} aria-hidden="true" />
                    {data.restaurant.rating.toFixed(1)} / 5
                  </span>
                  <span>Hours: {data.restaurant.open_hours} IST</span>
                </div>
                <DeliveryNote />
                {data.dishes.some((row) => row.allowed) && (
                  <Button asChild variant="outline">
                    <Link
                      to="/groups"
                      state={{ restaurantId, restaurant: data.restaurant.name }}
                    >
                      Start a group order
                    </Link>
                  </Button>
                )}
              </div>
            </div>
            <AllergyNote items={data.unverifiable_allergies} />
            {data.approximate_eta && (
              <p className="hint browse-notes">
                Delivery times are approximate for your city. Add your exact
                location in your profile for a closer estimate.
              </p>
            )}
            <div className="menu-controls">
              <label className="search">
                <Search size={19} aria-hidden="true" />
                <input
                  type="search"
                  value={term}
                  onChange={(e) => setTerm(e.target.value)}
                  maxLength={120}
                  aria-label="Search this menu"
                  placeholder="Search this menu"
                />
              </label>
              <label className="browse-toggles">
                <input
                  type="checkbox"
                  checked={showBlocked}
                  onChange={(e) => setShowBlocked(e.target.checked)}
                />
                Include unavailable dishes
              </label>
            </div>
            <p className="hint">
              Prices are per dish, before delivery and taxes. Availability
              follows your saved food preferences and order limits.
            </p>
            <p role="status" className="result-count">
              {rows?.length} dish{rows?.length === 1 ? "" : "es"} shown
            </p>
            <CartFeedback />
            <div className="menu-with-cart">
              {rows?.length ? (
                <div className="menu-grid">
                  {rows.map(
                    ({ dish, allowed, blocked_reasons, eta_minutes }) => (
                      <article
                        key={dish.id}
                        className={
                          "dish-card surface" +
                          (allowed ? "" : " dish-unavailable")
                        }
                      >
                        <div className="card-title">
                          <h2>{dish.name}</h2>
                          <strong>{money(dish.price)}</strong>
                        </div>
                        <div className="dish-tags">
                          <span>
                            <Leaf size={15} aria-hidden="true" />
                            {
                              {
                                veg: "Vegetarian",
                                egg: "Contains egg",
                                nonveg: "Non-vegetarian",
                              }[dish.veg_type]
                            }
                          </span>
                          {dish.jain_friendly && <span>Jain-friendly</span>}
                          <span>Spice {dish.spice_level}/5</span>
                        </div>
                        <div className="restaurant-facts">
                          <span>
                            <Star size={15} aria-hidden="true" />
                            {dish.rating.toFixed(1)} / 5
                          </span>
                          <span>
                            <Clock3 size={15} aria-hidden="true" />
                            Est. {eta_minutes} min
                          </span>
                        </div>
                        <p className="hint">
                          {dish.allergens.length
                            ? "Listed allergens: " +
                              dish.allergens
                                .map((a) => a.replaceAll("_", " "))
                                .join(", ") +
                              "."
                            : "No allergens listed; this is not an allergy-free guarantee."}
                        </p>
                        {allowed ? (
                          <>
                            <p className="open-label">
                              Matches your diet and order limits
                            </p>
                            <AddDish
                              dishId={dish.id}
                              restaurantId={dish.restaurant_id}
                              name={dish.name}
                            />
                          </>
                        ) : (
                          <div className="dish-reasons">
                            <strong>Unavailable for you</strong>
                            <ul>
                              {[
                                ...new Set(
                                  blocked_reasons.map((reason) =>
                                    blockedReason(reason.rule),
                                  ),
                                ),
                              ].map((reason) => (
                                <li key={reason}>{reason}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </article>
                    ),
                  )}
                </div>
              ) : (
                <div className="empty-food surface">
                  <h2>No dishes to show</h2>
                  <p>
                    Try a different search or include unavailable dishes to see
                    why they don’t match.
                  </p>
                  <Button
                    variant="plain"
                    onClick={() => {
                      setTerm("");
                      setShowBlocked(true);
                    }}
                  >
                    Reset menu filters
                  </Button>
                </div>
              )}
              <MiniCart />
            </div>
          </>
        )
      )}
    </section>
  );
}
export default function MenuPage() {
  return (
    <DiscoveryGate>
      <MenuContent />
    </DiscoveryGate>
  );
}

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import {
  ArrowUpRight,
  Search,
  Star,
  Clock3,
  SlidersHorizontal,
} from "lucide-react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { catalog } from "./api/catalog";
import { AccountError, message, useAccount } from "./api/session";
import {
  defaults,
  filtersSchema,
  filterParams,
  readFilters,
  getRestaurants,
  suggestedFilter,
  type Filters,
} from "./api/discovery";
import { Button } from "./components/ui/button";
import {
  AllergyNote,
  CuisineImage,
  DeliveryNote,
  DiscoveryGate,
  money,
} from "./discovery/shared";

function FiltersForm({
  value,
  apply,
  cuisines,
}: {
  value: Filters;
  apply: (value: Filters) => void;
  cuisines: string[];
}) {
  const {
    register,
    reset,
    handleSubmit,
    formState: { errors },
  } = useForm<Filters>({
    resolver: zodResolver(filtersSchema),
    defaultValues: value,
  });
  return (
    <form className="browse-filters surface" onSubmit={handleSubmit(apply)}>
      <div className="browse-search">
        <label className="search">
          <Search size={19} aria-hidden="true" />
          <input
            {...register("q")}
            maxLength={120}
            placeholder="Find a dish or restaurant"
            aria-label="Find a dish or restaurant"
            type="search"
          />
        </label>
        <Button type="submit">Search</Button>
      </div>
      <div className="fields">
        <label>
          Cuisine
          <select {...register("cuisine")}>
            <option value="">All cuisines</option>
            {!cuisines.includes(value.cuisine) && value.cuisine && (
              <option>{value.cuisine}</option>
            )}
            {cuisines.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Sort by
          <select {...register("sort")}>
            <option value="recommended">Recommended</option>
            <option value="rating">Highest rated</option>
            <option value="price">Lowest dish price</option>
            <option value="eta">Quickest delivery</option>
          </select>
        </label>
        <label>
          Price per dish, up to ₹
          <input
            type="number"
            min={1}
            step={1}
            {...register("max_price")}
            aria-invalid={!!errors.max_price}
          />
          {errors.max_price && (
            <small role="alert">{errors.max_price.message}</small>
          )}
        </label>
      </div>
      <div className="browse-toggles">
        <label>
          <input type="checkbox" {...register("veg")} />
          Vegetarian only
        </label>
        <label>
          <input type="checkbox" {...register("open_only")} />
          Open now
        </label>
        <label>
          <input type="checkbox" {...register("light")} />
          Lighter food
        </label>
      </div>
      <details open={Object.keys(errors).length > 0 ? true : undefined}>
        <summary>
          <SlidersHorizontal size={17} aria-hidden="true" />
          More filters
        </summary>
        <div className="fields advanced-filters">
          <label>
            Dish name
            <input type="search" maxLength={120} {...register("dish_query")} />
          </label>
          <label>
            Delivery within (minutes)
            <input type="number" min={1} step={1} {...register("max_eta")} />
            {errors.max_eta && (
              <small role="alert">{errors.max_eta.message}</small>
            )}
          </label>
          <label>
            Minimum rating (0–5)
            <input
              type="number"
              min={0}
              max={5}
              step="0.1"
              {...register("min_rating")}
            />
            {errors.min_rating && (
              <small role="alert">{errors.min_rating.message}</small>
            )}
          </label>
          <label>
            Minimum spice (0–5)
            <input
              type="number"
              min={0}
              max={5}
              step={1}
              {...register("min_spice")}
            />
            {errors.min_spice && (
              <small role="alert">{errors.min_spice.message}</small>
            )}
          </label>
          <label>
            Maximum spice (0–5)
            <input
              type="number"
              min={0}
              max={5}
              step={1}
              {...register("max_spice")}
            />
            {errors.max_spice && (
              <small role="alert">{errors.max_spice.message}</small>
            )}
          </label>
        </div>
      </details>
      <div className="actions">
        <p className="hint">
          Dish prices exclude delivery and taxes. Your saved diet, allergies and
          order limits still apply.
        </p>
        <Button type="submit" variant="plain">
          Apply filters
        </Button>
        <Button
          type="button"
          variant="plain"
          onClick={() => {
            reset({ ...defaults });
            apply({ ...defaults });
          }}
        >
          Reset filters
        </Button>
      </div>
    </form>
  );
}
function Restaurants() {
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const user = useAccount((s) => s.profile)!;
  const meta = useQuery(catalog);
  const results = useInfiniteQuery({
    queryKey: ["restaurants", user.id, user.profile_version, filters],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) =>
      getRestaurants(filters, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
  });
  const pages = results.data?.pages;
  const first = pages?.[0];
  const rows = [
    ...new Map(
      pages
        ?.flatMap((page) => page.restaurants)
        .map((row) => [row.restaurant.id, row]),
    ).values(),
  ];
  const apply = (value: Filters) => {
    setParams(filterParams(value));
  };
  return (
    <section className="page discovery">
      <div className="discovery-heading">
        <div>
          <p className="eyebrow">Something delicious awaits</p>
          <h1>Explore restaurants</h1>
        </div>
        <DeliveryNote />
      </div>
      <p className="muted">
        Find your next favourite meal, made for your kind of craving.
      </p>
      <FiltersForm
        key={params.toString()}
        value={filters}
        apply={apply}
        cuisines={meta.data?.cuisines ?? []}
      />
      {meta.isError && (
        <p role="alert">
          Cuisine choices couldn’t load.{" "}
          <Button variant="plain" onClick={() => meta.refetch()}>
            Retry cuisine choices
          </Button>
        </p>
      )}
      {results.isPending && (
        <p role="status" className="browse-status">
          Finding food for you…
        </p>
      )}
      {results.isError && !results.isFetchNextPageError && (
        <div className="browse-status" role="alert">
          <p>{message(results.error)}</p>
          <Button onClick={() => results.refetch()}>Try again</Button>
        </div>
      )}
      {first && (
        <>
          <AllergyNote items={first.unverifiable_allergies} />
          {first.assumptions.length > 0 && (
            <div className="hint browse-notes">
              {first.assumptions.map((note) => (
                <p key={note}>
                  {note.includes("centroid")
                    ? "Delivery times are approximate for your city. Add your exact location in your profile for a closer estimate."
                    : note}
                </p>
              ))}
            </div>
          )}
          {rows.length === 0 ? (
            <div className="empty-food surface">
              <h2>No matches this time</h2>
              <p>
                Try another dish or change your search filters. Your saved
                dietary preferences remain in place.
              </p>
              {first.budget_hint && <p>{first.budget_hint}</p>}
              <div className="suggestions">
                {first.blocked_by.map((blocker) => {
                  const choice = suggestedFilter(blocker);
                  return (
                    <Button
                      variant="plain"
                      key={choice.key}
                      onClick={() =>
                        apply({ ...filters, [choice.key]: choice.value })
                      }
                    >
                      {choice.label}
                    </Button>
                  );
                })}
              </div>
              <Button variant="plain" onClick={() => apply({ ...defaults })}>
                Clear search filters
              </Button>
              <Link className="account-link" to="/profile">
                Review food preferences
              </Link>
            </div>
          ) : (
            <>
              <p className="result-count" role="status">
                {rows.length} restaurant{rows.length === 1 ? "" : "s"}
                {results.hasNextPage ? " shown" : " found"}
              </p>
              <div className="restaurant-grid">
                {rows.map(
                  ({ restaurant: r, matching_dishes: dishes, open_now }) => (
                    <article className="restaurant-card surface" key={r.id}>
                      <Link
                        to={`/explore/${r.id}?${params}`}
                        aria-label={"View menu at " + r.name}
                      >
                        <CuisineImage cuisine={r.cuisine} restaurantId={r.id} />
                        <div className="restaurant-body">
                          <div className="card-title">
                            <h2>{r.name}</h2>
                            <span className="rating">
                              <Star size={15} aria-hidden="true" />
                              {r.rating.toFixed(1)}
                              <span className="sr-only"> out of 5</span>
                            </span>
                          </div>
                          <p>
                            {r.cuisine} · {r.city}
                          </p>
                          <div className="restaurant-facts">
                            <span
                              className={
                                open_now ? "open-label" : "closed-label"
                              }
                            >
                              {open_now ? "Open now" : "Closed"}
                            </span>
                            {dishes.length > 0 && (
                              <span>
                                <Clock3 size={15} aria-hidden="true" />
                                From{" "}
                                {Math.min(
                                  ...dishes.map((d) => d.eta_minutes),
                                )}{" "}
                                min
                              </span>
                            )}
                          </div>
                          {dishes.length > 0 && (
                            <p className="matching-dishes">
                              {dishes.map((d) => d.dish.name).join(" · ")}
                            </p>
                          )}
                          <div className="card-bottom">
                            <span>
                              {dishes.length > 0
                                ? "Shown dishes from " +
                                  money(
                                    Math.min(
                                      ...dishes.map((d) => d.dish.price),
                                    ),
                                  )
                                : "View opening hours"}
                            </span>
                            <ArrowUpRight size={19} aria-hidden="true" />
                          </div>
                        </div>
                      </Link>
                    </article>
                  ),
                )}
              </div>
            </>
          )}
        </>
      )}
      {results.isFetchNextPageError && (
        <p role="alert">
          {message(results.error)}{" "}
          <Button variant="plain" onClick={() => results.refetch()}>
            Restart search
          </Button>
        </p>
      )}
      {results.hasNextPage && (
        <div className="load-more">
          <Button
            disabled={results.isFetching}
            onClick={() => results.fetchNextPage()}
          >
            {results.isFetchingNextPage
              ? "Finding more…"
              : "Show more restaurants"}
          </Button>
        </div>
      )}
    </section>
  );
}
function GuestCuisines() {
  const { data, isPending, isError, refetch } = useQuery(catalog);
  const [params] = useSearchParams();
  return (
    <section className="page discovery">
      <h1>What’s your craving?</h1>
      <p className="muted">
        Pick a cuisine, then log in to find food that fits your preferences.
      </p>
      <Button asChild>
        <Link to="/login" state={{ next: "/explore?" + params }}>
          Log in to explore
        </Link>
      </Button>
      {isPending && <p role="status">Finding cuisines…</p>}
      {isError && (
        <p role="alert">
          We couldn’t load the cuisines.{" "}
          <Button onClick={() => refetch()}>Try again</Button>
        </p>
      )}
      <div className="gallery guest-cuisines">
        {data?.cuisines.map((c) => (
          <Link
            className="cuisine surface"
            key={c}
            to="/login"
            state={{ next: "/explore?" + new URLSearchParams({ cuisine: c }) }}
          >
            <CuisineImage cuisine={c} />
            <span>
              {c}
              <ArrowUpRight size={19} />
            </span>
          </Link>
        ))}
      </div>
    </section>
  );
}
export default function Explore() {
  const user = useAccount((s) => s.profile);
  return user ? (
    <DiscoveryGate>
      <Restaurants />
    </DiscoveryGate>
  ) : (
    <GuestCuisines />
  );
}

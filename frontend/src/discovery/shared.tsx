import { Link, useLocation } from "react-router";
import type { ReactNode } from "react";
import { MapPin, Utensils } from "lucide-react";
import { useAccount } from "../api/session";
import { Button } from "../components/ui/button";
import { restaurantPhotos } from "./restaurant-photos";
export const money = (amount: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
const photos: Record<string, string> = {
  "North Indian": "food/indian-thali-spread",
  Chinese: "posters/dumpling-basket",
  Desserts: "food/apple-pie",
  Healthy: "food/paneer-rice-bowl",
  "Street Food": "food/burger-assembly-orange",
  Biryani: "food/biryani",
  "South Indian": "food/masala-dosa",
  Seafood: "food/fish-curry",
};
export function CuisineImage({
  cuisine,
  restaurantId,
}: {
  cuisine: string;
  restaurantId?: string;
}) {
  const restaurantPhoto = restaurantId && restaurantPhotos[restaurantId];
  const photo = restaurantPhoto || photos[cuisine];
  const extension = restaurantPhoto?.startsWith("food/restaurants/")
    ? ".png"
    : ".webp";
  return (
    <div className="restaurant-photo">
      {photo ? (
        <img
          src={"/assets/" + photo + extension}
          alt=""
          loading="lazy"
          decoding="async"
        />
      ) : (
        <Utensils aria-hidden="true" size={48} />
      )}
      <small>Cuisine illustration</small>
    </div>
  );
}
export function AllergyNote({ items }: { items: string[] }) {
  return (
    items.length > 0 && (
      <p className="food-warning" role="note">
        We don’t have ingredient details for: {items.join(", ")}. These dishes
        haven’t been verified for those allergies.
      </p>
    )
  );
}
export function DiscoveryGate({ children }: { children: ReactNode }) {
  const user = useAccount((s) => s.profile);
  const { pathname, search } = useLocation();
  if (!user || !user.city || !user.diet)
    return (
      <section className="page">
        <h1>Food that fits you</h1>
        <p className="muted">
          {user
            ? "Choose your city and dietary preferences to find food near you."
            : "Log in to explore restaurants that match your food preferences."}
        </p>
        <Button asChild>
          <Link
            to={user ? "/profile" : "/login"}
            state={{ next: pathname + search }}
          >
            {user ? "Set up your profile" : "Log in to explore"}
          </Link>
        </Button>
      </section>
    );
  return children;
}
export function DeliveryNote() {
  const user = useAccount((s) => s.profile);
  return (
    <div className="discovery-location">
      <MapPin size={18} aria-hidden="true" />
      <span>{user?.city}</span>
      <Link className="account-link" to="/profile">
        Change
      </Link>
    </div>
  );
}

import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ShoppingBag } from "lucide-react";
import { cartOptions } from "../api/commerce";
import { useAccount } from "../api/session";
export function CartLink() {
  const user = useAccount((s) => s.profile);
  const cart = useQuery(cartOptions(user));
  if (!user) return null;
  const count = cart.data?.items.reduce(
    (total, item) => total + item.quantity,
    0,
  );
  return (
    <Link
      to="/cart"
      className="cart-link"
      aria-label={count ? "Cart, " + count + " portions" : "Your cart"}
    >
      <ShoppingBag size={20} aria-hidden="true" />
      <span>Cart{count ? " (" + count + ")" : ""}</span>
    </Link>
  );
}

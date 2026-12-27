import { lazy, Suspense, useEffect } from "react";
import {
  Link,
  NavLink,
  Route,
  Routes,
  useNavigate,
  useLocation,
} from "react-router";
import {
  ArrowRight,
  ReceiptText,
  UsersRound,
  Compass,
  SlidersHorizontal,
  Sparkles,
  UserRound,
} from "lucide-react";
import { ProfileGate } from "./account/gate";
import { useAccount } from "./api/session";
import { CartLink } from "./cart/link";
import * as m from "motion/react-m";
import { Button } from "./components/ui/button";
import { useMeal } from "./meal";
import { GenieMascot } from "./components/genie-mascot";

const Chat = lazy(() => import("./chat/genie"));
const Landing = lazy(() => import("./landing/landing"));
const ApprovalNotice = lazy(() => import("./assistants/notice"));
const Explore = lazy(() => import("./explore"));
const MenuPage = lazy(() => import("./discovery/menu"));
const PreferencesPage = lazy(() => import("./preferences"));
const AccessPage = lazy(() => import("./account/access"));
const ProfilePage = lazy(() => import("./account/profile"));
const CartPage = lazy(() => import("./cart/checkout"));
const Assistants = lazy(() => import("./assistants/connections"));
const Approvals = lazy(() => import("./assistants/approvals"));
const Consent = lazy(() => import("./assistants/consent"));
const Groups = lazy(() => import("./groups/groups"));
const Orders = lazy(() => import("./orders/history"));
const OrderReceiptPage = lazy(() => import("./orders/tracking"));

function Navigation() {
  const account = useAccount();
  return (
    <header>
      <Link className="brand" to="/" aria-label="Twiggy Genie home">
        <span>
          <GenieMascot />
        </span>
        Twiggy Genie
      </Link>
      <nav aria-label="Main">
        <NavLink to="/genie" end>
          <Sparkles />
          Genie
        </NavLink>
        <NavLink to="/explore">
          <Compass />
          Explore
        </NavLink>
        {account.profile && (
          <NavLink to="/orders">
            <ReceiptText />
            Orders
          </NavLink>
        )}
        <NavLink to="/groups">
          <UsersRound />
          Groups
        </NavLink>
        <NavLink to="/preferences">
          <SlidersHorizontal />
          Preferences
        </NavLink>
        <NavLink to={account.profile ? "/profile" : "/login"}>
          <UserRound />
          {account.profile ? "Profile" : "Log in"}
        </NavLink>
      </nav>
      <Link className="dashboard-genie" to="/genie">
        <GenieMascot />
        <strong>A little magic for your next meal.</strong>
        <span>Ask Genie →</span>
      </Link>
      <CartLink />
    </header>
  );
}

function Genie() {
  const navigate = useNavigate();
  const { craving, preferences, setCraving } = useMeal();
  const user = useAccount((s) => s.profile);
  if (user?.city && user.diet) return <Chat key={user.id} />;
  const hasPreferences = Object.values(preferences).some(
    (value) => value.length > 0,
  );
  return (
    <section className="hero">
      <m.div
        className="intro"
        initial={{ opacity: 1, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.25 }}
      >
        <h1>
          What are you <em>craving?</em>
        </h1>
        <p>Your cravings. Your words. Your order.</p>
        <form
          onSubmit={(event) => {
            event.preventDefault();
            navigate(user ? "/profile" : "/login", {
              state: { next: "/genie" },
            });
          }}
          className="composer"
        >
          <label htmlFor="craving">Tell Genie what you feel like eating</label>
          <textarea
            id="craving"
            rows={3}
            maxLength={1500}
            value={craving}
            onChange={(event) => setCraving(event.target.value)}
            placeholder="Something spicy for two, under ₹500…"
          />
          <div className="actions">
            <Button asChild variant="plain" className="preference">
              <Link to="/preferences">
                <SlidersHorizontal size={17} />
                {hasPreferences ? "Edit preferences" : "Preferences"}
              </Link>
            </Button>
            <Button type="submit">
              {user ? "Set up profile" : "Log in to ask Genie"}{" "}
              <ArrowRight size={18} />
            </Button>
          </div>
        </form>
        <Button className="discover" asChild variant="plain">
          <Link to="/explore">
            <Compass size={20} />
            Explore cuisines <ArrowRight size={17} />
          </Link>
        </Button>
      </m.div>
      <div className="food">
        <img
          src="/assets/food/paneer-rice-bowl.webp"
          alt="Golden paneer on rice with fresh coriander"
          fetchPriority="high"
        />
        <span aria-hidden="true">
          <Sparkles size={38} />
        </span>
      </div>
    </section>
  );
}
export function App() {
  const { pathname } = useLocation();
  useEffect(() => {
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
  }, [pathname]);
  if (pathname === "/")
    return (
      <Suspense
        fallback={
          <p className="account-status" role="status">
            Getting things ready…
          </p>
        }
      >
        <Landing />
      </Suspense>
    );
  return (
    <div className="shell dashboard-shell">
      <a className="skip" href="#content">
        Skip to content
      </a>
      <Navigation />
      <Suspense fallback={null}>
        <ApprovalNotice />
      </Suspense>
      <main id="content">
        <Suspense fallback={<p role="status">Loading…</p>}>
          <Routes>
            <Route path="/genie" element={<Genie />} />
            <Route path="/explore" element={<Explore />} />
            <Route path="/explore/:restaurantId" element={<MenuPage />} />
            <Route path="/cart" element={<CartPage />} />
            <Route
              path="/assistants"
              element={
                <ProfileGate>
                  <Assistants />
                </ProfileGate>
              }
            />
            <Route
              path="/approvals"
              element={
                <ProfileGate>
                  <Approvals />
                </ProfileGate>
              }
            />
            <Route path="/oauth/consent" element={<Consent />} />
            <Route path="/consent" element={<Consent />} />
            <Route path="/groups" element={<Groups />} />
            <Route path="/groups/:groupId" element={<Groups />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/orders/:orderId" element={<OrderReceiptPage />} />
            <Route path="/preferences" element={<PreferencesPage />} />
            <Route path="/login" element={<AccessPage key="login" />} />
            <Route
              path="/signup"
              element={<AccessPage key="signup" signup />}
            />
            <Route
              path="/profile"
              element={
                <ProfileGate>
                  <ProfilePage />
                </ProfileGate>
              }
            />
            <Route
              path="*"
              element={
                <section className="page">
                  <h1>Page unavailable</h1>
                  <Button asChild>
                    <Link to="/genie">Back to Genie</Link>
                  </Button>
                </section>
              }
            />
          </Routes>
        </Suspense>
      </main>
    </div>
  );
}

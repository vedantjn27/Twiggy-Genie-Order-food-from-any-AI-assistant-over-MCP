import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { useReducedMotion } from "motion/react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { SplitText } from "gsap/SplitText";
import { useGSAP } from "@gsap/react";
import Lenis from "lenis";
import {
  ArrowDown,
  ArrowRight,
  ArrowUpRight,
  Check,
  ChefHat,
  Heart,
  MessageCircle,
  Pause,
  Play,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  UsersRound,
} from "lucide-react";
import { catalog } from "../api/catalog";
import { useAccount } from "../api/session";
import { useMeal } from "../meal";
import { Button } from "../components/ui/button";
import { CuisineImage } from "../discovery/shared";
import { ScrollFilm } from "./film";
import "lenis/dist/lenis.css";
import "./landing.css";
import { GenieMascot } from "../components/genie-mascot";

gsap.registerPlugin(useGSAP, ScrollTrigger, SplitText);

function Cuisines() {
  const { data, isPending, isError, refetch } = useQuery(catalog);
  const rail = useRef<HTMLDivElement>(null);
  return (
    <section
      className="tg-section tg-discover"
      id="discover"
      aria-labelledby="discover-title"
    >
      <div className="tg-heading-row">
        <div>
          <p className="tg-kicker">Follow your appetite</p>
          <h2 id="discover-title">
            A world of <em>“yes, please.”</em>
          </h2>
        </div>
        <Link className="tg-text-link" to="/explore">
          Explore restaurants <ArrowUpRight />
        </Link>
      </div>
      <p className="tg-description">
        Pick a cuisine. Find a new favourite. Leave the searching to Genie.
      </p>
      {isPending && <p role="status">Finding your next craving…</p>}
      {isError && (
        <div role="alert">
          <p>We couldn’t load the cuisines just now.</p>
          <Button variant="plain" onClick={() => refetch()}>
            Try again
          </Button>
        </div>
      )}
      {data && !data.cuisines.length && (
        <p>
          There are no cuisines to explore right now. Please check back soon.
        </p>
      )}
      <div
        className="tg-cuisines"
        ref={rail}
        id="cuisine-rail"
        aria-label="Cuisines"
      >
        {data?.cuisines.map((cuisine) => (
          <Link
            key={cuisine}
            to={"/explore?" + new URLSearchParams({ cuisine })}
            className="tg-cuisine"
          >
            <CuisineImage cuisine={cuisine} />
            <span>
              {cuisine}
              <ArrowUpRight aria-hidden="true" />
            </span>
          </Link>
        ))}
      </div>
      {!!data?.cuisines.length && (
        <div className="tg-rail-controls">
          <span>Something for every kind of hungry.</span>
          <div>
            <button
              aria-label="Previous cuisines"
              aria-controls="cuisine-rail"
              onClick={() => {
                const el = rail.current;
                if (el)
                  el.scrollBy({
                    left: -el.clientWidth * 0.8,
                    behavior: "instant",
                  });
              }}
            >
              <ArrowRight className="tg-back" />
            </button>
            <button
              aria-label="Next cuisines"
              aria-controls="cuisine-rail"
              onClick={() => {
                const el = rail.current;
                if (el)
                  el.scrollBy({
                    left: el.clientWidth * 0.8,
                    behavior: "instant",
                  });
              }}
            >
              <ArrowRight />
            </button>
          </div>
        </div>
      )}
    </section>
  );
}

const foodScenes = [
  {
    clip: "seoul-rice",
    poster: "rice-bowl",
    label: "Comfort in a bowl",
    copy: "For the days that call for something warm, familiar and all yours.",
  },
  {
    clip: "seoul-dumplings",
    poster: "dumpling-basket",
    label: "Little bites. Big mood.",
    copy: "A little discovery can turn an ordinary meal into your next favourite.",
  },
  {
    clip: "seoul-chicken",
    poster: "chicken-pan",
    label: "Bring on the flavour",
    copy: "Tell Genie how you like it. Find the food that fits your appetite.",
  },
] as const;

function FoodShowcase({ enabled }: { enabled: boolean }) {
  const [selected, setSelected] = useState(0);
  const scene = foodScenes[selected]!;
  return (
    <section className="tg-showcase tg-track" aria-labelledby="showcase-title">
      <div className="tg-sticky">
        <div className="tg-showcase-copy">
          <p className="tg-kicker">Good food. Your kind of mood.</p>
          <h2 id="showcase-title">{scene.label}</h2>
          <p>{scene.copy}</p>
          <div
            className="tg-food-switch"
            role="group"
            aria-label="Food inspiration"
          >
            {foodScenes.map((food, index) => (
              <button
                key={food.clip}
                aria-pressed={selected === index}
                onClick={() => setSelected(index)}
              >
                {["Comfort", "Discovery", "Flavour"][index]}
              </button>
            ))}
          </div>
          <Link className="tg-text-link" to="/genie">
            Find my next meal <ArrowUpRight />
          </Link>
        </div>
        <div className="tg-showcase-media">
          <ScrollFilm
            key={scene.clip}
            {...scene}
            description={scene.label + ", an illustrative food scene"}
            enabled={enabled}
          />
          <small>Food inspiration</small>
        </div>
      </div>
    </section>
  );
}

export default function Landing() {
  const root = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const [paused, setPaused] = useState(() => {
    const connection = (
      navigator as Navigator & { connection?: { saveData?: boolean } }
    ).connection;
    return connection?.saveData ?? false;
  });
  const enabled = reduced === false && !paused;
  const profile = useAccount((s) => s.profile);
  const { craving, setCraving } = useMeal();
  const navigate = useNavigate();
  useEffect(() => {
    if (!enabled || !root.current || !("ResizeObserver" in window)) return;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => ScrollTrigger.refresh());
    });
    observer.observe(root.current);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [enabled]);
  useEffect(() => {
    const title = document.title;
    document.title = "Twiggy Genie — Your cravings. Your words. Your order.";
    return () => {
      document.title = title;
    };
  }, []);
  useEffect(() => {
    if (!enabled || !matchMedia("(pointer: fine)").matches) return;
    const lenis = new Lenis({
      autoRaf: true,
      smoothWheel: true,
      anchors: true,
      duration: 0.85,
    });
    lenis.on("scroll", ScrollTrigger.update);
    const visibility = () => {
      if (document.hidden) lenis.stop();
      else lenis.start();
    };
    document.addEventListener("visibilitychange", visibility);
    visibility();
    return () => {
      document.removeEventListener("visibilitychange", visibility);
      lenis.destroy();
    };
  }, [enabled]);
  useGSAP(
    () => {
      if (!enabled) return;
      const heading = root.current!.querySelector("h1")!;
      const split = SplitText.create(heading, {
        type: "words",
        autoSplit: true,
        onSplit: (self) =>
          gsap.from(self.words, {
            yPercent: 30,
            opacity: 0,
            stagger: 0.07,
            duration: 0.6,
            ease: "power2.out",
          }),
      });
      const hero = root.current!.querySelector(".tg-burger")!;
      const layers = root.current!.querySelector(".tg-burger-layers")!;
      const sauce = root.current!.querySelector(".tg-burger-sauce")!;
      gsap
        .timeline({
          scrollTrigger: {
            trigger: hero,
            start: "top top",
            end: "bottom bottom",
            scrub: true,
          },
        })
        .to(layers, { opacity: 1, duration: 0.08 }, 0.3)
        .to(sauce, { opacity: 1, duration: 0.08 }, 0.64)
        .to(".tg-burger-orbit", { rotation: 80, duration: 1, ease: "none" }, 0);
      gsap.utils.toArray<HTMLElement>(".tg-reveal").forEach((element) => {
        gsap.from(element, {
          y: 28,
          opacity: 0,
          duration: 0.7,
          scrollTrigger: { trigger: element, start: "top 92%", once: true },
        });
      });
      gsap.to(".tg-journey-line", {
        scaleX: 1,
        ease: "none",
        scrollTrigger: {
          trigger: ".tg-journey",
          start: "top 75%",
          end: "bottom 65%",
          scrub: true,
        },
      });
      ScrollTrigger.refresh();
      return () => split.revert();
    },
    { scope: root, dependencies: [enabled], revertOnUpdate: true },
  );

  return (
    <div className="tg-landing" ref={root} data-motion={enabled}>
      <a className="skip" href="#content">
        Skip to content
      </a>
      <header className="tg-header">
        <Link className="brand" to="/" aria-label="Twiggy Genie home">
          <span>
            <GenieMascot />
          </span>
          Twiggy Genie
        </Link>
        <nav aria-label="Main">
          <a href="#discover">Explore</a>
          <a href="#meet-genie">Meet Genie</a>
          <Link to={profile ? "/profile" : "/login"}>
            {profile ? "My account" : "Log in"}
          </Link>
        </nav>
        <Link className="tg-pill tg-header-cta" to="/genie">
          Ask Genie <Sparkles size={17} aria-hidden="true" />
        </Link>
        {!reduced && (
          <button
            className="tg-motion-toggle"
            aria-label={paused ? "Enable animations" : "Pause animations"}
            aria-pressed={paused}
            onClick={() => setPaused((value) => !value)}
          >
            {paused ? <Play size={17} /> : <Pause size={17} />}
          </button>
        )}
      </header>
      <main id="content">
        <section className="tg-burger tg-track" aria-labelledby="landing-title">
          <div className="tg-sticky tg-hero-stage">
            <div className="tg-hero-copy">
              <p className="tg-kicker">
                <Sparkles size={16} /> A little magic. A lot of flavour.
              </p>
              <h1 id="landing-title">
                Your cravings.
                <br />
                Your words.
                <br />
                <em>Your order.</em>
              </h1>
              <p>
                Tell Genie what sounds good.
                <br />
                We’ll help you find your next delicious yes.
              </p>
              <div className="tg-cta-row">
                <Link className="tg-pill" to="/genie">
                  Let’s find your food <ArrowUpRight size={20} />
                </Link>
                <a className="tg-text-link" href="#discover">
                  Just browsing <ArrowDown size={17} />
                </a>
              </div>
              <span className="tg-scroll-hint">
                <ArrowDown size={15} /> Scroll for a taste
              </span>
            </div>
            <div className="tg-burger-media">
              <div className="tg-burger-orbit" aria-hidden="true" />
              <div className="tg-burger-assembly">
                <ScrollFilm
                  clip="burger-assembly"
                  poster="burger-ingredients"
                  description="Burger ingredients assembling into a meal"
                  enabled={enabled}
                  start={0}
                  end={0.32}
                  hero
                />
              </div>
              <div className="tg-burger-layers">
                <ScrollFilm
                  clip="burger-layers"
                  poster="burger-ingredients"
                  description="Layers of a burger floating apart"
                  enabled={enabled}
                  start={0.3}
                  end={0.66}
                />
              </div>
              <div className="tg-burger-sauce">
                <ScrollFilm
                  clip="burger-sauce"
                  poster="burger-plinth"
                  description="Sauce pouring over a burger"
                  enabled={enabled}
                  start={0.64}
                  end={1}
                />
              </div>
              <span className="tg-food-stamp">
                Made for
                <br />
                <em>your mood.</em>
                <Sparkles size={23} />
              </span>
            </div>
          </div>
        </section>
        <div className="tg-ribbon" aria-label="Food your way">
          <span>Your taste</span>
          <Sparkles aria-hidden="true" />
          <span>Your budget</span>
          <Sparkles aria-hidden="true" />
          <span>Your kind of meal</span>
          <Sparkles aria-hidden="true" />
        </div>

        <section className="tg-pour tg-track" aria-labelledby="pour-title">
          <div className="tg-sticky">
            <div className="tg-pour-copy">
              <p className="tg-kicker">Follow the flavour</p>
              <h2 id="pour-title">
                Some cravings
                <br />
                just <em>flow.</em>
              </h2>
              <p>
                A little comfort. A little adventure.
                <br />A whole lot of “that’s the one.”
              </p>
              <Link className="tg-text-link" to="/preferences">
                Make it your kind of meal <ArrowUpRight />
              </Link>
            </div>
            <ScrollFilm
              clip="pasta-pour"
              poster="pasta-sauce"
              description="Sauce pours through a spiral of pasta into a bowl"
              enabled={enabled}
            />
          </div>
        </section>
        <section
          className="tg-boxes-section tg-track"
          aria-labelledby="pasta-title"
        >
          <div className="tg-sticky">
            <div className="tg-boxes-heading">
              <p className="tg-kicker">A little food daydream</p>
              <h2 id="pasta-title">
                Twirl. Twist. <em>Tuck in.</em>
              </h2>
              <p>Scroll to open up a little inspiration.</p>
            </div>
            <div className="tg-boxes">
              {["spaghetti", "rigatoni", "fusilli"].map((pasta, index) => (
                <div className="tg-box" key={pasta}>
                  <ScrollFilm
                    clip={pasta + "-box"}
                    poster={pasta + "-box"}
                    description={pasta + " rises from its unbranded pasta box"}
                    enabled={enabled}
                    start={index * 0.1}
                    end={0.8 + index * 0.1}
                  />
                  <span>{pasta}</span>
                </div>
              ))}
            </div>
            <p className="tg-caption">
              A feast for the imagination. Explore today’s available cuisines
              below.
            </p>
          </div>
        </section>
        <Cuisines />
        <FoodShowcase enabled={enabled} />
        <section
          className="tg-orchard tg-track"
          aria-labelledby="orchard-title"
        >
          <div className="tg-sticky">
            <div className="tg-orchard-copy tg-reveal">
              <p className="tg-kicker">Room for a little joy</p>
              <h2 id="orchard-title">
                Sweet endings.
                <br />
                <em>Happy beginnings.</em>
              </h2>
              <p>
                Whether it’s a familiar favourite or a new little indulgence,
                start with what you’re craving.
              </p>
              <Link className="tg-pill" to="/genie">
                Tell Genie what you fancy <ArrowUpRight />
              </Link>
            </div>
            <ScrollFilm
              clip="orchard-pie"
              poster="orchard-apples"
              description="Apples turn into a golden baked pie"
              enabled={enabled}
            />
          </div>
        </section>

        <section
          className="tg-section tg-meet"
          id="meet-genie"
          aria-labelledby="meet-title"
        >
          <div className="tg-reveal">
            <p className="tg-kicker">Meet your food person</p>
            <h2 id="meet-title">
              Less searching.
              <br />
              <em>More savouring.</em>
            </h2>
            <p className="tg-description">
              Type it. Say it. Change your mind. Genie helps you find a meal
              that feels right.
            </p>
            <ol className="tg-how">
              <li>
                <span>01</span>
                <div>
                  <h3>Tell us your craving</h3>
                  <p>Your mood, your budget, your food preferences.</p>
                </div>
              </li>
              <li>
                <span>02</span>
                <div>
                  <h3>Find your delicious match</h3>
                  <p>Explore suggestions and adjust them together.</p>
                </div>
              </li>
              <li>
                <span>03</span>
                <div>
                  <h3>Make the final call</h3>
                  <p>Review your items and total before you confirm.</p>
                </div>
              </li>
            </ol>
          </div>
          <div className="tg-ask-card tg-reveal">
            <span className="tg-genie-mark" aria-hidden="true">
              <ChefHat />
              <Sparkles />
            </span>
            <h3>Hey, hungry human.</h3>
            <p>What sounds good today?</p>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                if (craving.trim()) navigate("/genie");
              }}
            >
              <label htmlFor="landing-craving">
                Tell Genie what you feel like eating
              </label>
              <textarea
                id="landing-craving"
                value={craving}
                onChange={(event) => setCraving(event.target.value)}
                rows={3}
                maxLength={1500}
                required
                placeholder="Tell me what you’re craving…"
              />
              <button
                className="tg-pill"
                type="submit"
                disabled={!craving.trim()}
              >
                Ask Genie <ArrowRight size={19} />
              </button>
            </form>
            <p className="tg-assurance">
              <ShieldCheck size={17} /> You always review before ordering.
            </p>
          </div>
        </section>
        <section
          className="tg-section tg-journey"
          aria-labelledby="journey-title"
        >
          <p className="tg-kicker">One craving. A little journey.</p>
          <h2 id="journey-title">
            From “I’m hungry”
            <br />
            <em>to “that hit the spot.”</em>
          </h2>
          <div className="tg-journey-path">
            <span className="tg-journey-line" aria-hidden="true" />
            <ol>
              <li>
                <MessageCircle />
                <h3>Ask</h3>
                <p>Start with your own words.</p>
              </li>
              <li>
                <ShoppingBag />
                <h3>Choose</h3>
                <p>Build a meal you’ll love.</p>
              </li>
              <li>
                <Check />
                <h3>Confirm</h3>
                <p>Check every detail.</p>
              </li>
              <li>
                <Heart />
                <h3>Follow along</h3>
                <p>See your order’s progress.</p>
              </li>
            </ol>
          </div>
          <p className="tg-caption">
            Orders and delivery progress are simulated. No real food is
            dispatched.
          </p>
          <Link className="tg-text-link" to="/orders">
            View my orders <ArrowUpRight />
          </Link>
        </section>
        <section className="tg-section tg-together">
          <div className="tg-reveal">
            <UsersRound size={34} />
            <h2>
              Good food.
              <br />
              <em>Better together.</em>
            </h2>
            <p>
              Everyone picks what they love. Bring your people together for one
              shared order.
            </p>
            <Link className="tg-text-link" to="/groups">
              Start a group order <ArrowUpRight />
            </Link>
          </div>
          <div className="tg-reveal">
            <Sparkles size={34} />
            <h2>
              Your assistant.
              <br />
              <em>Meet your appetite.</em>
            </h2>
            <p>
              Connect a compatible AI assistant to Twiggy Genie. Keep your food
              preferences and order approvals in your hands.
            </p>
            <Link className="tg-text-link" to="/assistants">
              Connect my assistant <ArrowUpRight />
            </Link>
          </div>
        </section>
        <section className="tg-finale">
          <p className="tg-kicker">Go on. Follow that craving.</p>
          <h2>
            Hungry for
            <br />
            <em>something good?</em>
          </h2>
          <Link className="tg-pill" to="/genie">
            Start with Genie <ArrowUpRight />
          </Link>
          <span aria-hidden="true" className="tg-finale-star">
            ✳
          </span>
        </section>
      </main>
      <footer className="tg-footer">
        <Link className="brand" to="/">
          Twiggy Genie
        </Link>
        <p>Your cravings. Your words. Your order.</p>
        <div>
          <Link to="/explore">Explore</Link>
          <Link to="/profile">My preferences</Link>
          <a href="#content">Back to top ↑</a>
        </div>
        {!reduced && (
          <button
            aria-pressed={paused}
            onClick={() => setPaused((value) => !value)}
          >
            {paused ? <Play size={15} /> : <Pause size={15} />}
            {paused ? "Enable animations" : "Pause animations"}
          </button>
        )}
      </footer>
    </div>
  );
}

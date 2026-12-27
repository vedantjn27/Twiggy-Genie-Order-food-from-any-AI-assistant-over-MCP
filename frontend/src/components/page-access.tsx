import { useEffect } from "react";
import { useLocation } from "react-router";
export function PageAccess() {
  const { pathname } = useLocation();
  useEffect(() => {
    let finished = false;
    const focusContent = () => {
      if (finished) return;
      const main = document.getElementById("content");
      const heading = main?.querySelector("h1");
      if (!main || !heading) return;
      finished = true;
      document.title = heading.textContent?.trim() + " · Twiggy Genie";
      if (
        document.activeElement === document.body ||
        document.activeElement?.closest("header, nav")
      ) {
        main.tabIndex = -1;
        main.focus({ preventScroll: true });
      }
      observer.disconnect();
    };
    const observer = new MutationObserver(focusContent);
    observer.observe(document.body, { childList: true, subtree: true });
    focusContent();
    return () => observer.disconnect();
  }, [pathname]);
  return null;
}

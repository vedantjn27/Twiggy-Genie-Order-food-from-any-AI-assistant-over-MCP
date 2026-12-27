import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LazyMotion, MotionConfig } from "motion/react";
import { Toaster } from "sonner";
import { App } from "./app";
import { PageBoundary } from "./components/page-boundary";
import { PageAccess } from "./components/page-access";
import { AccountStatus } from "./account/gate";
import "./styles.css";
import "./cart/cart.css";
import "./refinements.css";
import "./dashboard.css";
const loadMotion = () => import("./motion-features").then((m) => m.default);
const client = new QueryClient({ defaultOptions: { queries: { retry: 1 } } });
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <BrowserRouter>
        <MotionConfig reducedMotion="user">
          <LazyMotion features={loadMotion} strict>
            <PageBoundary>
              <PageAccess />
              <AccountStatus>
                <App />
              </AccountStatus>
            </PageBoundary>
          </LazyMotion>
          <Toaster position="top-center" />
        </MotionConfig>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);

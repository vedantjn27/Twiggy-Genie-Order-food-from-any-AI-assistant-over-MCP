import { Component, type ReactNode } from "react";
import { Button } from "./ui/button";
export class PageBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    if (this.state.failed)
      return (
        <section className="account-status" role="alert">
          <h1>Let’s try that again</h1>
          <p>This page couldn’t open. Reload to try again.</p>
          <Button onClick={() => window.location.reload()}>Reload page</Button>
          <a className="account-link" href="/">
            Go to home
          </a>
        </section>
      );
    return this.props.children;
  }
}

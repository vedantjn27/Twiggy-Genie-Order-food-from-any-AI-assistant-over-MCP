import { Link } from "react-router";
import { mealRequest, type Preferences } from "../meal";
export function RequestContext({ preferences }: { preferences: Preferences }) {
  const summary = mealRequest("", preferences);
  if (!summary) return null;
  return (
    <div className="request-context" role="status">
      <p>
        <strong>For this request:</strong> {summary}
      </p>
      <Link className="account-link" to="/preferences">
        Edit request preferences
      </Link>
    </div>
  );
}

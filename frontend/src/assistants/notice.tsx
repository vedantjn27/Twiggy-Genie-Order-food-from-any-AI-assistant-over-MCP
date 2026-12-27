import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router";
import { useAccount } from "../api/session";
import { approvalOptions } from "./data";
import { useRemaining } from "../cart/checkout";
import { Bell } from "lucide-react";
import "./assistants.css";
export default function ApprovalNotice() {
  const user = useAccount((s) => s.profile);
  const { pathname } = useLocation();
  const active =
    !!user?.settings?.phone_approval && !pathname.endsWith("/consent");
  const { data, isError } = useQuery(
    approvalOptions(active ? user?.id : undefined),
  );
  const remaining = useRemaining(data?.[0]?.expires_at);
  if (
    !active ||
    isError ||
    !data?.length ||
    !remaining ||
    pathname === "/approvals"
  )
    return null;
  return (
    <Link className="approval-notice" to="/approvals">
      <Bell size={18} />
      Review an order from {data[0]?.client_label}
    </Link>
  );
}

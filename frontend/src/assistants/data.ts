import { z } from "zod";
import { queryOptions } from "@tanstack/react-query";
import { accountRequest, AccountError } from "../api/session";
import { checkoutSnapshot, receiptSchema, orderSchema } from "../api/commerce";
import type { components } from "../api/schema";
type S = components["schemas"];
const id = z.string().regex(/^[a-f0-9]{32}$/);
const date = z.iso.datetime({ offset: true });
const info = z.object({
  id,
  label: z.string(),
  created_at: date,
  expires_at: date,
});
const page: z.ZodType<S["TokenPage"]> = z.object({
  items: z.array(info),
  next_cursor: id.nullable(),
});
const issued: z.ZodType<S["CreatedToken"]> = info.extend({
  token: z.string().min(1),
});
export type Connection = S["TokenInfo"];
export async function connections(cursor?: string, signal?: AbortSignal) {
  const params = new URLSearchParams();
  if (cursor) params.set("before", cursor);
  return page.parse(
    await accountRequest("tokens?" + params, "GET", undefined, signal),
  );
}
export async function createConnection(label: string) {
  return issued.parse(await accountRequest("tokens", "POST", { label }));
}
export async function disconnect(id: string) {
  await accountRequest("tokens", "DELETE", { id });
}
const approval = z
  .object({
    approval_id: id,
    client_label: z.string(),
    expires_at: date,
    requires_ack: z.boolean(),
    snapshot: checkoutSnapshot,
    receipt: receiptSchema,
    total: z.number().int().positive(),
  })
  .refine((item) => item.total === item.snapshot.totals.total);
export type Approval = S["PendingApproval"];
export const approvalOptions = (owner?: string) =>
  queryOptions({
    queryKey: ["approvals", owner],
    enabled: !!owner,
    queryFn: async ({ signal }) =>
      z
        .array(approval)
        .parse(await accountRequest("approvals", "GET", undefined, signal)),
    refetchInterval: 15000,
    retry: (count, error) =>
      !(error instanceof AccountError && error.status < 500) && count < 1,
  });
export async function decideOrder(
  item: Approval,
  allow: boolean,
  acknowledged: boolean,
  amount?: number,
) {
  const path = "approvals/" + item.approval_id;
  if (!allow) {
    await accountRequest(path + "/reject", "POST");
    return;
  }
  if (
    Date.parse(item.expires_at) <= Date.now() ||
    (item.requires_ack && amount !== item.total) ||
    (item.receipt.warnings.includes("UNVERIFIABLE_ALLERGY") && !acknowledged)
  )
    throw new Error("Review the order first");
  const payload: S["ApprovalDecision"] = {
    acknowledge_unverifiable: acknowledged,
    ...(item.requires_ack ? { acknowledged_total: amount } : {}),
  };
  return orderSchema.parse(
    await accountRequest(path + "/approve", "POST", payload),
  );
}
const consent = z.object({
  client_id: z.string().min(1),
  redirect_uri: z.url(),
  resource: z.url(),
  scope: z.literal("mcp"),
});
export type Consent = z.infer<typeof consent>;
export async function inspectConsent(requestId: string, signal?: AbortSignal) {
  const data = consent.parse(
    await accountRequest(
      "oauth/requests/" + id.parse(requestId),
      "GET",
      undefined,
      signal,
    ),
  );
  const callback = new URL(data.redirect_uri);
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(callback.hostname);
  if (
    callback.username ||
    callback.password ||
    callback.search ||
    callback.hash ||
    !(
      callback.protocol === "https:" ||
      (local && callback.protocol === "http:")
    )
  )
    throw new Error("Invalid return address");
  return data;
}
export async function decideConsent(
  requestId: string,
  request: Consent,
  allow: boolean,
) {
  const result = z.object({ redirect_uri: z.url() }).parse(
    await accountRequest("oauth/requests/" + id.parse(requestId), "POST", {
      allow,
    }),
  );
  const target = new URL(result.redirect_uri);
  const registered = new URL(request.redirect_uri);
  if (
    !["https:", "http:"].includes(target.protocol) ||
    target.protocol !== registered.protocol ||
    target.origin !== registered.origin ||
    target.pathname !== registered.pathname ||
    target.username ||
    target.password ||
    target.hash ||
    target.searchParams.getAll("code").length > 1 ||
    target.searchParams.getAll("error").length > 1 ||
    (allow
      ? target.searchParams.has("error")
      : target.searchParams.has("code")) ||
    (allow
      ? !target.searchParams.get("code")
      : target.searchParams.get("error") !== "access_denied")
  )
    throw new Error("Invalid return address");
  return target.href;
}

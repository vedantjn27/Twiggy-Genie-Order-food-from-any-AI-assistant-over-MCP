import { z } from "zod";
import { accountStream } from "../api/session";
import {
  cartSchema,
  contract,
  receiptSchema,
  reviewSchema,
  status,
} from "../api/commerce";
import type { components } from "../api/schema";

const id = z.string().regex(/^[a-f0-9]{32}$/);
const chat = z.object({
  id,
  tracked_order_id: id.nullable(),
  state: z.enum([
    "IDLE",
    "CLARIFYING",
    "BUILDING",
    "AWAITING_ALLERGY_ACK",
    "AWAITING_CONFIRMATION",
    "AWAITING_HIGH_VALUE_ACK",
    "PLACED",
  ]),
  messages: z.array(
    z.object({ role: z.enum(["user", "assistant"]), text: z.string() }),
  ),
  focus_dish_ids: z.array(z.string()),
  updated_at: z.string(),
  pending_total: z.number().nullable(),
  expires_at: z.string().nullable(),
});
export const sessionSchema: z.ZodType<components["schemas"]["ChatView"]> = chat;
export type Session = z.infer<typeof chat>;
export type Input =
  | { text: string; input_mode?: "text" | "voice" }
  | { acknowledge_unverifiable: true }
  | { acknowledged_total: number };
const choices = z
  .array(
    z.object({
      id: z.string(),
      name: z.string(),
      price: z.number().positive(),
      restaurant: z.string(),
      restaurant_id: z.string().regex(/^R\d{3}$/),
    }),
  )
  .max(3);
const order = z.object({
  order_id: id,
  status,
  eta_minutes: z.number(),
  approximate_eta: z.boolean(),
  simulated: z.literal(true),
});
const schemas = {
  options: z.object({
    items: choices,
    assumptions: z.array(z.string()),
    unverifiable_allergies: z.array(z.string()),
  }),
  clarify: z.object({ question: z.string(), options: choices }),
  tool_start: z.object({ name: z.string() }),
  tool_end: z.object({ name: z.string(), ok: z.boolean() }),
  blocked: z.object({
    rule: z.string(),
    blocked_by: z
      .array(
        z.object({
          constraint: z.string(),
          nearest_available: z.union([z.string(), z.number()]),
        }),
      )
      .optional(),
  }),
  cart_updated: cartSchema,
  constraints_updated: contract,
  allergy_warning: z.object({ receipt: receiptSchema }),
  preview: reviewSchema,
  high_value_ack: z.object({ total: z.number().int().positive() }),
  order_placed: order,
  tracking: order,
  order_status: order,
  token: z.object({ text: z.string() }),
  speech_text: z.object({ text: z.string() }),
  error: z.object({ code: z.string() }),
  done: z.object({}),
  provider: z.object({ fallback: z.boolean() }),
};
type Events = typeof schemas;
export type Event = {
  [K in keyof Events]: { name: K; data: z.infer<Events[K]>; cursor: string };
}[keyof Events];
export type Choice = z.infer<typeof choices>[number];
export type Update = z.infer<typeof order>;

export async function* events(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let buffer = "",
    name = "",
    cursor = "";
  let data: string[] = [];
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      let end = buffer.indexOf("\n");
      while (end >= 0) {
        const line = buffer.slice(0, end).replace(/\r$/, "");
        buffer = buffer.slice(end + 1);
        if (!line) {
          if (data.length && Object.hasOwn(schemas, name)) {
            const kind = name as keyof Events;
            const payload = schemas[kind].parse(JSON.parse(data.join("\n")));
            yield { name: kind, data: payload, cursor } as Event;
          }
          data = [];
          name = "";
          cursor = "";
        } else if (line.startsWith("event:")) name = line.slice(6).trim();
        else if (line.startsWith("id:")) cursor = line.slice(3).trim();
        else if (line.startsWith("data:"))
          data.push(line.slice(5).replace(/^ /, ""));
        end = buffer.indexOf("\n");
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export async function sendTurn(
  id: string,
  input: Input,
  signal: AbortSignal,
  receive: (event: Event) => void,
) {
  const body = await accountStream(
    "chat/sessions/" + id + "/messages",
    signal,
    input,
  );
  let replied = false;
  for await (const event of events(body)) {
    if (event.name === "error") throw new Error(event.data.code);
    if (event.name === "token") replied = true;
    if (event.name === "done" && replied) return;
    receive(event);
  }
  throw new Error("Interrupted reply");
}

export async function followOrders(
  id: string,
  signal: AbortSignal,
  receive: (event: Update) => void,
  kind: "chat" | "order" = "chat",
  onReconnect?: () => void,
) {
  let cursor = "",
    delay = 1000;
  while (!signal.aborted) {
    try {
      const body = await accountStream(
        (kind === "chat" ? "chat/sessions/" : "orders/") + id + "/events",
        signal,
        undefined,
        cursor,
      );
      for await (const event of events(body)) {
        if (event.name === "order_status" && !signal.aborted) {
          if (kind === "order" && event.data.order_id !== id) continue;
          cursor = event.cursor;
          receive(event.data);
          if (
            kind === "order" &&
            ["DELIVERED", "CANCELLED"].includes(event.data.status)
          )
            return;
          delay = 1000;
        }
      }
    } catch {
      if (signal.aborted) return;
    }
    if (signal.aborted) return;
    onReconnect?.();
    await new Promise<void>((resolve) => {
      const finish = () => {
        clearTimeout(timer);
        signal.removeEventListener("abort", finish);
        resolve();
      };
      const timer = setTimeout(finish, delay);
      signal.addEventListener("abort", finish, { once: true });
    });
    delay = Math.min(delay * 2, 30000);
  }
}

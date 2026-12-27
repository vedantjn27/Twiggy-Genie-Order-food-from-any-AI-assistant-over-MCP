// @vitest-environment node
import { expect, it, vi } from "vitest";
import { scheduleDecode } from "../src/landing/decode-queue";
it("limits decoding to two jobs and releases queued work on completion or cancellation", () => {
  let finishFirst = () => {};
  const first = vi.fn((done: () => void) => {
    finishFirst = done;
  });
  const second = vi.fn();
  const third = vi.fn();
  const cancelled = vi.fn();
  const stop1 = scheduleDecode(first);
  const stop2 = scheduleDecode(second);
  const stop3 = scheduleDecode(third);
  const stop4 = scheduleDecode(cancelled);
  expect(first).toHaveBeenCalledOnce();
  expect(second).toHaveBeenCalledOnce();
  expect(third).not.toHaveBeenCalled();
  stop4();
  finishFirst();
  expect(third).toHaveBeenCalledOnce();
  stop1();
  stop2();
  stop3();
  expect(cancelled).not.toHaveBeenCalled();
});

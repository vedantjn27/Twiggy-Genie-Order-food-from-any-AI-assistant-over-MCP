import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { ScrollFilm } from "../src/landing/film";

const trigger = vi.hoisted(() => ({ create: vi.fn(), kill: vi.fn() }));
vi.mock("gsap", () => ({ gsap: { registerPlugin: vi.fn() } }));
vi.mock("gsap/ScrollTrigger", () => ({
  ScrollTrigger: { create: trigger.create },
}));
let intersect: (near: boolean) => void;
let update: (progress: number) => void;
let disconnect: ReturnType<typeof vi.fn>;
beforeEach(() => {
  disconnect = vi.fn();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(callback: IntersectionObserverCallback) {
        intersect = (near) =>
          callback(
            [{ isIntersecting: near } as IntersectionObserverEntry],
            this as unknown as IntersectionObserver,
          );
      }
      observe() {}
      disconnect = disconnect;
    },
  );
  trigger.create.mockImplementation(
    (options: { onUpdate: (value: { progress: number }) => void }) => {
      update = (progress) => options.onUpdate({ progress });
      return { progress: 0, kill: trigger.kill };
    },
  );
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue({
    drawImage: vi.fn(),
  } as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLMediaElement.prototype, "load").mockImplementation(() => {});
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  trigger.create.mockReset();
  trigger.kill.mockReset();
});
it("keeps a poster when scene observation is unsupported", () => {
  vi.stubGlobal("IntersectionObserver", undefined);
  // Feature checks use property availability, as older browsers omit it.
  Reflect.deleteProperty(window, "IntersectionObserver");
  const { container } = render(
    <ScrollFilm
      clip="pasta-pour"
      poster="pasta-sauce"
      description="Sauce pours"
      enabled
    />,
  );
  expect(container.querySelector("img")?.getAttribute("src")).toBe(
    "/assets/posters/pasta-sauce.webp",
  );
  expect(container.querySelector("video")?.hasAttribute("src")).toBe(false);
  expect(trigger.create).not.toHaveBeenCalled();
});
it("falls back to native seeking, reverses, and releases media when leaving the scene", () => {
  const { container, unmount } = render(
    <section className="tg-track">
      <ScrollFilm
        clip="pasta-pour"
        poster="pasta-sauce"
        description="Sauce pours"
        enabled
      />
    </section>,
  );
  const video = container.querySelector("video")!;
  const figure = container.querySelector("figure")!;
  act(() => intersect(true));
  expect(video.getAttribute("src")).toBe("/assets/videos/pasta-pour.mp4");
  Object.defineProperties(video, {
    duration: { value: 8 },
    readyState: { value: 2 },
    seeking: { value: false },
  });
  fireEvent.loadedData(video);
  act(() => update(0.75));
  expect(video.currentTime).toBeCloseTo(5.96625);
  act(() => update(0.25));
  expect(video.currentTime).toBeCloseTo(1.98875);
  expect(figure.dataset.ready).toBe("video");
  fireEvent.error(video);
  expect(figure.dataset.ready).toBeUndefined();
  act(() => intersect(false));
  expect(video.hasAttribute("src")).toBe(false);
  unmount();
  expect(disconnect).toHaveBeenCalledOnce();
  expect(trigger.kill).toHaveBeenCalledOnce();
});

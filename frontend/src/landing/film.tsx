import { useEffect, useRef } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { clipProgress, frameIndex } from "./progress";

gsap.registerPlugin(ScrollTrigger);

export function ScrollFilm({
  clip,
  poster,
  description,
  enabled,
  start = 0,
  end = 1,
  hero = false,
}: {
  clip: string;
  poster: string;
  description: string;
  enabled: boolean;
  start?: number;
  end?: number;
  hero?: boolean;
}) {
  const root = useRef<HTMLElement>(null);
  useEffect(() => {
    const figure = root.current!;
    if (!enabled || !("IntersectionObserver" in window)) return;
    const canvas = figure.querySelector("canvas")!;
    const context = canvas.getContext("2d", { alpha: false });
    const video = figure.querySelector("video")!;
    const track = figure.closest(".tg-track")!;
    if (!context) return;
    let worker: Worker | undefined;
    let frames: Blob[] = [];
    let count = 0;
    let progress = 0;
    let shown = -1;
    let near = false;
    let disposed = false;
    let generation = 0;
    let busy = false;
    let fallback = false;
    let watchdog: ReturnType<typeof setTimeout> | undefined;
    const paint = async () => {
      if (disposed || !near || busy || fallback) return;
      const index = frameIndex(progress, count);
      const blob = frames[index];
      if (!blob || shown === index) return;
      busy = true;
      const currentGeneration = generation;
      try {
        const bitmap = await createImageBitmap(blob);
        if (
          !disposed &&
          near &&
          !fallback &&
          currentGeneration === generation
        ) {
          context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
          shown = index;
          figure.dataset.ready = "canvas";
        }
        bitmap.close();
      } catch {
        if (currentGeneration === generation) startVideoFallback();
      } finally {
        busy = false;
        if (
          !fallback &&
          currentGeneration === generation &&
          shown !== frameIndex(progress, count)
        )
          void paint();
      }
    };
    const seek = () => {
      if (
        !fallback ||
        !near ||
        video.seeking ||
        video.readyState < 1 ||
        !Number.isFinite(video.duration)
      )
        return;
      const target = progress * Math.max(0, video.duration - 0.045);
      if (Math.abs(video.currentTime - target) > 0.025)
        video.currentTime = target;
    };
    function startVideoFallback() {
      if (disposed || !near || fallback) return;
      worker?.terminate();
      clearTimeout(watchdog);
      frames = [];
      fallback = true;
      video.src = "/assets/videos/" + clip + ".mp4";
      video.load();
    }
    const loaded = () => {
      if (near && fallback && !disposed) {
        figure.dataset.ready = "video";
        seek();
      }
    };
    const failed = () => {
      delete figure.dataset.ready;
    };
    video.addEventListener("loadeddata", loaded);
    video.addEventListener("seeked", seek);
    video.addEventListener("error", failed);
    const release = () => {
      generation++;
      worker?.terminate();
      worker = undefined;
      clearTimeout(watchdog);
      frames = [];
      count = 0;
      shown = -1;
      fallback = false;
      video.pause();
      video.removeAttribute("src");
      video.load();
      delete figure.dataset.ready;
      canvas.width = 1;
      canvas.height = 1;
    };
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.some((e) => e.isIntersecting);
        if (near === visible) return;
        near = visible;
        if (!near) {
          release();
          return;
        }
        if (
          !("VideoDecoder" in window) ||
          !("OffscreenCanvas" in window) ||
          !("createImageBitmap" in window)
        ) {
          startVideoFallback();
          return;
        }
        try {
          worker = new Worker(new URL("./frames.worker.ts", import.meta.url), {
            type: "module",
          });
          watchdog = setTimeout(startVideoFallback, 15000);
          worker.onerror = startVideoFallback;
          worker.onmessage = ({
            data,
          }: MessageEvent<{
            count?: number;
            width?: number;
            height?: number;
            index?: number;
            blob?: Blob;
            failed?: boolean;
            done?: boolean;
          }>) => {
            if (disposed || !near || fallback) return;
            if (data.failed) {
              startVideoFallback();
              return;
            }
            if (data.count) {
              count = data.count;
              canvas.width = data.width!;
              canvas.height = data.height!;
            }
            if (data.blob && data.index !== undefined) {
              frames[data.index] = data.blob;
              void paint();
            }
            if (data.done) {
              clearTimeout(watchdog);
              worker?.terminate();
              worker = undefined;
            }
          };
          worker.postMessage({
            url: new URL("/assets/videos/" + clip + ".mp4", location.origin)
              .href,
            width: window.innerWidth < 700 ? 640 : 1280,
          });
        } catch {
          startVideoFallback();
        }
      },
      { rootMargin: "350px" },
    );
    observer.observe(track);
    const trigger = ScrollTrigger.create({
      trigger: track,
      start: "top top",
      end: "bottom bottom",
      onUpdate: (self) => {
        progress = clipProgress(self.progress, start, end);
        void paint();
        seek();
      },
      onRefresh: (self) => {
        progress = clipProgress(self.progress, start, end);
        void paint();
        seek();
      },
    });
    progress = clipProgress(trigger.progress, start, end);
    return () => {
      disposed = true;
      observer.disconnect();
      trigger.kill();
      video.removeEventListener("loadeddata", loaded);
      video.removeEventListener("seeked", seek);
      video.removeEventListener("error", failed);
      release();
    };
  }, [clip, enabled, start, end]);
  return (
    <figure ref={root} className="tg-film" aria-label={description} role="img">
      <img
        src={"/assets/posters/" + poster + ".webp"}
        alt=""
        loading={hero ? "eager" : "lazy"}
        decoding="async"
        fetchPriority={hero ? "high" : undefined}
      />
      <canvas aria-hidden="true" />
      <video
        muted
        playsInline
        preload="none"
        aria-hidden="true"
        tabIndex={-1}
      />
    </figure>
  );
}

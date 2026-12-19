import { useEffect, useRef } from "react";

/** Pictures from the video itself, drawn in the browser once the page is quiet. Without a video it stays plain. */
export function Filmstrip({ src, duration }: { src: string | null; duration: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const first = useRef(src); // a fresh link to the same video is no reason to draw again
  first.current ??= src;
  const has = Boolean(src);

  useEffect(() => {
    if (!has || !first.current) return;
    let gone = false;
    const video = document.createElement("video");
    video.muted = true;
    video.preload = "auto";
    video.playsInline = true;
    const happened = (event: string) => new Promise<void>((resolve, reject) => {
      const timer = setTimeout(reject, 8000);
      video.addEventListener(event, () => { clearTimeout(timer); resolve(); }, { once: true });
      video.addEventListener("error", reject, { once: true });
    });
    const draw = async () => {
      const ready = happened("loadeddata");
      video.src = first.current!;
      await ready;
      const box = canvas.current;
      if (!box) return;
      box.width = box.clientWidth * Math.min(devicePixelRatio, 2);
      box.height = box.clientHeight * Math.min(devicePixelRatio, 2);
      const cells = Math.max(4, Math.round(box.clientWidth / 84));
      for (let n = 0; n < cells && !gone; n += 1) {
        const seeked = happened("seeked");
        video.currentTime = Math.min(duration * (n + 0.5) / cells, Math.max(0, video.duration - 0.1));
        await seeked;
        const target = canvas.current;
        const pen = target?.getContext("2d");
        if (!target || !pen) return;
        const w = target.width / cells;
        const h = target.height;
        const scale = Math.max(w / video.videoWidth, h / video.videoHeight);
        const sw = w / scale;
        const sh = h / scale;
        pen.drawImage(video, (video.videoWidth - sw) / 2, (video.videoHeight - sh) / 2, sw, sh, w * n, 0, w, h);
        target.classList.add("drawn");
      }
    };
    const wait = setTimeout(() => { draw().catch(() => {}).finally(() => video.removeAttribute("src")); }, 500);
    return () => {
      gone = true;
      clearTimeout(wait);
      video.removeAttribute("src");
      video.load();
    };
  }, [has, duration]);

  return <canvas ref={canvas} className="filmstrip" aria-hidden="true" />;
}

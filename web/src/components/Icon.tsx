const paths = {
  play: "M7 4.8v14.4c0 .8.9 1.3 1.6.9l11.3-7.2a1 1 0 0 0 0-1.8L8.6 3.9c-.7-.4-1.6.1-1.6.9Z",
  pause: "M8 5v14M16 5v14",
  sound: "M4 9.5v5h3.5L12 19V5L7.500 9.500H4Zm12 -1a5 5 0 0 1 0 7m2.500-9.500a8.500 8.500 0 0 1 0 12",
  mute: "M4 9.5v5h3.5L12 19V5L7.500 9.500H4Zm12 .500 5 5m0-5-5 5",
  expand: "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",
  back: "M15 5l-7 7 7 7",
  next: "M9 5l7 7-7 7",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  check: "m5 12.500 4.500 4.500L19 7.500",
  plus: "M12 5v14M5 12h14",
  close: "M6 6l12 12M18 6 6 18",
  grip: "M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01",
  copy: "M9 9h10v11H9zM5 15V4h10",
  print: "M7 9V4h10v5M7 17H4V9h16v8h-3M7 14h10v6H7z",
  trash: "M4 7h16M9 7V4h6v3m-8 0 1 13h8l1-13",
  speed: "M12 13l4-4M4.500 18a9 9 0 1 1 15 0",
  film: "M4 5h16v14H4zM8 5v14m8-14v14M4 12h4m8 0h4",
};

export function Icon({ name, size = 18 }: { name: keyof typeof paths; size?: number }) {
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" strokeWidth={name === "grip" ? 2.6 : 1.8}
      fill={name === "play" ? "currentColor" : "none"} stroke="currentColor" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
}

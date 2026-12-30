/** Tiny sound effects made with the Web Audio API. Nothing plays until a tap. */
let ctx: AudioContext | null = null;

export function play(kind: "pop" | "ding" | "win", muted: boolean) {
  if (muted || typeof window === "undefined") return;
  const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  if (!AC) return;
  try {
    ctx = ctx || new AC();
    const t = ctx.currentTime;
    const notes: [number, number][] = kind === "ding" ? [[880, 0], [1320, 0.09]] : kind === "win" ? [[660, 0], [880, 0.1], [1320, 0.2], [1760, 0.32]] : [[520, 0]];
    for (const [f, d] of notes) {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.type = kind === "pop" ? "sine" : "triangle";
      o.frequency.setValueAtTime(f, t + d);
      if (kind === "pop") o.frequency.exponentialRampToValueAtTime(180, t + d + 0.12);
      g.gain.setValueAtTime(0.0001, t + d);
      g.gain.exponentialRampToValueAtTime(0.18, t + d + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.25);
      o.connect(g);
      g.connect(ctx.destination);
      o.start(t + d);
      o.stop(t + d + 0.3);
    }
  } catch {
    /* sound is a bonus; never break the page for it */
  }
}

export function speak(text: string) {
  if (typeof window === "undefined" || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.rate = 0.9;
  u.pitch = 1.15;
  window.speechSynthesis.speak(u);
}

export function calm(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

"use client";

const STAR = "M12 2l3 7h7l-5.5 4.5 2 7.5-6.5-4.5-6.5 4.5 2-7.5L2 9h7z";

function Star({ fill, size, style }: { fill: string; size: number; style: React.CSSProperties }) {
  return (
    <svg className="fl" style={{ position: "absolute", ...style }} width={size} height={size} viewBox="0 0 24 24">
      <path d={STAR} fill={fill} stroke="#1E1B3A" strokeWidth="1.2" strokeLinejoin="round" />
    </svg>
  );
}

function Butterfly({ cls, style, c1, c2, speed }: { cls: string; style: React.CSSProperties; c1: string; c2: string; speed: string }) {
  return (
    <svg className={cls} style={{ position: "absolute", ...style }} width="56" height="48" viewBox="0 0 56 48">
      <g className="wing" style={{ animationDuration: speed }}>
        <path d="M28 24C22 6 4 2 4 15c0 9 12 13 24 9z" fill={c1} stroke="#1E1B3A" strokeWidth="2" />
        <path d="M28 24C34 6 52 2 52 15c0 9-12 13-24 9z" fill={c1} stroke="#1E1B3A" strokeWidth="2" />
        <path d="M28 26c-8 1-17 7-14 14 3 6 12 1 14-14z" fill={c2} stroke="#1E1B3A" strokeWidth="2" />
        <path d="M28 26c8 1 17 7 14 14-3 6-12 1-14-14z" fill={c2} stroke="#1E1B3A" strokeWidth="2" />
        <circle cx="14" cy="14" r="3" fill="#FFFFFF" />
        <circle cx="42" cy="14" r="3" fill="#FFFFFF" />
      </g>
      <rect x="26" y="12" width="4" height="26" rx="2" fill="#1E1B3A" />
      <path d="M27 12l-4-8M29 12l4-8" stroke="#1E1B3A" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export function Decor() {
  return (
    <div aria-hidden="true" style={{ position: "absolute", inset: 0, pointerEvents: "none", overflow: "hidden" }}>
      <svg className="sp" style={{ position: "absolute", right: "5%", top: 24 }} width="120" height="120" viewBox="0 0 100 100">
        <circle cx="50" cy="50" r="24" fill="#FF9F43" stroke="#1E1B3A" strokeWidth="2.5" />
        <circle cx="42" cy="44" r="4" fill="#E0761F" />
        <circle cx="58" cy="58" r="6" fill="#E0761F" />
        <ellipse cx="50" cy="50" rx="46" ry="12" fill="none" stroke="#6C5CE7" strokeWidth="4" transform="rotate(-20 50 50)" />
      </svg>
      <svg className="fl" style={{ position: "absolute", left: "30%", top: 10, animationDuration: "7s" }} width="150" height="70" viewBox="0 0 150 70">
        <path d="M30 60h95a22 22 0 0 0 0-44 30 30 0 0 0-55-6 24 24 0 0 0-40 20A16 16 0 0 0 30 60z" fill="#FFFFFF" stroke="#BFD9EE" strokeWidth="3" />
      </svg>
      <Star fill="#FFC93C" size={50} style={{ left: "3%", top: 40, animationDuration: "5s" }} />
      <Star fill="#5EE6B4" size={34} style={{ left: "48%", top: 560, animationDuration: "3.5s" }} />
      <Star fill="#FF8FB1" size={44} style={{ left: "2%", top: 1180, animationDuration: "4.5s" }} />
      <Butterfly cls="b1" style={{ left: "6%", top: 300 }} c1="#FF8FB1" c2="#FFC93C" speed=".26s" />
      <Butterfly cls="b2" style={{ right: "8%", top: 220 }} c1="#7FD8FF" c2="#B8A9FF" speed=".3s" />
      <Butterfly cls="b1" style={{ left: "20%", top: 900 }} c1="#FFC93C" c2="#FF9F43" speed=".24s" />
      <Butterfly cls="b2" style={{ right: "12%", top: 1250 }} c1="#5EE6B4" c2="#FF8FB1" speed=".32s" />
      <Butterfly cls="b1" style={{ left: "40%", top: 1600 }} c1="#B8A9FF" c2="#7FD8FF" speed=".28s" />
    </div>
  );
}

const COLORS = ["#FF5C8A", "#FFC93C", "#5EE6B4", "#6C5CE7", "#FF9F43", "#4FC3F7"];

export function Confetti() {
  return (
    <div aria-hidden="true" style={{ position: "fixed", inset: 0, pointerEvents: "none", zIndex: 50, overflow: "hidden" }}>
      {Array.from({ length: 48 }, (_, k) => (
        <div key={k} className="cf" style={{
          position: "absolute", top: 0, left: `${(k * 37) % 100}%`, width: 8 + (k % 3) * 4, height: 12 + (k % 2) * 6,
          borderRadius: k % 4 === 0 ? "50%" : 3, background: COLORS[k % 6], animationDelay: `${(k % 9) * 0.06}s`,
        }} />
      ))}
    </div>
  );
}

export function Owl({ onClick, thinking }: { onClick?: () => void; thinking?: boolean }) {
  return (
    <button className="btn" onClick={onClick} aria-label="Tap Hoot the owl for a joke" style={{ border: 0, background: "none", padding: 0 }}>
      <svg className={thinking ? "think" : "fl"} aria-hidden="true" width="100" height="100" viewBox="0 0 100 100" style={{ animationDuration: thinking ? undefined : "3s" }}>
        <ellipse cx="50" cy="58" rx="34" ry="36" fill="#8E7DF2" stroke="#1E1B3A" strokeWidth="3" />
        <ellipse cx="50" cy="68" rx="20" ry="20" fill="#E5DFFF" />
        <circle cx="37" cy="44" r="12" fill="#FFFFFF" stroke="#1E1B3A" strokeWidth="2.5" />
        <circle cx="63" cy="44" r="12" fill="#FFFFFF" stroke="#1E1B3A" strokeWidth="2.5" />
        <circle cx={thinking ? 41 : 39} cy={thinking ? 41 : 45} r="5" fill="#1E1B3A" />
        <circle cx={thinking ? 65 : 61} cy={thinking ? 41 : 45} r="5" fill="#1E1B3A" />
        <path d="M46 54l4 6 4-6z" fill="#FFB020" stroke="#1E1B3A" strokeWidth="2" strokeLinejoin="round" />
        <path d="M22 28l10 8M78 28l-10 8" stroke="#1E1B3A" strokeWidth="3" strokeLinecap="round" />
        <circle cx="30" cy="58" r="4" fill="#FF8FB1" />
        <circle cx="70" cy="58" r="4" fill="#FF8FB1" />
      </svg>
    </button>
  );
}

export function StarIcon({ on }: { on: boolean }) {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
      <path d={STAR} fill={on ? "#FFC93C" : "#FFFFFF"} stroke="#1E1B3A" strokeWidth="1.4" strokeLinejoin="round" />
    </svg>
  );
}

export function StickerArt() {
  return (
    <svg className="wg" role="img" aria-label="Junior Explorer sticker" width="150" height="150" viewBox="0 0 150 150">
      <circle cx="75" cy="75" r="70" fill="#FFC93C" stroke="#1E1B3A" strokeWidth="4" />
      <circle cx="75" cy="75" r="56" fill="#FFFFFF" stroke="#1E1B3A" strokeWidth="3" strokeDasharray="6 6" />
      <path d="M75 30l11 24h26l-21 16 8 26-24-16-24 16 8-26-21-16h26z" fill="#FF5C8A" stroke="#1E1B3A" strokeWidth="3" strokeLinejoin="round" />
      <text x="75" y="118" textAnchor="middle" fontFamily="var(--font-display), sans-serif" fontWeight="700" fontSize="15" fill="#1E1B3A">JUNIOR EXPLORER</text>
    </svg>
  );
}

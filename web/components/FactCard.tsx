"use client";

import { useState } from "react";
import type { Fact } from "@/lib/api";
import { speak } from "@/lib/sound";

const CARD = [
  { bg: "#FFD6E8", num: "#C2185B" }, { bg: "#FFF1B8", num: "#A86B00" }, { bg: "#C9F5E3", num: "#0A7A55" },
  { bg: "#E5DBFF", num: "#5B45D6" }, { bg: "#FFE0CC", num: "#B34A00" }, { bg: "#D6F0FF", num: "#0B5E8E" },
];
const FACES = ["🤩", "😮", "🌟", "💡", "🎉", "🧠", "👀", "🚀", "✨", "🙌"];

export function FactCard({ fact, index, onFlip, onTell }: { fact: Fact; index: number; onFlip: () => void; onTell: () => void }) {
  const [back, setBack] = useState(false);
  const c = CARD[index % CARD.length];
  const flip = () => { setBack(!back); onFlip(); };
  return (
    <div className="pop card" style={{ position: "relative", background: c.bg, border: "3px solid #1E1B3A", borderRadius: 24, padding: "22px 20px 20px", boxShadow: "5px 5px 0 #1E1B3A", animationDelay: `${index * 0.12}s` }}>
      {index === 0 && (
        <span className="wg" style={{ position: "absolute", top: -14, right: 14, font: "700 15px var(--font-display), sans-serif", background: "#FFC93C", border: "2px solid #1E1B3A", borderRadius: 12, padding: "4px 10px" }}>WOW!</span>
      )}
      {!back ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 8, minHeight: 200 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <span aria-hidden="true" className="fl" style={{ fontSize: 52, lineHeight: 1, animationDuration: "3s" }}>{FACES[index % FACES.length]}</span>
            <span className="display" style={{ fontWeight: 700, fontSize: 30, color: c.num }}>{index + 1}</span>
          </div>
          <button onClick={flip} style={{ all: "unset", cursor: "pointer", font: "600 22px/1.25 var(--font-display), sans-serif" }}>{fact.text}</button>
          <div style={{ marginTop: "auto", display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn small-btn" onClick={() => speak(fact.text)}>🔊 Read to me</button>
            <button className="btn small-btn dark-btn" onClick={flip}>Flip it!</button>
          </div>
        </div>
      ) : (
        <div className="flip" style={{ display: "flex", flexDirection: "column", gap: 10, minHeight: 200 }}>
          {fact.comparison && (
            <div style={{ background: "#FFFFFF", border: "2px dashed #1E1B3A", borderRadius: 14, padding: "10px 12px" }}>
              <div className="display" style={{ fontWeight: 700, fontSize: 15 }}>Kid-size comparison</div>
              <div className="display" style={{ fontWeight: 600, fontSize: 17, lineHeight: 1.3 }}>{fact.comparison}</div>
            </div>
          )}
          <div style={{ fontSize: 14, fontWeight: 700, lineHeight: 1.4 }}>
            <b>How we know:</b> {fact.quote ? <>the encyclopedia says &ldquo;{fact.quote}&rdquo;</> : "it comes from the encyclopedia."}{" "}
            <a href={fact.source} target="_blank" rel="noreferrer">Read more</a>
          </div>
          <div style={{ marginTop: "auto", display: "flex", gap: 8, flexWrap: "wrap" }}>
            {fact.comparison && <button className="btn small-btn" onClick={() => speak(fact.comparison || "")}>🔊</button>}
            <button className="btn small-btn" onClick={onTell}>Tell a friend!</button>
            <button className="btn small-btn" style={{ background: "transparent" }} onClick={flip}>Flip back</button>
          </div>
        </div>
      )}
    </div>
  );
}

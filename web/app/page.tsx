"use client";

import { useEffect, useRef, useState } from "react";
import { Confetti, Decor, Owl, StarIcon, StickerArt } from "@/components/Decor";
import { FactCard } from "@/components/FactCard";
import { GrownUps } from "@/components/GrownUps";
import { api, readerId, type Fact } from "@/lib/api";
import { calm, play } from "@/lib/sound";
import { downloadSticker } from "@/lib/sticker";

const CHIPS: [string, string, string][] = [
  ["🚀 Space", "Solar System", "#BDE7FF"], ["🦖 Dinosaurs", "Dinosaurs", "#C9F5E3"], ["🐙 Ocean animals", "Octopus", "#FFD6E8"],
  ["🌋 Volcanoes", "Volcanoes", "#FFE0CC"], ["🐞 Weird bugs", "Insects", "#FFF1B8"],
];
const JOKES = [
  "Whooo is ready for wow facts? Tap me again!", "I give these facts two wings up!", "Owl always check my facts twice.",
  "Every fact here was checked against a real source. Hoo-ray!", "What do you call an owl magician? Hoo-dini!",
];
const THINKING = ["Reading the encyclopedia...", "Checking every fact is true...", "Making sure it is safe and fun...", "Almost there..."];

type Phase = "idle" | "fetching" | "checking" | "done";

export default function Home() {
  const [topic, setTopic] = useState("");
  const [shown, setShown] = useState("");
  const [facts, setFacts] = useState<Fact[]>([]);
  const [matched, setMatched] = useState<string>("");
  const [alts, setAlts] = useState<{ title: string; description: string }[]>([]);
  const [phase, setPhase] = useState<Phase>("idle");
  const [msg, setMsg] = useState("");
  const [age, setAge] = useState("9-12");
  const [flipped, setFlipped] = useState<Set<string>>(new Set());
  const [muted, setMuted] = useState(false);
  const [grown, setGrown] = useState(false);
  const [joke, setJoke] = useState(0);
  const [party, setParty] = useState(false);
  const [toast, setToast] = useState("");
  const [thinkIdx, setThinkIdx] = useState(0);
  const timers = useRef<number[]>([]);

  useEffect(() => () => timers.current.forEach(clearTimeout), []);
  useEffect(() => {
    if (phase !== "checking") return;
    const t = window.setInterval(() => setThinkIdx((i) => (i + 1) % THINKING.length), 2500);
    return () => clearInterval(t);
  }, [phase]);

  const later = (fn: () => void, ms: number) => { timers.current.push(window.setTimeout(fn, ms)); };
  const celebrate = () => { if (calm()) return; setParty(true); later(() => setParty(false), 2600); };
  const say = (t: string) => { setToast(t); later(() => setToast(""), 2800); };

  async function find(q: string, sense?: string) {
    const t = q.trim();
    if (!t) return;
    play("ding", muted);
    setPhase("fetching"); setMsg(""); setFlipped(new Set()); setShown(t);
    const reader = readerId();
    try {
      let r = (await api.fetchFacts({ topic: t, reader, age, safety: "strict", n: 5, sense })).data;
      if (r.status === "queued" || (r.status === "exhausted" && !sense)) {
        setPhase("checking");
        const run = (await api.generate(t, sense)).data;
        if (!run.resolved) { setFacts([]); setMsg(`Hoot could not find "${t}" in the encyclopedia. Try another word!`); setPhase("done"); return; }
        r = (await api.fetchFacts({ topic: t, reader, age, safety: "strict", n: 5, sense: sense || run.resolved.title })).data;
        if (!r.facts.length) {
          setFacts([]); setAlts(run.alternatives);
          setMsg(run.kept.length ? "You have already seen every checked fact we have here. Try a new topic!" : `Hoot checked ${run.stats.candidates} facts about ${run.resolved.title}, and none passed every test. Try another topic!`);
          setPhase("done"); return;
        }
      }
      setFacts(r.facts);
      setMatched(r.matched?.title || t);
      setAlts(r.alternatives || []);
      if (r.facts.length) celebrate();
      setPhase("done");
    } catch (e) {
      const m = (e as Error).message || "";
      let kid = "Oops, something went wrong. Tap Find again in a moment!";
      if (/encyclopedia unreachable/i.test(m)) kid = "Hoot could not reach the encyclopedia just now. Wait a moment and tap Find again!";
      else if (/model call failed|429|too many|rate/i.test(m)) kid = "Hoot's fact checkers are very busy right now. Wait a minute and tap Find again!";
      else if (/50[234]|timed? ?out|failed to fetch/i.test(m)) kid = "That took Hoot too long. Tap Find again and it should be quicker!";
      setFacts([]); setMsg(kid); setPhase("done");
    }
  }

  const flip = (id: string) => {
    play("pop", muted);
    if (flipped.has(id)) return;
    const next = new Set(flipped); next.add(id); setFlipped(next);
    const done = next.size === facts.length && facts.length > 0;
    later(() => play(done ? "win" : "ding", muted), 140);
    if (done) celebrate();
  };

  const allStars = facts.length > 0 && flipped.size === facts.length;
  const prettyTopic = matched.replace(/\s*\(.*?\)/, "");

  return (
    <main style={{ position: "relative", overflow: "hidden", padding: "28px 20px 56px", minHeight: "100vh" }}>
      <Decor />
      {party && <Confetti />}
      <div style={{ position: "relative", maxWidth: 1200, margin: "0 auto", display: "flex", flexDirection: "column", gap: 22 }}>
        <header style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 16, paddingTop: 12 }}>
          <Owl thinking={phase === "checking"} onClick={() => { play("pop", muted); setJoke(joke + 1); }} />
          <div key={joke} className="toast display" style={{ background: "#FFFFFF", border: "3px solid #1E1B3A", borderRadius: 18, padding: "10px 14px", fontWeight: 600, fontSize: 16, maxWidth: 260 }}>
            {phase === "checking" ? THINKING[thinkIdx] : JOKES[joke % JOKES.length]}
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, flex: "1 1 260px" }}>
            <h1 style={{ margin: 0, fontSize: "clamp(36px, 6vw, 52px)", lineHeight: 1.05, color: "#4B3BC9" }}>Wow Facts</h1>
            <p style={{ margin: 0, fontSize: 18, fontWeight: 700 }}>Amazing true facts for curious kids, and the grown-ups who love them</p>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="btn small-btn" aria-pressed={muted} onClick={() => setMuted(!muted)}>{muted ? "Sound off" : "Sound on"}</button>
            <button className="btn small-btn dark-btn" aria-expanded={grown} onClick={() => setGrown(!grown)}>{grown ? "Close grown-ups panel" : "🔒 Grown-ups and judges"}</button>
          </div>
        </header>

        <section style={{ background: "#FFFFFF", border: "3px solid #1E1B3A", borderRadius: 26, padding: 20, boxShadow: "6px 6px 0 #1E1B3A", display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end" }}>
          <form style={{ display: "contents" }} onSubmit={(e) => { e.preventDefault(); find(topic); }}>
            <label style={{ display: "flex", flexDirection: "column", gap: 6, flex: "1 1 300px" }}>
              <span className="display" style={{ fontSize: 18 }}>What do you want to learn about?</span>
              <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="octopus, volcanoes, the moon..." maxLength={80}
                style={{ font: "700 22px var(--font-body), sans-serif", padding: "14px 18px", border: "3px solid #B8A9FF", borderRadius: 18, color: "#1E1B3A" }} />
            </label>
            <button type="submit" className="btn big-btn" disabled={phase === "fetching" || phase === "checking"}>Find wow facts!</button>
          </form>
          <div style={{ flexBasis: "100%", display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
            <span className="display" style={{ fontWeight: 600, fontSize: 16 }}>Or tap one:</span>
            {CHIPS.map(([label, q, bg]) => (
              <button key={label} className="btn chip" style={{ background: bg }} onClick={() => { setTopic(q); find(q); }}>{label}</button>
            ))}
          </div>
          <div style={{ flexBasis: "100%", display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", fontWeight: 700 }}>
            <span>How old are you?</span>
            {["6-8", "9-12"].map((a) => (
              <button key={a} className="btn small-btn" aria-pressed={age === a} style={{ background: age === a ? "#FF9F43" : "#FFFFFF", borderRadius: 999 }} onClick={() => setAge(a)}>{a.replace("-", " to ")}</button>
            ))}
          </div>
          {alts.length > 0 && phase === "done" && (
            <div style={{ flexBasis: "100%", display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", fontSize: 15, fontWeight: 700 }}>
              <span>&ldquo;{shown}&rdquo; can mean more than one thing. Showing <b>{matched}</b>. Or pick:</span>
              {alts.slice(0, 4).map((a) => (
                <button key={a.title} className="btn small-btn" style={{ borderRadius: 999 }} title={a.description} onClick={() => find(shown, a.title)}>{a.title}</button>
              ))}
            </div>
          )}
        </section>

        {(phase === "fetching" || phase === "checking") && (
          <div className="pop display" role="status" style={{ alignSelf: "center", background: "#FFFFFF", border: "3px solid #1E1B3A", borderRadius: 22, padding: "16px 22px", fontSize: 20, fontWeight: 600 }}>
            {phase === "fetching" ? "Looking in the fact library..." : `New topic! Hoot is writing and checking facts about "${shown}". This takes a few seconds.`}
          </div>
        )}

        {msg && phase === "done" && (
          <div className="pop display" role="status" style={{ alignSelf: "center", background: "#FFF1B8", border: "3px solid #1E1B3A", borderRadius: 22, padding: "16px 22px", fontSize: 19, fontWeight: 600, maxWidth: 700, textAlign: "center" }}>{msg}</div>
        )}

        {facts.length > 0 && phase === "done" && (
          <>
            <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12 }}>
              <h2 style={{ margin: 0, fontSize: 30 }}>{facts.length} wow {facts.length === 1 ? "fact" : "facts"} about {prettyTopic}</h2>
              <div style={{ display: "flex", alignItems: "center", gap: 8, background: "#FFFFFF", border: "3px solid #1E1B3A", borderRadius: 999, padding: "6px 14px" }}>
                <span className="display" style={{ fontWeight: 600 }}>Stars collected</span>
                {facts.map((f) => <StarIcon key={f.id} on={flipped.has(f.id)} />)}
                <span style={{ fontWeight: 800 }}>{flipped.size} of {facts.length}</span>
              </div>
            </div>
            <p style={{ margin: "-8px 0 0", fontWeight: 700, color: "#4A4766" }}>Tap a card to flip it and earn a star.</p>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 18 }}>
              {facts.map((f, i) => (
                <FactCard key={f.id} fact={f} index={i} onFlip={() => flip(f.id)}
                  onTell={() => { play("ding", muted); say(`Fact ${i + 1} is ready to share. Your friend will say WOW!`); }} />
              ))}
            </div>
            <button className="btn small-btn" style={{ alignSelf: "center" }} onClick={() => find(shown)}>Show me more facts</button>
          </>
        )}

        {toast && <div className="toast display" role="status" style={{ alignSelf: "center", background: "#6C5CE7", color: "#FFFFFF", border: "3px solid #1E1B3A", borderRadius: 18, padding: "12px 20px", fontWeight: 600, fontSize: 18 }}>{toast}</div>}

        {allStars && (
          <div className="pop" style={{ alignSelf: "center", display: "flex", flexWrap: "wrap", gap: 20, alignItems: "center", justifyContent: "center", background: "#FFFFFF", border: "4px solid #1E1B3A", borderRadius: 30, padding: "22px 26px", boxShadow: "8px 8px 0 #FF5C8A", maxWidth: 620 }}>
            <StickerArt />
            <div style={{ display: "flex", flexDirection: "column", gap: 8, flex: "1 1 240px" }}>
              <div className="display" style={{ fontWeight: 700, fontSize: 28, color: "#4B3BC9" }}>{facts.length} of {facts.length} stars! You did it!</div>
              <div style={{ fontSize: 16, fontWeight: 700 }}>You unlocked the Junior Explorer sticker for {prettyTopic}.</div>
              <button className="btn big-btn" style={{ alignSelf: "flex-start", background: "#5EE6B4", fontSize: 17, minHeight: 48 }}
                onClick={() => { play("win", muted); downloadSticker(prettyTopic); }}>Download my sticker</button>
            </div>
          </div>
        )}

        {grown && <GrownUps topic={shown || topic || "octopus"} />}

        <footer className="meta" style={{ textAlign: "center", marginTop: 20 }}>
          Facts come from Wikipedia and are checked by AI models and code before a child sees them. Built for the ADIIVA take-home task.
        </footer>
      </div>
    </main>
  );
}

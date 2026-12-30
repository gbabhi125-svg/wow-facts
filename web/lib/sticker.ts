/** Draw the Junior Explorer sticker on a canvas and save it as a PNG. */
export function downloadSticker(topic: string) {
  const size = 600;
  const c = document.createElement("canvas");
  c.width = size;
  c.height = size;
  const g = c.getContext("2d");
  if (!g) return;
  const mid = size / 2;
  g.fillStyle = "#FFC93C";
  g.beginPath(); g.arc(mid, mid, 290, 0, Math.PI * 2); g.fill();
  g.lineWidth = 14; g.strokeStyle = "#1E1B3A"; g.stroke();
  g.fillStyle = "#FFFFFF";
  g.beginPath(); g.arc(mid, mid, 235, 0, Math.PI * 2); g.fill();
  g.setLineDash([22, 18]); g.lineWidth = 8; g.stroke(); g.setLineDash([]);
  // star
  g.beginPath();
  for (let i = 0; i < 10; i++) {
    const r = i % 2 === 0 ? 120 : 52;
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    g.lineTo(mid + r * Math.cos(a), mid - 40 + r * Math.sin(a));
  }
  g.closePath(); g.fillStyle = "#FF5C8A"; g.fill(); g.lineWidth = 10; g.stroke();
  g.fillStyle = "#1E1B3A";
  g.textAlign = "center";
  g.font = "bold 44px Fredoka, Arial, sans-serif";
  g.fillText("JUNIOR EXPLORER", mid, 430);
  g.font = "bold 34px Fredoka, Arial, sans-serif";
  g.fillText(topic.slice(0, 22), mid, 480);
  const a = document.createElement("a");
  a.download = `junior-explorer-${topic.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.png`;
  a.href = c.toDataURL("image/png");
  a.click();
}

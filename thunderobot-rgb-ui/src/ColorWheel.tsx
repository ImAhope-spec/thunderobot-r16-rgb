import { useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";
import { Check, Copy, Link2 } from "lucide-react";

function position(hex: string) {
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const max = Math.max(r, g, b);
  const d = max - Math.min(r, g, b);
  if (!d) return [0, 0];
  const h = max === r ? (g - b) / d : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h * Math.PI / 3, d / max];
}

function colorAt(angle: number, saturation: number) {
  const h = angle * 3 / Math.PI + 6;
  return "#" + [5, 3, 1].map(n => {
    const k = (n + h) % 6;
    const v = 1 - saturation * Math.max(0, Math.min(k, 4 - k, 1));
    return Math.round(255 * v).toString(16).padStart(2, "0");
  }).join("").toUpperCase();
}

function ColorWheel({ color, onChange }: { color: string; onChange: (color: string) => void }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const radius = 224;
  useEffect(() => {
    const ctx = canvas.current!.getContext("2d")!;
    ctx.clearRect(0, 0, 512, 512);
    const hue = ctx.createConicGradient(-Math.PI / 2, 256, 256);
    for (let i = 0; i <= 6; i++) hue.addColorStop(i / 6, `hsl(${60 * i},100%,50%)`);
    const white = ctx.createRadialGradient(256, 256, 0, 256, 256, radius);
    white.addColorStop(0, "#fff");
    white.addColorStop(1, "#ffffff00");
    ctx.beginPath();
    ctx.arc(256, 256, radius, 0, 2 * Math.PI);
    ctx.fillStyle = hue;
    ctx.fill();
    ctx.fillStyle = white;
    ctx.fill();

    const [hueAngle, saturation] = position(color);
    ctx.beginPath();
    ctx.arc(256 + radius * saturation * Math.sin(hueAngle),
      256 - radius * saturation * Math.cos(hueAngle), 18, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.shadowColor = "#000a";
    ctx.shadowBlur = 9;
    ctx.fill();
    ctx.lineWidth = 6;
    ctx.strokeStyle = "#fff";
    ctx.stroke();
    ctx.shadowBlur = 0;
  }, [color]);

  function pick(e: PointerEvent<HTMLCanvasElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) * 512 / rect.width - 256;
    const y = (e.clientY - rect.top) * 512 / rect.height - 256;
    onChange(colorAt(Math.atan2(x, -y), Math.min(1, Math.hypot(x, y) / radius)));
  }

  return <canvas ref={canvas} width={512} height={512} className="wheel"
    aria-label="HSV color wheel"
    onPointerDown={e => {
      if (e.button !== 0) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      pick(e);
    }}
    onPointerMove={e => { if (e.currentTarget.hasPointerCapture(e.pointerId)) pick(e); }}
    onPointerUp={e => e.currentTarget.releasePointerCapture(e.pointerId)} />;
}

export function ColorEditor({ color, onChange, sync, onError }: {
  color: string; onChange: (value: string) => void; sync: () => void; onError: (error: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState<string>();
  const [copied, setCopied] = useState(false);
  const valid = draft === undefined || /^#?[a-fA-F\d]{6}$/.test(draft);
  async function copy() {
    try {
      await navigator.clipboard.writeText(color);
    } catch {
      input.current?.select();
      if (!document.execCommand("copy")) return onError("Не удалось скопировать HEX");
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1200);
  }
  return <div className="editor grid items-center">
    <ColorWheel color={color} onChange={onChange} />
    <div className="flex min-w-0 flex-col gap-2">
      <label htmlFor="hex" className="caption">HEX</label>
      <div className="hex flex items-center">
        <span style={{ background: color }} />
        <input id="hex" ref={input} aria-invalid={!valid} spellCheck={false}
          value={draft ?? color} onFocus={e => e.target.select()}
          onChange={e => {
            const value = e.target.value.trim().toUpperCase();
            setDraft(value);
            if (/^#?[A-F\d]{6}$/.test(value)) onChange("#" + value.replace("#", ""));
          }}
          onBlur={() => setDraft(undefined)}
          onKeyDown={e => { if (["Enter", "Escape"].includes(e.key)) e.currentTarget.blur(); }} />
        <button className="icon" title="Copy HEX" disabled={!valid} onClick={copy}>
          {copied ? <Check size={14} /> : <Copy size={14} />}
        </button>
      </div>
      <button className="secondary mt-1" onClick={sync}><Link2 size={15} /> Sync All</button>
    </div>
  </div>;
}

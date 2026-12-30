import type { CSSProperties } from "react";

const blocks = ["left", "center", "right"] as const;
export const zones = [...blocks, "logo"] as const;
export type Zone = (typeof zones)[number];
export type Lighting = Record<Zone, string> & { brightness: number };

function ThunderobotLogo({ color, selected, onClick }: {
  color: string; selected: boolean; onClick: () => void;
}) {
  return <button className="logo" style={{ color }} aria-label="Edit logo" aria-pressed={selected} onClick={onClick}>
    <svg viewBox="0 0 320 456" aria-hidden="true">
      <path fill="none" stroke="currentColor" strokeWidth="6.5"
        d="M160 9 C111 9 71 49 30 101 C4 136 0 196 16 252
           Q30 303 60 377 Q63 387 72 394 Q99 417 144 442
           Q160 451 176 442 Q221 417 248 394 Q257 387 260 377
           Q290 303 304 252 C320 196 316 136 290 101 C249 49 209 9 160 9Z" />
      <path fill="currentColor"
        d="M20 219 Q160 250 300 219 Q300 231 296 238
           Q262 248 202 260 C177 265 174 279 174 311
           L171 443 Q160 448 149 443 L146 311 C146 279 143 265 118 260
           Q58 248 24 238 Q20 231 20 219Z" />
    </svg>
  </button>;
}

// Same units and key centers as tb_rgb.py. One unit is 100 SVG coordinates.
type Key = { label: string; x: number; y: number; width: number; height: number };
const keys: Key[] = [];
function row(y: number, x: number, labels: (string | [string, number, number?])[]) {
  for (const item of labels) {
    const [label, width = 100, height = 100] = typeof item === "string" ? [item] : item;
    keys.push({ label, x, y, width, height });
    x += width;
  }
}

row(0, 0, ["Esc"]);
row(0, 135, ["F1", "F2", "F3", "F4"]);
row(0, 565, ["F5", "F6", "F7", "F8"]);
row(0, 995, ["F9", "F10", "F11", "F12"]);
// Fit all seven navigation keys above the numpad within the 19.5u case.
row(0, 1425, ["Ins", "PrtSc", "Del", "Home", "End", "PgUp", "PgDn"].map(label => [label, 75]));
row(100, 0, [..."`1234567890-=", ["Backspace", 225]]);
row(200, 0, [["Tab", 150], ..."QWERTYUIOP[]", ["\\", 150]]);
row(300, 0, [["Caps", 175], ..."ASDFGHJKL;'", ["Enter", 225]]);
row(400, 0, [["Shift", 225], ..."ZXCVBNM,./", ["Shift", 275]]);
row(500, 0, [["Ctrl", 150], "Fn", ["Win", 125], ["Alt", 125], ["Space", 625], ["Alt", 125]]);
row(500, 1250, [["←", 90], ["↑", 90, 50], ["→", 90]]);
row(550, 1340, [["↓", 90, 50]]);
row(100, 1550, ["Num", "/", "*", "-"]);
row(200, 1550, ["7", "8", "9", ["+", 100, 200]]);
row(300, 1550, ["4", "5", "6"]);
row(400, 1550, ["1", "2", "3", ["Enter", 100, 200]]);
row(500, 1550, [["0", 200], "."]);

function zoneOf(key: Key) {
  const center = key.x + key.width / 2;
  return center < 500 ? "left" : center < 1200 ? "center" : "right";
}

if (import.meta.env.DEV) {
  console.assert(keys.length === 100 && zoneOf(keys.find(k => k.label === "R")!) === "center"
    && zoneOf(keys.find(k => k.label === "[")!) === "right", "Check tb_rgb.py zone boundaries");
}

// Follow the stagger of each row with one continuous outline per block.
function edge(nextZone: "center" | "right") {
  return Array.from({ length: 6 }, (_, i) => {
    const line = keys.filter(key => key.y === i * 100);
    const split = line.findIndex(key => zoneOf(key) === nextZone);
    const last = line[split - 1];
    return (last.x + last.width + line[split].x) / 2;
  });
}
const edges = [Array(6).fill(0), edge("center"), edge("right"), Array(6).fill(1950)];
const keyboard = blocks.map((zone, i) => {
  const right = edges[i + 1].map((x, y) => `H${x} V${(y + 1) * 100}`);
  const left = edges[i].map((x, y) => `H${x} V${y * 100}`).reverse();
  return { zone, outline: `M${edges[i][0]} 0 ${right.join(" ")} ${left.join(" ")} Z`,
    keys: keys.filter(key => zoneOf(key) === zone) };
});

export function KeyboardPreview({ lighting, active, onSelect }: {
  lighting: Lighting; active: Zone; onSelect: (zone: Zone) => void;
}) {
  return <section className="preview" aria-label="Keyboard preview"
    style={{ "--level": lighting.brightness / 100 } as CSSProperties}>
    <ThunderobotLogo color={lighting.logo} selected={active === "logo"} onClick={() => onSelect("logo")} />
    <svg className="keyboard" viewBox="-24 -24 1998 648" aria-hidden="true">
      <rect x="-23" y="-23" width="1996" height="646" rx="24" fill="#1c1d20" stroke="#393b40" strokeWidth="2" />
      {keyboard.map(({ zone, outline, keys }) =>
        <g key={zone} data-zone={zone} className={active === zone ? "selected" : ""}
          style={{ color: lighting[zone] }} onClick={() => onSelect(zone)}>
          <path className="backlight" d={outline} fill="currentColor" />
          {keys.map(({ label, x, y, width, height }) =>
            <g key={x + "-" + y} transform={`translate(${x} ${y})`} className="key">
              <rect x="5" y="5" width={width - 10} height={height - 10} rx="9" fill="#111216" />
              {label === "Space" ? <path d="M248 64H377" stroke="#787b81" strokeWidth="3" /> :
                <text x={width / 2} y={height / 2} dy=".35em" textAnchor="middle"
                  fontSize={Math.min(35, (width - 16) * 1.65 / label.length)}>{label}</text>}
            </g>)}
          <path className="zone-frame" d={outline} strokeLinejoin="round" strokeWidth="5" />
        </g>)}
    </svg>
  </section>;
}

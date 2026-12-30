import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Check, Minus, RotateCw, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ColorEditor } from "./ColorWheel";
import { KeyboardPreview, zones, type Lighting, type Zone } from "./KeyboardPreview";
import { ProfileManager } from "./ProfileManager";

type Service = { name: string; active: boolean; enabled: boolean };
const initial: Lighting = {
  left: "#FF397E", center: "#29DEFF", right: "#975BFF", logo: "#BB91FF", brightness: 80,
};

function TitleBar({ onError }: { onError: (message: string) => void }) {
  const [service, setService] = useState<Service>();
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  async function refresh() {
    try {
      setService(await invoke<Service>("get_service_status"));
      setFailure("");
    } catch (e) {
      setService(undefined);
      setFailure(String(e));
    }
  }

  useEffect(() => {
    refresh();
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, []);

  async function restart() {
    setBusy(true);
    try {
      await invoke("restart_service");
    } catch (e) {
      onError(String(e));
    } finally {
      await refresh();
      setBusy(false);
    }
  }

  const title = service
    ? `${service.name} · ${service.active ? "active" : "inactive"} · autostart ${service.enabled ? "enabled" : "disabled"}\nOneshot service is normally inactive after startup. Click to refresh.`
    : failure || "Checking service…";
  return <header data-tauri-drag-region className="flex shrink-0 items-center">
    <div className="brand pointer-events-none flex items-center">
      THUNDEROBOT RGB
    </div>
    <button className={`service ml-auto ${service?.active ? "active" : service ? "inactive" : ""}`}
      title={title} aria-label={title} onClick={() => { refresh(); if (failure) onError(failure); }}>
      <span />{service?.name ?? "tb-led.service"}
    </button>
    <button className="icon" title="Restart tb-led.service" disabled={busy} onClick={restart}>
      <RotateCw className={busy ? "animate-spin" : ""} size={14} />
    </button>
    <span className="divider" />
    <button className="icon" title="Minimize" onClick={() => getCurrentWindow().minimize()}><Minus size={16} /></button>
    <button className="icon close" title="Close" onClick={() => getCurrentWindow().close()}><X size={16} /></button>
  </header>;
}

export default function App() {
  const [lighting, setLighting] = useState(initial);
  const [ready, setReady] = useState(false);
  const [active, setActive] = useState<Zone>("center");
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState<"idle" | "busy" | "applied">("idle");
  const reset = useRef<number>(undefined);
  const queued = useRef<Lighting>(undefined);
  const writing = useRef(false);

  useEffect(() => {
    invoke<Lighting | null>("load_state")
      .then(saved => { if (saved) setLighting(saved); })
      .catch(e => setError(String(e)))
      .finally(() => setReady(true));
  }, []);

  async function apply(state: Lighting) {
    window.clearTimeout(reset.current);
    queued.current = state;
    if (writing.current) return;
    writing.current = true;
    setFeedback("busy");
    setError("");
    try {
      while (queued.current) {
        const next = queued.current;
        queued.current = undefined;
        await invoke("apply_rgb", next);
      }
      setFeedback("applied");
      reset.current = window.setTimeout(() => setFeedback("idle"), 1400);
    } catch (e) {
      queued.current = undefined;
      setError(String(e));
      setFeedback("idle");
    } finally {
      writing.current = false;
    }
  }

  function edit(changes: Partial<Lighting>) {
    const next = { ...lighting, ...changes };
    setLighting(next);
    if (feedback === "applied") setFeedback("idle");
  }

  const color = lighting[active];
  return <>
    <TitleBar onError={setError} />
    {error && <div className="error flex items-center justify-between gap-2" role="alert">
      {error}<button className="icon" title="Dismiss" onClick={() => setError("")}><X size={15} /></button>
    </div>}
    <main inert={!ready}>
      <section className="controls flex flex-col">
        <div className="tools flex flex-1 flex-col">
          <section className="color">
            <div className="zones flex justify-between" role="group" aria-label="Lighting zone">
              {zones.map(zone => <button key={zone} aria-pressed={zone === active} onClick={() => setActive(zone)}>
                <span style={{ background: lighting[zone] }} />{zone}
              </button>)}
            </div>
            <ColorEditor key={active} color={color} onError={setError}
              onChange={value => edit({ [active]: value })}
              sync={() => edit({ left: color, center: color, right: color, logo: color })} />
            <label htmlFor="brightness" className="flex items-center gap-2">
              Brightness <output className="ml-auto">{lighting.brightness}%</output>
            </label>
            <input type="range" id="brightness" min="0" max="100" value={lighting.brightness}
              style={{ background: `linear-gradient(90deg, var(--accent) ${lighting.brightness}%, #37373f ${lighting.brightness}%)` }}
              onChange={e => edit({ brightness: e.target.valueAsNumber })} />
          </section>
          <ProfileManager lighting={lighting} onLoad={state => { setLighting(state); apply(state); }} onError={setError} />
        </div>
        <footer>
          <button className="apply" disabled={feedback === "busy"} onClick={() => apply(lighting)} aria-live="polite">
            {feedback === "applied" ? <>Applied <Check size={16} /></> : feedback === "busy" ? "Applying…" : "Apply"}
          </button>
        </footer>
      </section>
      <KeyboardPreview lighting={lighting} active={active} onSelect={setActive} />
    </main>
  </>;
}

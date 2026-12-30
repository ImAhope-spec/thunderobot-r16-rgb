import { invoke } from "@tauri-apps/api/core";
import { Plus, Trash2, X } from "lucide-react";
import { useEffect, useState } from "react";
import { zones, type Lighting } from "./KeyboardPreview";

type Profile = Lighting & { id: string; name: string };

export function ProfileManager({ lighting, onLoad, onError }: {
  lighting: Lighting; onLoad: (state: Lighting) => void; onError: (message: string) => void;
}) {
  const [profiles, setProfiles] = useState<Profile[]>();
  const [name, setName] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    invoke<Profile[]>("load_profiles").then(setProfiles).catch(e => onError(String(e)));
  }, [onError]);

  async function save(next: Profile[]) {
    setBusy(true);
    try {
      await invoke("save_profiles", { profiles: next });
      setProfiles(next);
      setName(undefined);
    } catch (e) {
      onError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return <section className="profiles flex flex-1 flex-col gap-3">
    <button className="add" disabled={!profiles || busy} onClick={() => setName("")}>
      <Plus size={16} /> Save Profile
    </button>
    {name !== undefined && profiles && <form className="flex gap-2" onSubmit={e => {
      e.preventDefault();
      if (!busy && name.trim()) save([{ ...lighting, id: String(Date.now()), name: name.trim() }, ...profiles]);
    }}>
      <input autoFocus aria-label="Profile name" placeholder="Profile name" value={name} maxLength={80}
        onChange={e => setName(e.target.value)}
        onKeyDown={e => { if (e.key === "Escape") setName(undefined); }} />
      <button className="secondary px-3" disabled={!name.trim() || busy}>Save</button>
      <button className="icon" type="button" title="Cancel" onClick={() => setName(undefined)}><X size={15} /></button>
    </form>}
    {profiles?.length === 0 && name === undefined && <div className="empty">No saved profiles</div>}
    {profiles?.map(({ id, name, ...state }) =>
      <div className="profile flex items-center" key={id}>
        <button className="min-w-0 flex-1 gap-3" title={name} onClick={() => onLoad(state)}>
          <span className="swatches flex shrink-0">
            {zones.map(zone => <span key={zone} style={{ background: state[zone] }} />)}
          </span>
          <span className="flex-1 truncate text-left">{name}</span>
          <span className="muted">{state.brightness}%</span>
        </button>
        <button className="icon delete" disabled={busy} title={`Delete ${name}`}
          onClick={() => save(profiles.filter(profile => profile.id !== id))}>
          <Trash2 size={14} />
        </button>
      </div>)}
  </section>;
}

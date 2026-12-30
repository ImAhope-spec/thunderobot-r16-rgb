use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    fs,
    io::{self, Write},
    path::{Path, PathBuf},
    sync::Mutex,
    time::Duration,
};
use tokio::{process::Command, time::timeout};

const LED: &str = "/sys/kernel/thunderobot/led";
const ZONES: [(&str, &str); 4] = [
    ("LEFT", "5"),
    ("CENTER", "4"),
    ("RIGHT", "3"),
    ("LOGO", "8"),
];
const UNIT: &str = "tb-led.service";
static DEVICE: Mutex<()> = Mutex::new(());
type Result<T> = std::result::Result<T, String>;

#[derive(Deserialize, Serialize, Debug, PartialEq)]
struct Lighting {
    left: String,
    center: String,
    right: String,
    logo: String,
    brightness: u8,
}

#[derive(Deserialize, Serialize)]
struct Profile {
    id: String,
    name: String,
    #[serde(flatten)]
    lighting: Lighting,
}

fn rgb(hex: &str) -> Result<[u8; 3]> {
    if hex.len() != 7
        || !hex.starts_with('#')
        || !hex.as_bytes()[1..].iter().all(u8::is_ascii_hexdigit)
    {
        return Err(format!("Ожидается #RRGGBB, получено {hex}"));
    }
    Ok([1, 3, 5].map(|i| u8::from_str_radix(&hex[i..i + 2], 16).unwrap()))
}

fn hsv(channels: [u8; 3]) -> [f64; 3] {
    let [r, g, b] = channels.map(f64::from);
    let max = r.max(g).max(b);
    let delta = max - r.min(g).min(b);
    if delta == 0.0 {
        return [0.0, 0.0, max / 255.0];
    }
    let hue = if max == r {
        ((g - b) / delta).rem_euclid(6.0)
    } else if max == g {
        (b - r) / delta + 2.0
    } else {
        (r - g) / delta + 4.0
    };
    [hue / 6.0, delta / max, max / 255.0]
}

impl Lighting {
    fn validate(&self) -> Result<()> {
        if self.brightness > 100 {
            return Err("Яркость должна быть в диапазоне 0–100%".into());
        }
        for color in [&self.left, &self.center, &self.right, &self.logo] {
            rgb(color)?;
        }
        Ok(())
    }

    // Python reads hsv, tb-rgb-apply reads colors. Both expect brightness baked into RGB.
    fn snapshot(&self) -> Result<Value> {
        self.validate()?;
        let mut data = json!({"version": 1, "lighting": self, "colors": {}, "hsv": {}});
        for ((zone, _), color) in
            ZONES
                .into_iter()
                .zip([&self.left, &self.center, &self.right, &self.logo])
        {
            let channels =
                rgb(color)?.map(|c| ((c as u16 * self.brightness as u16 + 50) / 100) as u8);
            let [r, g, b] = channels;
            data["colors"][zone] = json!(format!("#{r:02x}{g:02x}{b:02x}"));
            data["hsv"][zone] = json!(hsv(channels));
        }
        Ok(data)
    }

    fn from_snapshot(data: &Value) -> Result<Self> {
        let state = if let Some(stored) = data.get("lighting") {
            serde_json::from_value(stored.clone()).map_err(|e| e.to_string())?
        } else {
            let color = |zone: &str| {
                data["colors"][zone]
                    .as_str()
                    .unwrap_or_default()
                    .to_uppercase()
            };
            Self {
                left: color("LEFT"),
                center: color("CENTER"),
                right: color("RIGHT"),
                logo: color("LOGO"),
                brightness: 100,
            }
        };
        state.validate()?;
        Ok(state)
    }
}

fn config_dir() -> Result<PathBuf> {
    let dir = std::env::home_dir()
        .ok_or("Нет домашней директории")?
        .join(".config/thunderobot-rgb");
    fs::create_dir_all(&dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    Ok(dir)
}

fn save(path: &Path, value: &impl Serialize) -> Result<()> {
    let store = || -> io::Result<()> {
        let mut file = tempfile::NamedTempFile::new_in(path.parent().unwrap())?;
        serde_json::to_writer_pretty(&mut file, value)?;
        file.flush()?;
        file.persist(path)?;
        Ok(())
    };
    store().map_err(|e| format!("{}: {e}", path.display()))
}

#[tauri::command]
fn load_state() -> Result<Option<Lighting>> {
    let path = config_dir()?.join("state.json");
    match fs::read(&path) {
        Ok(bytes) => {
            let data = serde_json::from_slice(&bytes).map_err(|e| format!("state.json: {e}"))?;
            Lighting::from_snapshot(&data).map(Some)
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{}: {e}", path.display())),
    }
}

fn validate_profiles(profiles: &[Profile]) -> Result<()> {
    for profile in profiles {
        if profile.id.is_empty() || profile.name.trim().is_empty() {
            return Err("Пустое имя или ID профиля".into());
        }
        profile.lighting.validate()?;
    }
    Ok(())
}

fn read_profiles(dir: &Path) -> Result<Vec<Profile>> {
    let path = dir.join("profiles.json");
    match fs::read(&path) {
        Ok(bytes) => {
            let profiles: Vec<Profile> =
                serde_json::from_slice(&bytes).map_err(|e| format!("profiles.json: {e}"))?;
            validate_profiles(&profiles)?;
            Ok(profiles)
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            save(&path, &json!([]))?;
            Ok(vec![])
        }
        Err(e) => Err(format!("{}: {e}", path.display())),
    }
}

#[tauri::command]
fn load_profiles() -> Result<Vec<Profile>> {
    read_profiles(&config_dir()?)
}

#[tauri::command]
fn save_profiles(profiles: Vec<Profile>) -> Result<()> {
    validate_profiles(&profiles)?;
    save(&config_dir()?.join("profiles.json"), &profiles)
}

fn write_led(data: &Value, mut put: impl FnMut(&str, &str) -> io::Result<()>) -> Result<()> {
    for (zone, id) in ZONES {
        let color = data["colors"][zone].as_str().ok_or("Нет цвета зоны")?;
        rgb(color)?;
        for (name, value) in [
            ("zone", id),
            ("mode", "1"),
            ("color", &color[1..]),
            ("brightness", "15"),
            ("apply", "1"),
        ] {
            put(name, value).map_err(|e| format!("{zone} {LED}/{name}: {e}"))?;
        }
    }
    Ok(())
}

#[tauri::command]
async fn apply_rgb(
    left: String,
    center: String,
    right: String,
    logo: String,
    brightness: u8,
) -> Result<()> {
    let data = Lighting {
        left,
        center,
        right,
        logo,
        brightness,
    }
    .snapshot()?;
    let dir = config_dir()?;
    // Keep the lock in the worker even if the kernel write outlives the timeout.
    let worker = tokio::task::spawn_blocking(move || {
        let _guard = DEVICE.try_lock().map_err(|_| "Устройство занято")?;
        write_led(&data, |name, value| {
            fs::write(Path::new(LED).join(name), value)
        })?;
        save(&dir.join("state.json"), &data)
    });
    timeout(Duration::from_secs(3), worker)
        .await
        .map_err(|_| "Драйвер не ответил за 3 с")?
        .map_err(|e| e.to_string())?
}

#[derive(Serialize)]
struct ServiceStatus {
    name: String,
    active: bool,
    enabled: bool,
}

async fn run_command(program: &str, args: &[&str], seconds: u64) -> Result<std::process::Output> {
    timeout(
        Duration::from_secs(seconds),
        Command::new(program)
            .args(args)
            .env("LC_ALL", "C")
            .kill_on_drop(true)
            .output(),
    )
    .await
    .map_err(|_| format!("{program}: превышено время ожидания"))?
    .map_err(|e| format!("{program}: {e}"))
}

async fn service() -> Result<(&'static str, ServiceStatus)> {
    let mut found = None;
    for scope in ["--system", "--user"] {
        let query = |verb| async move {
            let args = [scope, verb, UNIT];
            let output = run_command("systemctl", &args, 2).await.ok()?;
            Some(String::from_utf8_lossy(&output.stdout).trim().to_owned())
        };
        let (active, enabled) = tokio::join!(query("is-active"), query("is-enabled"));
        let active = active.unwrap_or_default();
        let enabled = enabled.unwrap_or_default();
        if active != "active" && matches!(enabled.as_str(), "" | "not-found") {
            continue;
        }
        let status = ServiceStatus {
            name: UNIT.to_owned(),
            active: active == "active",
            enabled: matches!(enabled.as_str(), "enabled" | "enabled-runtime"),
        };
        if found.as_ref().is_none_or(|(_, old): &(_, ServiceStatus)| {
            (status.active, status.enabled) > (old.active, old.enabled)
        }) {
            found = Some((scope, status));
        }
    }
    found.ok_or_else(|| format!("{UNIT} недоступен в systemd --system и --user"))
}

#[tauri::command]
async fn get_service_status() -> Result<ServiceStatus> {
    Ok(service().await?.1)
}

#[tauri::command]
async fn restart_service() -> Result<()> {
    let (scope, _) = service().await?;
    let mut output = run_command(
        "systemctl",
        &[scope, "--no-ask-password", "restart", UNIT],
        15,
    )
    .await?;
    if scope == "--system" && !output.status.success() {
        let error = String::from_utf8_lossy(&output.stderr);
        if error.contains("Access denied") || error.contains("authentication") {
            output = run_command(
                "pkexec",
                &["/usr/bin/systemctl", scope, "restart", UNIT],
                60,
            )
            .await?;
        }
    }
    if output.status.success() {
        Ok(())
    } else {
        Err(format!(
            "{UNIT}: {}",
            String::from_utf8_lossy(&output.stderr).trim()
        ))
    }
}

pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            use tauri::Manager;
            app.get_webview_window("main")
                .ok_or("Нет главного окна")?
                .show()?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            apply_rgb,
            load_state,
            load_profiles,
            save_profiles,
            get_service_status,
            restart_service
        ])
        .run(tauri::generate_context!())
        .expect("Ошибка запуска Thunderobot RGB");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn legacy_colors_and_scaled_driver_sequence() {
        let old = json!({"colors":{"LEFT":"#8e3694","CENTER":"#994f98","RIGHT":"#9c4f96","LOGO":"#854768"}});
        let mut state = Lighting::from_snapshot(&old).unwrap();
        assert_eq!(state.left, "#8E3694");
        assert_eq!(state.brightness, 100);
        state.brightness = 50;
        let data = state.snapshot().unwrap();
        assert_eq!(Lighting::from_snapshot(&data).unwrap(), state);
        assert_eq!(data["colors"]["LOGO"], "#432434");
        let mut writes = Vec::new();
        write_led(&data, |file, value| {
            writes.push(format!("{file}={value}"));
            Ok(())
        })
        .unwrap();
        assert_eq!(writes.len(), 20);
        for (i, (zone, color)) in [
            ("5", "471b4a"),
            ("4", "4d284c"),
            ("3", "4e284b"),
            ("8", "432434"),
        ]
        .iter()
        .enumerate()
        {
            assert_eq!(
                writes[i * 5..i * 5 + 5].join(" "),
                format!("zone={zone} mode=1 color={color} brightness=15 apply=1")
            );
        }
        state.brightness = 0;
        assert_eq!(state.snapshot().unwrap()["colors"]["CENTER"], "#000000");
        state.brightness = 101;
        assert!(state.snapshot().is_err());
        assert!(rgb("#ffé00").is_err());
    }

    #[test]
    fn profiles_round_trip_and_corrupt_file() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("profiles.json");
        assert!(read_profiles(dir.path()).unwrap().is_empty());
        assert_eq!(fs::read_to_string(&path).unwrap(), "[]");
        let data = json!([{"id":"1","name":"Тест","left":"#000000","center":"#123abc","right":"#FFFFFF","logo":"#777777","brightness":67}]);
        save(&path, &data).unwrap();
        assert_eq!(
            serde_json::to_value(read_profiles(dir.path()).unwrap()).unwrap(),
            data
        );
        fs::write(&path, "?").unwrap();
        assert!(read_profiles(dir.path()).is_err());
        assert_eq!(fs::read_to_string(&path).unwrap(), "?");
    }

    #[tokio::test]
    #[ignore = "Requires the installed service and writes its saved colors to the real keyboard"]
    async fn reapply_saved_colors() {
        let status = get_service_status().await.unwrap();
        assert_eq!(status.name, UNIT);
        let data: Value =
            serde_json::from_slice(&fs::read(config_dir().unwrap().join("state.json")).unwrap())
                .unwrap();
        write_led(&data, |name, value| {
            fs::write(Path::new(LED).join(name), value)
        })
        .unwrap();
    }
}

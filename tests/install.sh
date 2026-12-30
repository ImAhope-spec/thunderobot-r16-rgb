#!/usr/bin/env bash
# Smoke test with a fake release, LED attributes and system commands.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
root=$(mktemp -d "$PWD/.test-install.XXXXXXXX")
trap 'rm -rf -- "$root"' EXIT
export HOME="$root/home/test user" TMPDIR="$root" XDG_DATA_HOME="$root/data"
app=thunderobot-rgb-ui
mkdir -p "$root/$app" "$root/sys/kernel/thunderobot/led"
touch "$root/sys/kernel/thunderobot/led/"{zone,mode,color,brightness,apply}
cp -r system tb_rgb.py "$root/"
sed "s|/sys/kernel/thunderobot/led|$root/sys/kernel/thunderobot/led|g" install.sh > "$root/install.sh"

id() { if [[ $1 == -un ]]; then echo tester; else echo "$membership"; fi; }
modprobe() { [[ $* == '--dry-run thunderobot' ]]; }
npm() {
    case "$*" in
        ci) ;;
        'run tauri build -- --no-bundle -- --locked')
            install -Dm755 /usr/bin/true "src-tauri/target/release/$app" ;;
        *) return 1 ;;
    esac
}
sudo() {
    case "$1" in
        install) install "$2" "$3" "$root$4" ;;
        modprobe|groupadd|usermod|udevadm|systemctl) echo "$*" >> "$root/commands" ;;
        *) return 1 ;;
    esac
}

unit="$root/etc/systemd/system/tb-led.service"
rule="$root/etc/udev/rules.d/99-thunderobot-rgb.rules"
for membership in wheel video tester; do
    (source "$root/install.sh")
    group=$membership
    if [[ $membership == tester ]]; then group=thunderobot-rgb; fi
    grep -Fxq 'User=tester' "$unit"
    grep -Fxq "SupplementaryGroups=$group" "$unit"
    grep -Fq "tb-rgb-permissions $group" "$rule"
done
grep -Fxq 'usermod -aG thunderobot-rgb tester' "$root/commands"
grep -Fxq 'systemctl enable --now tb-led.service' "$root/commands"
test -x "$HOME/.local/bin/$app"
test -x "$root/usr/local/bin/tb-rgb"
test -x "$root/usr/local/bin/tb-rgb-apply"
test -x "$root/usr/local/libexec/tb-rgb-permissions"
desktop-file-validate "$XDG_DATA_HOME/applications/$app.desktop"
rsvg-convert "$XDG_DATA_HOME/icons/hicolor/scalable/apps/$app.svg" > /dev/null
udevadm verify "$rule"
install -Dm755 /usr/bin/true "$root/usr/bin/modprobe"
systemd-analyze verify --root="$root" --generators=no --man=no --recursive-errors=no tb-led.service

python3 -B - "$root" <<'PY'
import json
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

root = Path(sys.argv.pop())
state = Path.home() / ".config/thunderobot-rgb/state.json"
state.parent.mkdir(parents=True)
colors = {"LEFT": "#112233", "CENTER": "#445566", "RIGHT": "#778899", "LOGO": "#ABCDEF"}
state.write_text(json.dumps({"colors": colors}))
restore = runpy.run_path(str(root / "usr/local/bin/tb-rgb-apply"))["main"]
writes = []
with patch.dict(restore.__globals__, LED=root / "sys/kernel/thunderobot/led",
                put=lambda name, value: writes.append((name, value))):
    assert restore() == 0
assert writes == [
    step for zone, color in zip((5, 4, 3, 8), colors.values())
    for step in (("zone", zone), ("mode", 1), ("color", color[1:].lower()),
                 ("brightness", 15), ("apply", 1))
]
PY

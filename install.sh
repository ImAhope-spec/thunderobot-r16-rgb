#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

fail() {
    printf 'Ошибка: %s\n' "$*" >&2
    exit 1
}

(( EUID != 0 )) || fail "Запустите ./install.sh от обычного пользователя. Скрипт сам вызовет sudo."
user=$(id -un)
[[ $user =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*$ ]] || fail "Имя пользователя не подходит для системного юнита."
for tool in sudo python3 systemctl udevadm modprobe; do
    command -v "$tool" >/dev/null || fail "Не найден $tool. Проверьте зависимости в README.md."
done
modprobe --dry-run thunderobot || fail "Установите модуль thunderobot для текущего ядра (см. README.md)."

groups=" $(id -nG "$user") "
case "$groups" in
    *" wheel "*) group=wheel ;;
    *" video "*) group=video ;;
    *) group=thunderobot-rgb ;;
esac

app=thunderobot-rgb-ui
binary="$app/src-tauri/target/release/$app"
if [[ ! -x $binary ]]; then
    for tool in npm node cargo rustc pkg-config; do
        command -v "$tool" >/dev/null || fail "Для сборки нужен $tool. См. README.md."
    done
    pkg-config --exists webkit2gtk-4.1 gtk+-3.0 || fail "Для сборки нужны WebKitGTK 4.1 и GTK 3."
    (cd "$app" && npm ci && npm run tauri build -- --no-bundle -- --locked)
fi
[[ -x $binary ]] || fail "Нет исполняемого файла $binary."

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
rule=99-thunderobot-rgb.rules
for file in tb-led.service "$rule"; do
    sed -e "s/@USER@/$user/g" -e "s/@GROUP@/$group/g" "system/$file" > "$tmp/$file"
done
cat > "$tmp/$app.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Thunderobot RGB
Comment=Control keyboard and logo lighting
Comment[ru]=Управление подсветкой клавиатуры и логотипа
Exec="$HOME/.local/bin/$app"
Icon=$app
Terminal=false
Categories=Settings;HardwareSettings;
StartupWMClass=$app
DESKTOP

sudo modprobe thunderobot
for attr in zone mode color brightness apply; do
    [[ -e /sys/kernel/thunderobot/led/$attr ]] || fail "Драйвер не создал /sys/kernel/thunderobot/led/$attr."
done

# Never grant wheel or video membership solely for keyboard lighting.
if [[ $group == thunderobot-rgb && $groups != *" thunderobot-rgb "* ]]; then
    sudo groupadd --system --force "$group"
    sudo usermod -aG "$group" "$user"
    echo "Для доступа к подсветке выйдите из сеанса и войдите снова."
fi

data_dir=${XDG_DATA_HOME:-"$HOME/.local/share"}
install -Dm755 "$binary" "$HOME/.local/bin/$app"
install -Dm644 "system/$app.svg" "$data_dir/icons/hicolor/scalable/apps/$app.svg"
install -Dm644 "$tmp/$app.desktop" "$data_dir/applications/$app.desktop"

sudo install -Dm755 tb_rgb.py /usr/local/bin/tb-rgb
sudo install -Dm755 system/tb-rgb-apply /usr/local/bin/tb-rgb-apply
sudo install -Dm755 system/tb-rgb-permissions /usr/local/libexec/tb-rgb-permissions
sudo install -Dm644 "$tmp/$rule" "/etc/udev/rules.d/$rule"
sudo install -Dm644 "$tmp/tb-led.service" /etc/systemd/system/tb-led.service
sudo udevadm control --reload-rules
sudo udevadm trigger --type=subsystems --action=add --subsystem-match=module --sysname-match=thunderobot --settle
sudo systemctl daemon-reload
sudo systemctl enable --now tb-led.service
printf 'Готово. Запуск: %s/.local/bin/%s\n' "$HOME" "$app"

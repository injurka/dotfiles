-- Переключение профилей монитора (HDR / Размер)
hl.bind("SUPER + ALT + H", hl.dsp.exec_cmd(os.getenv("HOME") .. "/.config/hypr/scripts/switch_monitors_profile.sh"))
hl.bind("SUPER + ALT + M", hl.dsp.exec_cmd(os.getenv("HOME") .. "/.config/hypr/scripts/switch_monitors_size.sh"))

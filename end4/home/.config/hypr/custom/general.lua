-- Your Hyprland configuration. HyDE never overwrites this file.

-- --------------------------------------------------------------------
-- 1. НАСТРОЙКИ МОНИТОРОВ
-- --------------------------------------------------------------------


-- --------------------------------------------------------------------
-- 2. ГЛОБАЛЬНЫЕ НАСТРОЙКИ (DECORATION, DWINDLE, MASTER, MISC, INPUT)
-- --------------------------------------------------------------------
hl.config({
    input = {
        kb_layout = "us,ru",
        kb_options = "grp:win_space_toggle",
        sensitivity = 0.35,
        accel_profile = "flat",
        force_no_accel = false,
        touchpad = { natural_scroll = false },
    },
    general = {
        allow_tearing = true,
    },
    xwayland = { force_zero_scaling = true },

    decoration = {
        rounding = 20,
        rounding_power = 2,
        active_opacity = 1.0,
    },

    misc = {
        vrr = 0,
    },

    render = {
        direct_scanout = true,
    },
})

-- @profile:workspaces

-- --------------------------------------------------------------------

hl.config({ general = { layout = "dwindle" } })

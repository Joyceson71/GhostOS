-- GhostOS 0.6.0 Alpha Obsidian
-- Desktop configuration

hl.config({
    general = {
        gaps_in = 4,
        gaps_out = 13,
        border_size = 1,
        layout = "dwindle",
    },

    decoration = {
        rounding = 11,
        active_opacity = 1.0,
        inactive_opacity = 1.0,
        blur = {
            enabled = false,
        },
    },

    animations = {
        enabled = true,
    },

    input = {
        kb_layout = "us",
        follow_mouse = 1,
    },
})

hl.monitor({
    output = "",
    mode = "preferred",
    position = "auto",
    scale = 1,
})

-- Use the native Xcursor artwork when the GhostOS session selects it.
-- Keep other user-selected Hyprcursor themes and cursor behavior intact.
if os.getenv("XCURSOR_THEME") == "GhostOS" or os.getenv("XCURSOR_THEME") == "GhostOS-Phantom" or os.getenv("XCURSOR_THEME") == "GhostOS-Apparition" then
    hl.config({ cursor = { enable_hyprcursor = false } })
end

-- Resolve user-installed GhostOS commands in graphical launches as well as terminals.
local userBin = os.getenv("HOME") and (os.getenv("HOME") .. "/.local/bin")
local sessionPath = os.getenv("PATH") or "/usr/local/bin:/usr/bin"
if userBin and not string.find(":" .. sessionPath .. ":", ":" .. userBin .. ":", 1, true) then
    hl.env("PATH", userBin .. ":" .. sessionPath)
end

-- Startup applications

hl.on("hyprland.start", function()
    hl.exec_cmd("ghost-shell start")
    hl.exec_cmd("ghost-sidebar start")
    if os.getenv("XCURSOR_THEME") == "GhostOS" or os.getenv("XCURSOR_THEME") == "GhostOS-Phantom" or os.getenv("XCURSOR_THEME") == "GhostOS-Apparition" then
        local theme = os.getenv("XCURSOR_THEME") == "GhostOS-Phantom" and "GhostOS-Phantom" or "GhostOS-Apparition"
        local size = tonumber(os.getenv("XCURSOR_SIZE")) or 32
        if size < 16 or size > 96 then size = 32 end
        hl.exec_cmd("hyprctl setcursor " .. theme .. " " .. math.floor(size))
    end
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE")
    hl.exec_cmd("ghost-theme wallpaper")
    hl.exec_cmd("ghost-control performance-start")
    hl.exec_cmd("luna-rhythm cycle start")
    hl.exec_cmd("/usr/lib/polkit-kde-authentication-agent-1")
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")
end)

-- Keep launcher dialogs centered without retiling existing applications.
hl.window_rule({
    name = "ghost-launcher-dialogs",
    match = { title = "^(GhostCommand|GhostThemePicker|GhostNetwork|GhostCenter|GhostUpdate|GhostRestore|GhostShield|GhostLuna|GhostLab|GhostNotifications|GhostShortcuts)$" },
    float = true,
    center = true,
})

-- Application shortcuts

local function bindcmd(key, command)
    hl.bind(key, hl.dsp.exec_cmd(command))
end

bindcmd("SUPER + RETURN", "kitty --single-instance --instance-group ghostos-hyde-console")
bindcmd("SUPER + D", "ghost-command --overview")
bindcmd("SUPER + CTRL + D", "rofi -show drun")
bindcmd("SUPER + SHIFT + D", "ghost-command")
bindcmd("SUPER + E", "dolphin")
bindcmd("SUPER + L", "hyprlock")
bindcmd("SUPER + SHIFT + L", "luna ui")
bindcmd("SUPER + B", "firefox")
hl.bind("SUPER + P", hl.dsp.exec_cmd("ghost-command --projects"), {description="Developer project picker"})
hl.bind("SUPER + CTRL + ESCAPE", hl.dsp.exec_cmd("kitty --class ghostos-monitor btop"), {description="System resource monitor"})

bindcmd("SUPER + V", "bash \"${XDG_CONFIG_HOME:-$HOME/.config}/ghostos/desktop-actions.sh\" clipboard")

hl.bind("SUPER + Q", hl.dsp.window.close())
hl.bind("SUPER + SHIFT + E", hl.dsp.exit())

-- Workspaces

for i = 1, 10 do
    local key = tostring(i % 10)

    hl.bind(
        "SUPER + " .. key,
        hl.dsp.focus({ workspace = tostring(i) })
    )

    hl.bind(
        "SUPER + SHIFT + " .. key,
        hl.dsp.window.move({ workspace = tostring(i) })
    )
end

-- Audio

bindcmd("XF86AudioRaiseVolume", "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 5%+")
bindcmd("XF86AudioLowerVolume", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-")
bindcmd("XF86AudioMute", "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle")

-- Brightness

bindcmd("XF86MonBrightnessUp", "brightnessctl set 5%+")
bindcmd("XF86MonBrightnessDown", "brightnessctl set 5%-")

-- Screenshots

bindcmd("Print", "grim - | wl-copy")
bindcmd("SUPER + SHIFT + S", "grim -g \"$(slurp)\" - | wl-copy")


-- GhostOS Obsidian visual identity

hl.config({
    general = {
        ["col.active_border"] = "rgba(66d9e8ff)",
        ["col.inactive_border"] = "rgba(172638ff)",
    },

    decoration = {
        rounding = 11,
        active_opacity = 1.0,
        inactive_opacity = 1.0,
    },
})

hl.bind("SUPER + F", hl.dsp.window.fullscreen())

-- GhostOS window management: minimize without terminating the application.
hl.bind("SUPER + UP", hl.dsp.window.fullscreen({ mode = "maximized", action = "toggle" }),
    { description = "Maximize or restore window" })

local minimized_workspace = "special:ghostos-minimized"
hl.bind("SUPER + DOWN", function()
    local window = hl.get_active_window()
    if not window or window.pinned or hl.get_active_special_workspace() then return end
    hl.dispatch(hl.dsp.window.move({ window = window, workspace = minimized_workspace, follow = false }))
end, { description = "Minimize focused window" })

hl.bind("SUPER + SHIFT + DOWN", function()
    local hidden = hl.get_workspace(minimized_workspace)
    local target = hl.get_active_workspace()
    if not hidden or not target then return end
    local windows = hl.get_windows({ workspace = hidden })
    local window = windows[#windows]
    if window then
        hl.dispatch(hl.dsp.window.move({ window = window, workspace = target, follow = true }))
    end
end, { description = "Restore a minimized window to current workspace" })

-- Windows-style recent-window switcher; layer surface owns temporary keyboard focus.
hl.bind("ALT + TAB", hl.dsp.exec_cmd("ghost-command --alt-tab forward"), {description="Switch to recent window"})
hl.bind("ALT + SHIFT + TAB", hl.dsp.exec_cmd("ghost-command --alt-tab reverse"), {description="Switch to previous window (reverse)"})
hl.bind("SUPER + TAB", hl.dsp.exec_cmd("ghost-command --windows"), {description="Search open and minimized windows"})
hl.bind("SUPER + F1", hl.dsp.exec_cmd("ghost-command --shortcuts"), {description="Keyboard shortcut guide"})
hl.bind("SUPER + SPACE", hl.dsp.window.float({ action = "toggle" }))

hl.bind("SUPER + ESCAPE", hl.dsp.exec_cmd("ghost-power"))

-- GhostMotion animation engine
local motion_ok, motion_error = pcall(dofile, (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/hypr/modules/motion.lua")
if not motion_ok then print(motion_error) end



-- Spectre integration
hl.bind("SUPER + T",
    hl.dsp.exec_cmd("ghost-theme menu"))

hl.bind("SUPER + SHIFT + B",
    hl.dsp.exec_cmd("ghost-sidebar off; ghost-void off; ghost-shell fallback"))


-- BEGIN GHOSTTHEME 2

local theme_ok, theme_error = pcall(dofile, (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/hypr/modules/theme.lua")
if not theme_ok then print(theme_error) end

hl.bind("SUPER + ALT + RIGHT",
    hl.dsp.exec_cmd("ghost-theme next"))

hl.bind("SUPER + ALT + LEFT",
    hl.dsp.exec_cmd("ghost-theme prev"))

hl.bind("SUPER + ALT + R",
    hl.dsp.exec_cmd("ghost-theme next"))

hl.bind("SUPER + ALT + T",
    hl.dsp.exec_cmd("ghost-theme menu"))

-- END GHOSTTHEME 2



-- BEGIN GHOSTOS RECOVERY

hl.bind("SUPER + SHIFT + T",
    hl.dsp.exec_cmd("kitty --single-instance --instance-group ghostos-hyde-console"))

hl.bind("SUPER + SHIFT + R",
    hl.dsp.exec_cmd("hyprctl reload"))

hl.bind("SUPER + ALT + F",
    hl.dsp.exec_cmd("ghost-sidebar off; ghost-void off; ghost-shell fallback"))

hl.bind("SUPER + ALT + S",
    hl.dsp.exec_cmd("ghost-sidebar off; ghost-void off; ghost-shell safe"))

hl.bind("SUPER + ALT + N",
    hl.dsp.exec_cmd("ghost-sidebar on; ghost-void off; ghost-shell normal"))

hl.bind("SUPER + ALT + L",
    hl.dsp.exec_cmd("kitty ghost-shell logs"))

-- END GHOSTOS RECOVERY


-- BEGIN GHOST MAINTENANCE

hl.bind("SUPER + ALT + U",
    hl.dsp.exec_cmd("kitty ghost-update check"))

hl.bind("SUPER + ALT + D",
    hl.dsp.exec_cmd("kitty ghost-doctor"))

hl.bind("SUPER + ALT + B",
    hl.dsp.exec_cmd("kitty ghost-backup create"))

-- END GHOST MAINTENANCE


-- BEGIN GHOST VM INTEGRATION

hl.on("hyprland.start", function()
    hl.exec_cmd("ghost-vm-agent")
end)

hl.bind("CTRL + ALT + T",
    hl.dsp.exec_cmd("kitty --single-instance --instance-group ghostos-hyde-console"))

hl.bind("CTRL + ALT + A",
    hl.dsp.exec_cmd("rofi -show drun"))

hl.bind("CTRL + ALT + F",
    hl.dsp.exec_cmd("dolphin"))

hl.bind("CTRL + ALT + Y",
    hl.dsp.exec_cmd("ghost-theme menu"))

hl.bind("CTRL + ALT + R",
    hl.dsp.exec_cmd("hyprctl reload"))

hl.bind("CTRL + ALT + H",
    hl.dsp.exec_cmd("kitty ghost-health"))

hl.bind("CTRL + ALT + W",
    hl.dsp.exec_cmd("ghost-theme next"))

hl.bind("CTRL + ALT + SHIFT + W",
    hl.dsp.exec_cmd("ghost-theme prev"))

-- END GHOST VM INTEGRATION

-- GhostOS connectivity and desktop controls
bindcmd("CTRL + ALT + N", "ghost-command --network")
bindcmd("CTRL + ALT + E", "ghost-eye")
bindcmd("CTRL + ALT + S", "ghost-shield")
bindcmd("CTRL + ALT + V", "ghost-vault")
bindcmd("CTRL + ALT + G", "ghost-profiles")
bindcmd("CTRL + ALT + J", "ghost-trace")
bindcmd("CTRL + ALT + Z", "ghost-void toggle")
bindcmd("CTRL + ALT + K", "ghost-restore")
bindcmd("CTRL + ALT + B", "blueman-manager")
bindcmd("CTRL + ALT + P", "pavucontrol")
bindcmd("CTRL + ALT + C", "ghost-void off; ghost-shell menu")
bindcmd("SUPER + ALT + C", "ghost-control")

bindcmd("ALT + SHIFT + W", "ghost-wallpaper next")

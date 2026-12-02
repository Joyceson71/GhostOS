-- Hyprland loads this file when it is started without a config, and it prefers
-- it over hyprland.conf. HyDE loads it too, last, as the override layer below.
-- The block keeps the two apart: hyde.lua sets `hyde` on its first line, so it
-- runs only when this file is the entry point and HyDE has not been loaded.
-- Removing it leaves a session with a cursor and nothing else.
if not hyde then
	local share = os.getenv("XDG_DATA_HOME") or (os.getenv("HOME") .. "/.local/share")
	local entry = share .. "/hypr/hyde.lua"
	local handle = io.open(entry, "r")
	if not handle then
		error("HyDE is not installed at " .. entry .. ". Run install.sh -r, or point Hyprland at your own config.")
	end
	handle:close()
	dofile(entry)
end

-- Your Hyprland configuration. HyDE never overwrites this file.
--
-- It loads after HyDE's own binds, so settings here take precedence. Replacing
-- a bind needs more than that: see below. HyDE's defaults live in
-- ~/.local/share/hypr/lua/ and are overwritten on every update, so edits there
-- do not survive.
--
-- Adding a keybind:
--
--     hl.bind("SUPER + SPACE", hl.dsp.exec_cmd(hyde.sh.gamelauncher()), {
--         description = "[Utilities] game launcher",
--     })
--
-- Replacing one of HyDE's: bind the same combination again and yours takes
-- over, but copy its flags across as well. A bind counts as the same one only
-- when its flags match, and `description` is not a flag — miss one and both
-- binds stay live on that combination. Copy the whole options table from
-- ~/.local/share/hypr/lua/key_binds.lua and change only what you need:
--
--     hl.bind("F9", hl.dsp.exec_cmd(hyde.sh.volumecontrol("-o", "m")), {
--         locked = true,
--         description = "[Hardware Controls|Audio] un/mute output",
--     })
--
-- Press SUPER + / to see what is actually loaded, your own binds included.
-- The full reference is KEYBINDINGS.md in the HyDE repository.
--
-- Other Lua files next to this one can be pulled in with require("name").

-- GhostOS integration: use the already-tested direct-session services.
if not hyde.__ghostos_override then
hyde.__ghostos_override = true
hyde.config.start.wallpaper = "swaybg -m fill -i /usr/share/backgrounds/ghostos/themes/obsidian.png"
hyde.config.start.bar = "waybar"
hyde.config.start.auth_dialogue = "/usr/lib/polkit-kde-authentication-agent-1"
hyde.config.start.notifications = "dunst"
hyde.config.start.text_clipboard = "wl-paste --type text --watch cliphist store"
hyde.config.start.image_clipboard = "wl-paste --type image --watch cliphist store"
hyde.config.start.clipboard_persist = "wl-clip-persist --clipboard regular"
hyde.config.start.applet_network_manager = "nm-applet --indicator"
hyde.config.start.applet_bluetooth = "blueman-applet"
hyde.config.start.applet_removable_media = ""
hyde.config.start.blue_light_filter_daemon = ""
hyde.config.start.battery_notify = ""
hyde.config.start.hyde_config = ""
hyde.config.start.idle_daemon = ""
hyde.config.ui.cursor_theme = "default"
hyde.config.app.terminal = "kitty"
hyde.config.app.explorer = "dolphin"
hyde.config.app.browser = "firefox"
hyde.config.app.editor = "kitty nano"
hl.monitor({output="", mode="preferred", position="auto", scale=1})
hl.config({general={gaps_in=4,gaps_out=9,border_size=2,layout="dwindle",
    ["col.active_border"]="rgba(7aa2f7ff)",["col.inactive_border"]="rgba(414868ff)"},
    decoration={rounding=12,active_opacity=1.0,inactive_opacity=0.96,blur={enabled=false}}})
local function ghostbind(key, cmd)
    hl.bind(key, hl.dsp.exec_cmd(cmd))
end
ghostbind("CTRL + ALT + T", "kitty")
ghostbind("SUPER + RETURN", "kitty")
ghostbind("SUPER + A", "rofi -show drun")
ghostbind("SUPER + D", "rofi -show drun")
ghostbind("CTRL + ALT + N", "kitty nmtui")
ghostbind("CTRL + ALT + B", "blueman-manager")
ghostbind("CTRL + ALT + P", "pavucontrol")
ghostbind("CTRL + ALT + H", "kitty ghost-health")
ghostbind("SUPER + ESCAPE", "ghost-power")
ghostbind("SUPER + ALT + F", "ghost-hyde-return")
end

-- Phantom Experience: short-lived compositor animations, no idle render loop.
local config = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local function read(name, fallback)
    local f = io.open(config .. "/ghostos/" .. name, "r")
    if not f then return fallback end
    local value = f:read("*l")
    f:close()
    return value or fallback
end
local mode = read("performance-mode", "balanced")
if mode == "auto" then mode = read("performance-effective", "balanced") end
local light = mode == "lightweight"
local preference = read("phantom-motion", "auto")
local enabled = preference == "on" or (preference ~= "off" and not light)
hl.config({
    decoration = {
        active_opacity = 1.0,
        inactive_opacity = light and 1.0 or 0.94,
        blur = { enabled = false },
        shadow = { enabled = false },
    },
    animations = { enabled = enabled },
})
hl.curve("ghostSmooth", { type = "bezier", points = {{0.16, 1.0}, {0.30, 1.0}} })
hl.curve("ghostWorkspace", { type = "bezier", points = {{0.65, 0.05}, {0.36, 1.0}} })
hl.curve("phantomFade", { type = "bezier", points = {{0.35, 0.0}, {0.22, 1.0}} })
local function anim(leaf, speed, bezier, style)
    local a = { leaf = leaf, enabled = enabled, speed = light and speed * 0.72 or speed, bezier = bezier }
    if style then a.style = style end
    hl.animation(a)
end
anim("windowsIn", 5.2, "ghostSmooth", "popin 89%")
anim("windowsOut", 4.2, "phantomFade", "popin 92%")
anim("windowsMove", 2.8, "ghostSmooth")
anim("fade", 3.0, "phantomFade")
anim("fadeIn", 3.8, "phantomFade")
anim("fadeOut", 3.0, "phantomFade")
anim("workspaces", 4.0, "ghostWorkspace", "slidefade 8%")
anim("layersIn", 3.2, "ghostSmooth", "fade")
anim("layersOut", 2.6, "phantomFade", "fade")
anim("fadeLayers", 3.2, "phantomFade")
-- No perpetual border-angle animation or compositing blur.
hl.animation({ leaf = "border", enabled = false, speed = 3, bezier = "ghostSmooth" })

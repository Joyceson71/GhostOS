-- GhostOS motion profile. Missing or invalid preferences retain the default.
local config = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local file = io.open(config .. "/ghostos/performance-mode", "r")
local mode = file and file:read("*l") or "balanced"
if file then file:close() end

if mode == "auto" then
    local effective = io.open(config .. "/ghostos/performance-effective", "r")
    mode = effective and effective:read("*l") or "balanced"
    if effective then effective:close() end
end
local light = mode == "lightweight"
-- Opaque windows and no blur/shadow reduce unnecessary compositing.
hl.config({
    decoration = {
        active_opacity = 1.0,
        inactive_opacity = 1.0,
        blur = { enabled = false },
        shadow = { enabled = false },
    },
    animations = {
        enabled = not light,
    },
})

hl.curve("ghostSmooth", {
    type = "bezier",
    points = {{0.16, 1.0}, {0.30, 1.0}}
})

hl.curve("ghostWorkspace", {
    type = "bezier",
    points = {{0.65, 0.05}, {0.36, 1.0}}
})

hl.animation({
    leaf = "windowsIn",
    enabled = true,
    speed = 2.8,
    bezier = "ghostSmooth",
    style = "popin 85%"
})

hl.animation({
    leaf = "windowsOut",
    enabled = true,
    speed = 2.4,
    bezier = "ghostSmooth",
    style = "popin 85%"
})

hl.animation({
    leaf = "windowsMove",
    enabled = true,
    speed = 2.8,
    bezier = "ghostSmooth"
})

hl.animation({
    leaf = "workspaces",
    enabled = true,
    speed = 3,
    bezier = "ghostWorkspace",
    style = "slide"
})

hl.animation({
    leaf = "fade",
    enabled = false,
    speed = 2.4,
    bezier = "ghostSmooth"
})

hl.animation({
    leaf = "border",
    enabled = false,
    speed = 3,
    bezier = "ghostSmooth"
})

-- GhostOS motion profile. Missing or invalid preferences retain the default.
local config = os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")
local file = io.open(config .. "/ghostos/performance-mode", "r")
local mode = file and file:read("*l") or "balanced"
if file then file:close() end

hl.config({
    animations = {
        enabled = mode ~= "lightweight",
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
    speed = 4,
    bezier = "ghostSmooth",
    style = "popin 85%"
})

hl.animation({
    leaf = "windowsOut",
    enabled = true,
    speed = 3,
    bezier = "ghostSmooth",
    style = "popin 85%"
})

hl.animation({
    leaf = "windowsMove",
    enabled = true,
    speed = 4,
    bezier = "ghostSmooth"
})

hl.animation({
    leaf = "workspaces",
    enabled = true,
    speed = 5,
    bezier = "ghostWorkspace",
    style = "slidefade"
})

hl.animation({
    leaf = "fade",
    enabled = true,
    speed = 3,
    bezier = "ghostSmooth"
})

hl.animation({
    leaf = "border",
    enabled = true,
    speed = 5,
    bezier = "ghostSmooth"
})

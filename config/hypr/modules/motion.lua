-- GhostMotion v0.1
-- GhostOS Phantom animation engine

hl.config({
    animations = {
        enabled = true,
    },
})

-- Custom motion curves

hl.curve("ghostSmooth", {
    type = "bezier",
    points = {{0.16, 1.0}, {0.30, 1.0}}
})

hl.curve("ghostQuick", {
    type = "bezier",
    points = {{0.25, 0.1}, {0.25, 1.0}}
})

hl.curve("ghostWorkspace", {
    type = "bezier",
    points = {{0.65, 0.05}, {0.36, 1.0}}
})

-- Window opening

hl.animation({
    leaf = "windowsIn",
    enabled = true,
    speed = 4,
    curve = "ghostSmooth",
    style = "popin 85%"
})

-- Window closing

hl.animation({
    leaf = "windowsOut",
    enabled = true,
    speed = 3,
    curve = "ghostQuick",
    style = "popin 85%"
})

-- Window movement

hl.animation({
    leaf = "windowsMove",
    enabled = true,
    speed = 4,
    curve = "ghostSmooth"
})

-- Workspace transitions

hl.animation({
    leaf = "workspaces",
    enabled = true,
    speed = 5,
    curve = "ghostWorkspace",
    style = "slidefade"
})

-- Opacity transitions

hl.animation({
    leaf = "fade",
    enabled = true,
    speed = 3,
    curve = "ghostQuick"
})

-- Window borders

hl.animation({
    leaf = "border",
    enabled = true,
    speed = 5,
    curve = "ghostSmooth"
})

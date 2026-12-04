local common = require("eka2l1.common")
local cpu = require("eka2l1.cpu")
local events = require("eka2l1.events")
local mem = require("eka2l1.mem")

-- Opt-in, read-only instrumentation for the hash-pinned original E32 revision.
local width, height, stride = 176, 208, 384
local viewportOffset = 8 * stride + 16
local firstUpdate, lastUpdate, captureEvery = 12, 140, 8
local maxDraws, maxSourcePixels = 8192, 176 * 208
local unusedPalette = string.rep("00", 512)
local canvas = 0
local update, drawCount, rejected, flashes = 0, 0, 0, 0
local hex = {}
for i = 0, 255 do hex[i] = string.format("%02x", i) end

local function readHex(address, length)
    local out = {}
    for i = 0, length - 1 do
        out[i + 1] = hex[mem.readByte(address + i)]
    end
    return table.concat(out)
end

local function hook(address, callback)
    local handle = events.registerBreakpointHook("ExplodeArena.app", address, 0, 0x10015b92, callback)
    common.log(string.format("EA_FRAME_HOOK %08x %08x", address, handle))
end

local function dumpRows(phase)
    for y = 0, height - 1 do
        common.log(string.format("EA_FRAME_ROW %d %s %d %s",
            update, phase, y, readHex(canvas + y * stride, width * 2)))
    end
end

-- At the game update entry, the caller has set the current bitmap address.
hook(0x1000f544, function()
    update = update + 1
    if update < firstUpdate or update > lastUpdate
        or (update - firstUpdate) % captureEvery ~= 0 then return end
    local game = cpu.getReg(0)
    local guarded = mem.readDword(game + 0x90)
    if guarded == 0 then return end
    canvas = guarded + viewportOffset
    drawCount, rejected, flashes = 0, 0, 0
    common.log(string.format("EA_FRAME_BEGIN %d %08x %d %d %d", update, canvas, width, height, stride))
    dumpRows("before")
end)

-- The common return path is reached before the renderer mutates the next frame.
hook(0x1000f938, function()
    if canvas == 0 then return end
    local guarded = mem.readDword(cpu.getReg(5) + 0x90)
    if guarded + viewportOffset == canvas then
        dumpRows("after")
    else
        rejected = rejected + 1
    end
    common.log(string.format("EA_FRAME_END %d %d %d", update, drawCount, rejected))
    canvas = 0
end)

local points = {
    {0x1002c0c0, "tile-opaque", 4},
    {0x1002c58c, "tile-keyed", 4},
    {0x1002c614, "tile-keyed", 4},
    {0x1002c69c, "tile-blend75", 4},
    {0x1002c790, "tile-blend50", 4},
    {0x1002c86c, "tile-blend25", 4},
    {0x1002c960, "tile-add", 4},
    {0x1002ca54, "tile-subtract", 4},
    {0x1002cb30, "sprite-keyed", 8},
    {0x1002d050, "sprite-keyed", 8},
    {0x1002d100, "sprite-blend25", 8},
    {0x1002d1c4, "sprite-blend50", 8},
    {0x1002d27c, "sprite-blend75", 8},
    {0x1002d340, "sprite-add", 8},
    {0x1002d404, "sprite-subtract", 8},
    {0x1002d4c8, "sprite-shadow", 8},
}
for _, entry in ipairs(points) do
    local address, label, bpp = entry[1], entry[2], entry[3]
    hook(address, function()
        if canvas == 0 then return end
        local destination, source, palette = cpu.getReg(0), cpu.getReg(1), cpu.getReg(2)
        local drawWidth, drawHeight, skip = 8, 8, 0
        if bpp == 8 then
            drawHeight = cpu.getReg(3)
            drawWidth = 8 * mem.readDword(cpu.getSp())
            skip = mem.readDword(cpu.getSp() + 4)
            -- All pinned 8bpp entry points return before writes for zero width.
            if drawWidth == 0 then return end
        end
        if drawCount >= maxDraws or source == 0 or (palette == 0 and label ~= "sprite-shadow")
            or drawWidth < 1 or drawWidth > width or drawHeight < 1 or drawHeight > height
            or skip > 1024 or drawWidth * drawHeight > maxSourcePixels then
            rejected = rejected + 1
            common.log(string.format("EA_REJECTED_DRAW %d %08x %s %d %d %d",
                update, address, label, drawWidth, drawHeight, skip))
            return
        end
        local rowBytes = drawWidth * bpp / 8
        local rows = {}
        for row = 0, drawHeight - 1 do
            rows[row + 1] = readHex(source + row * (rowBytes + skip), rowBytes)
        end
        drawCount = drawCount + 1
        common.log(string.format("EA_FRAME_DRAW %d %08x %s %08x %d %d %d %s %s",
            update, address, label, destination, drawWidth, drawHeight, skip,
            table.concat(rows), label == "sprite-shadow" and unusedPalette
                or readHex(palette, 2 * 2 ^ bpp)))
    end)
end

-- The RGB565 flash updates its own temporal mask and reads an earlier bitmap.
-- Keep it out of the straightforward indexed compositor until that
-- earlier bitmap has authenticated HD provenance across the transition.
hook(0x1000ad40, function()
    if canvas == 0 then return end
    rejected = rejected + 1
    local destination, source = cpu.getReg(0), cpu.getReg(1)
    local threshold, history = cpu.getReg(2), cpu.getReg(3)
    local sp = cpu.getSp()
    local pitch, bottom = mem.readDword(sp), mem.readDword(sp + 4)
    local invert, progress = mem.readDword(sp + 8), mem.readDword(sp + 12)
    if destination ~= canvas - viewportOffset or pitch * 2 ~= stride
        or bottom ~= height + 8 or invert > 1 or progress > 256
        or source == 0 or threshold == 0 or history == 0 or flashes >= 4 then return end
    flashes = flashes + 1
    common.log(string.format("EA_FLASH_BEGIN %d %d %d %d %d",
        update, flashes, drawCount, invert, progress))
    -- Retain both guard borders and the history row below the viewport.
    for y = 0, bottom do
        common.log(string.format("EA_FLASH_ROW %d %d %d %s %s %s",
            update, flashes, y, readHex(source + y * stride, stride),
            readHex(threshold + y * pitch, pitch), readHex(history + y * pitch, pitch)))
    end
    common.log(string.format("EA_FLASH_END %d %d", update, flashes))
end)

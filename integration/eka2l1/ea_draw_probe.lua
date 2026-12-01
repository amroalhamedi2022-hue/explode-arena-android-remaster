local common = require("eka2l1.common")
local cpu = require("eka2l1.cpu")
local events = require("eka2l1.events")
local mem = require("eka2l1.mem")

-- Read-only probe for the hash-pinned E32 revision documented alongside this file.
local points = {
    {0x1002c0c0, "tile-opaque", 4},
    {0x1002c58c, "tile-keyed", 4},
    {0x1002c614, "tile-keyed", 4},
    {0x1002c69c, "tile-blend", 4},
    {0x1002cb30, "sprite-keyed", 8},
    {0x1002d050, "sprite-keyed", 8},
    {0x1002d100, "sprite-blend", 8},
}
local function bytes(address, count)
    local pieces = {}
    for i = 0, count - 1 do
        pieces[i + 1] = string.format("%02x", mem.readByte(address + i))
    end
    return table.concat(pieces)
end

local function register(address, label, bpp)
    local count = 0
    local handle = events.registerBreakpointHook("ExplodeArena.app", address, 0, 0x10015b92,
        function()
            count = count + 1
            if count > 8 then return end
            local dst, source, palette = cpu.getReg(0), cpu.getReg(1), cpu.getReg(2)
            local width, height, skip = 8, 8, 0
            if bpp == 8 then
                height = cpu.getReg(3)
                width = 8 * mem.readDword(cpu.getSp())
                skip = mem.readDword(cpu.getSp() + 4)
            end
            if width < 1 or width > 176 or height < 1 or height > 208
              or skip > 1024 or width * height > 2048 then return end
            local rows = {}
            local rowBytes = width * bpp / 8
            for row = 0, height - 1 do
                rows[row + 1] = bytes(source + row * (rowBytes + skip), rowBytes)
            end
            common.log(string.format("EA_DRAW %08x %s %08x %d %d %d %s %s",
                address, label, dst, width, height, skip,
                table.concat(rows), bytes(palette, 2 * 2 ^ bpp)))
        end)
    common.log(string.format("EA_DRAW_PROBE %08x hook=%08x", address, handle))
end
for _, p in ipairs(points) do register(p[1], p[2], p[3]) end

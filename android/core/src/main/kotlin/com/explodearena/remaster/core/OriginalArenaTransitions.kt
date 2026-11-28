package com.explodearena.remaster.core

/** Original raw-coordinate contracts. Not a verified adapter from the legacy stage catalog. */
object OriginalArenaTransitions {
    data class TileWrite(val x: Int, val y: Int, val value: Int)
    data class Regeneration(val flags: Int, val counter: Int, val tiles: List<TileWrite>)
    data class Phase(val seed: Int, val phase: Int, val velocity: Int)
    fun advancePhase(seed: Int, phase: Int, velocity: Int): Phase {
        val next = OriginalDetonationEffects.nextRandom(seed)
        val delta = (((next and 511) - 256) * 25) shr 8
        val speed = (velocity + delta).coerceIn(-256, 256)
        return Phase(next, (phase + speed) and 65535, speed)
    }
    /** Cell regeneration in the original grid update; countdown interpreted unsigned for visual threshold. */
    fun regenerate(flags: Int, counter: Int, occupancyCount: Int, tiles: IntArray): Regeneration {
        require(flags in 0..255 && occupancyCount in 0..65535 && tiles.size == 4 && tiles.all { it in 0..65535 })
        var f = flags and 239 // the subsequent grid refresh clears bit 16
        var t = counter
        val writes = mutableListOf<TileWrite>()
        fun restore() { writes.addAll(listOf(TileWrite(4,4,tiles[0]), TileWrite(12,4,tiles[1]), TileWrite(4,12,tiles[2]), TileWrite(12,12,tiles[3]))) }
        if (t != 0) {
            t--
            if (Integer.compareUnsigned(t, 91) < 0) {
                if (t and 8 != 0) restore() else writes.addAll(listOf(TileWrite(0,0,0), TileWrite(8,0,0), TileWrite(0,8,0), TileWrite(8,8,0)))
            }
            if (t == 0) {
                if (occupancyCount == 0) { restore(); f = f or 2 } else t = 2
            }
        }
        return Regeneration(f, t, writes)
    }
    /** Row-major original owner scan. 0 is null owner, -1 is no bomb. No remote subtype filter in this leaf. */
    fun ownerDetonationOrder(width: Int, height: Int, ownerTokens: IntArray, target: Int): List<Int> {
        require(width > 0 && height > 0 && width.toLong() * height == ownerTokens.size.toLong() && target >= 0 && ownerTokens.all { it >= -1 })
        return ownerTokens.indices.filter { ownerTokens[it] == target }
    }
    data class MovingBomb(val x: Int, val y: Int, val dx: Int, val dy: Int, val counter: Int)
    data class Motion(val bomb: MovingBomb, val flags: IntArray, val counts: IntArray, val cellIndex: Int, val requestDetonation: Boolean, val dirty: Boolean)
    /** Ordinary-mode motion only; player callbacks and special mode 2 excluded. Caller supplies exact raw bounds. */
    fun moveBomb(width: Int, height: Int, flags: IntArray, counts: IntArray, initial: MovingBomb, gate: Int,
                 minX: Int, maxX: Int, minY: Int, maxY: Int): Motion {
        require(width > 0 && height > 0 && width.toLong()*height == flags.size.toLong() && counts.size == flags.size)
        require(flags.all { it in 0..255 } && counts.all { it in 0..65535 })
        require(minX <= maxX && minY <= maxY)
        val f = flags.copyOf(); val c = counts.copyOf()
        fun index(x: Int, y: Int): Int {
            val cx = x shr 12; val cy = y shr 12
            require(cx in 0 until width && cy in 0 until height)
            return cy*width+cx
        }
        fun blocked(x: Int, y: Int): Boolean =
            (f[index(x-1536,y-1536)] and 7 != 0) || (f[index(x+1536,y-1536)] and 7 != 0) ||
            (f[index(x-1536,y+1536)] and 7 != 0) || (f[index(x+1536,y+1536)] and 7 != 0)
        var (x,y,dx,dy,counter) = initial
        val old = index(x,y); var dirty = false
        if (dx == 0 && dy == 0) {
            x = OriginalBombClock.stationaryCenter(x); y = OriginalBombClock.stationaryCenter(y)
        } else {
            f[old] = f[old] and 251; c[old] = (c[old]-1) and 65535
            if (dx != 0) { if (blocked(x+dx,y)) dx=0 else x+=dx }
            if (dy != 0) { if (blocked(x,y+dy)) dy=0 else y+=dy }
            x=x.coerceIn(minX,maxX);y=y.coerceIn(minY,maxY)
            val next=index(x,y);f[next]=f[next] or 4;c[next]=(c[next]+1) and 65535;dirty=true
        }
        val tick=OriginalBombClock.advance(counter,gate)
        return Motion(MovingBomb(x,y,dx,dy,tick.counter),f,c,index(x,y),tick.requestDetonation,dirty)
    }
}

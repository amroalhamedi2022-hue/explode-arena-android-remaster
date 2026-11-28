package com.explodearena.remaster.core

/** Stationary bomb update contract, not a conversion to seconds or full blast model. */
object OriginalBombClock {
    data class Tick(val counter: Int, val requestDetonation: Boolean)

    fun advance(counter: Int, updateGate: Int): Tick {
        if (counter == 0) return Tick(0, false)
        val next = if (updateGate == 0) counter - 1 else counter
        return Tick(next, next == 0)
    }

    /** Raw original coordinates snap to the center of a 4096-unit cell. */
    fun stationaryCenter(rawCoordinate: Int): Int = (rawCoordinate and 0xfffff000.toInt()) or 0x800
}

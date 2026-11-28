package com.explodearena.remaster.core

/** Recovered raw-state transitions. Time conversion, rendering, list operations and pickup creation are external. */
object OriginalDetonationEffects {
    data class BombState(val retired: Int, val counter: Int, val flags: Int, val occupied: Boolean,
                         val cellCount: Int, val ownerCount: Int, val dirty: Boolean = false)
    data class Detonation(val state: BombState, val soundRequested: Boolean, val blastRequested: Boolean)
    fun detonate(s: BombState, delay: Int, hasOwner: Boolean): Detonation {
        require(s.retired in 0..255 && s.flags in 0..255 && s.cellCount in 0..65535 && s.ownerCount in 0..255)
        if (s.retired != 0) return Detonation(s, false, false)
        if (delay != 0) return Detonation(s.copy(counter = delay), true, false)
        return Detonation(s.copy(retired = 1, flags = s.flags and 251, occupied = false,
            cellCount = (s.cellCount - 1) and 65535,
            ownerCount = (s.ownerCount - if (hasOwner) 1 else 0) and 255, dirty = true), true, true)
    }
    fun nextRandom(seed: Int): Int = seed * 0x4e6d + 0x3039
    data class CellEffect(val flags: Int, val regenerationCounter: Int, val seed: Int,
                          val pickupState: Int, val removePickupRequested: Boolean,
                          val dropSelectionRoll: Int?, val clearFourTiles: Boolean)
    /** Only the threshold and random consumption are proven, not item selection/creation. */
    fun affectCell(flags: Int, regenerationCounter: Int, seed: Int, mode: Int, base: Int,
                   probabilityA: Int, probabilityB: Int, hasPickup: Boolean, pickupState: Int): CellEffect {
        require(flags in 0..255 && pickupState in 0..255)
        if (flags and 2 == 0) return CellEffect(flags, regenerationCounter, seed, pickupState,
            flags and 8 != 0 && hasPickup && pickupState == 0, null, false)
        val first = nextRandom(seed)
        val counter = if (mode and 8 != 0) (first and 511) + 3600 else (first and 1023) + base
        val second = nextRandom(first)
        val passes = (second and 65535) <= probabilityA * probabilityB
        val finalSeed = if (passes) nextRandom(second) else second
        return CellEffect(flags and 253, counter, finalSeed, if (hasPickup) 0 else pickupState,
            false, if (passes) finalSeed and 255 else null, true)
    }
}

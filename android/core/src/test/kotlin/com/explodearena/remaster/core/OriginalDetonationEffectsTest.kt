package com.explodearena.remaster.core

import org.junit.Assert.*
import org.junit.Test

class OriginalDetonationEffectsTest {
    private val initial = OriginalDetonationEffects.BombState(0, 8, 255, true, 9, 3)
    @Test fun delayedDetonationPreservesOccupancy() {
        val result = OriginalDetonationEffects.detonate(initial, 4, true)
        assertEquals(initial.copy(counter = 4), result.state)
        assertTrue(result.soundRequested)
        assertFalse(result.blastRequested)
    }
    @Test fun immediateDetonationClearsOccupancyAndPreservesOtherFlags() {
        val result = OriginalDetonationEffects.detonate(initial, 0, true)
        assertEquals(initial.copy(retired = 1, flags = 251, occupied = false, cellCount = 8, ownerCount = 2, dirty = true), result.state)
        assertTrue(result.soundRequested)
        assertTrue(result.blastRequested)
        assertEquals(result.state, OriginalDetonationEffects.detonate(result.state, 0, true).state)
        assertFalse(OriginalDetonationEffects.detonate(result.state, 0, true).blastRequested)
    }
    @Test fun originalCounterWidthsAndMissingOwner() {
        val s = initial.copy(cellCount = 0, ownerCount = 0)
        val owned = OriginalDetonationEffects.detonate(s, 0, true).state
        assertEquals(65535, owned.cellCount)
        assertEquals(255, owned.ownerCount)
        assertEquals(0, OriginalDetonationEffects.detonate(s, 0, false).state.ownerCount)
    }
    @Test fun originalRandomStepAndRegeneration() {
        assertEquals(32422, OriginalDetonationEffects.nextRandom(1))
        val e = OriginalDetonationEffects.affectCell(255, 0x12345678, 1, 0, 500, 1, 100, true, 1)
        assertEquals(253, e.flags)
        assertEquals(1178, e.regenerationCounter)
        assertEquals(650948839, e.seed)
        assertEquals(0, e.pickupState)
        assertTrue(e.clearFourTiles)
        val special = OriginalDetonationEffects.affectCell(2, 0x12345678, 1, 8, 500, 1, 100, false, 0)
        assertEquals(3766, special.regenerationCounter)
    }
    @Test fun pickupRemovalWithoutSoftWallDoesNotConsumeRandom() {
        val e = OriginalDetonationEffects.affectCell(8, 123, 1, 0, 500, 1, 100, true, 0)
        assertTrue(e.removePickupRequested)
        assertFalse(e.clearFourTiles)
        assertEquals(1, e.seed)
        assertEquals(123, e.regenerationCounter)
        assertNull(e.dropSelectionRoll)
    }
}

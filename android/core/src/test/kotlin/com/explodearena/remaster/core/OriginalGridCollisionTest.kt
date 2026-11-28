package com.explodearena.remaster.core

import org.junit.Assert.*
import org.junit.Test

class OriginalGridCollisionTest {
    @Test fun outOfBoundsReturnsOriginalConstantEvenWithZeroMask() {
        val g = OriginalGridCollision(2, 2, intArrayOf(0, 7, 128, 255))
        for (mask in 0..255) {
            assertEquals(3, g.pointMask(-1, 0, mask))
            assertEquals(3, g.pointMask(2, 0, mask))
            assertEquals(3, g.pointMask(0, -1, mask))
            assertEquals(3, g.pointMask(0, 2, mask))
            assertEquals(7 and mask, g.pointMask(1, 0, mask))
        }
    }
    @Test fun fourCornersAndFixedPointBoundary() {
        val interior = OriginalGridCollision(3, 3, IntArray(9).also { it[4] = 1 })
        assertFalse(interior.blocked(6144, 6144, 4096, 4096, 1))
        val corner = OriginalGridCollision(3, 3, IntArray(9).also { it[8] = 1 })
        assertFalse(corner.blocked(6144, 6144, 2047, 2047, 1))
        assertTrue(corner.blocked(6144, 6144, 2048, 2048, 1))
        assertThrows(IllegalArgumentException::class.java) { corner.blocked(0, 0, 1, 1, 1) }
    }
    @Test fun ownerExceptionOnlyRemovesBitFour() {
        val g = OriginalGridCollision(1, 1, intArrayOf(7), intArrayOf(13))
        assertTrue(g.blocked(2048, 2048, 0, 0, 4))
        assertFalse(g.blocked(2048, 2048, 0, 0, 4) { it == 13 })
        assertTrue(g.blocked(2048, 2048, 0, 0, 5) { it == 13 })
        assertTrue(g.blocked(2048, 2048, 0, 0, 4) { it == 14 })
    }
    @Test fun occupancyPreservesOtherBitsAndDoesNotMutateOutsideGrid() {
        val g = OriginalGridCollision(2, 1, intArrayOf(0xa3, 0xff))
        g.setOccupant(-1, 0, 1)
        assertFalse(g.dirty)
        assertEquals(0xa3, g.pointMask(0, 0, 255))
        g.setOccupant(4095, 0, 9)
        assertTrue(g.dirty)
        assertEquals(0xa7, g.pointMask(0, 0, 255))
        assertEquals(9, g.occupantAt(0, 0))
        g.setOccupant(4095, 0, null)
        assertEquals(0xa3, g.pointMask(0, 0, 255))
        assertNull(g.occupantAt(0, 0))
        assertEquals(0xff, g.pointMask(1, 0, 255))
    }
}

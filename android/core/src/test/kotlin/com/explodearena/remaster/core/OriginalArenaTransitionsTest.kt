package com.explodearena.remaster.core

import org.junit.Assert.*
import org.junit.Test

class OriginalArenaTransitionsTest {
    private val tiles = intArrayOf(11, 12, 13, 14)

    @Test fun occupiedCellDefersRegeneration() {
        val occupied = OriginalArenaTransitions.regenerate(16, 1, 1, tiles)
        assertEquals(2, occupied.counter)
        assertEquals(0, occupied.flags)
        assertEquals(4, occupied.tiles.size)
        val empty = OriginalArenaTransitions.regenerate(16, 1, 0, tiles)
        assertEquals(0, empty.counter)
        assertEquals(2, empty.flags)
        assertEquals(listOf(0,0,0,0,11,12,13,14), empty.tiles.map { it.value })
    }

    @Test fun visualThresholdAndUnsignedCounter() {
        assertTrue(OriginalArenaTransitions.regenerate(0,92,0,tiles).tiles.isEmpty())
        assertEquals(4, OriginalArenaTransitions.regenerate(0,91,0,tiles).tiles.size)
        assertEquals(listOf(11,12,13,14), OriginalArenaTransitions.regenerate(0,9,0,tiles).tiles.map { it.value })
        assertTrue(OriginalArenaTransitions.regenerate(0,-1,0,tiles).tiles.isEmpty())
    }

    @Test fun scanIsRowMajorAndOwnerSpecific() {
        assertEquals(listOf(0,3,5), OriginalArenaTransitions.ownerDetonationOrder(3,2,intArrayOf(3,0,-1,3,1,3),3))
    }

    @Test fun movingBombTransfersOccupancyAndCountsWithoutMutatingInputs() {
        val flags = IntArray(25); flags[12]=4
        val counts = IntArray(25); counts[12]=1
        val b = OriginalArenaTransitions.MovingBomb(10240,10240,4096,0,1)
        val m = OriginalArenaTransitions.moveBomb(5,5,flags,counts,b,0,2048,18432,2048,18432)
        assertEquals(13,m.cellIndex)
        assertEquals(0,m.flags[12]); assertEquals(4,m.flags[13])
        assertEquals(0,m.counts[12]); assertEquals(1,m.counts[13])
        assertTrue(m.requestDetonation); assertTrue(m.dirty)
        assertEquals(4,flags[12]); assertEquals(1,counts[12])
    }

    @Test fun wallStopsHorizontalAxisButAllowsVerticalAxis() {
        val f = IntArray(25); f[12]=4; f[13]=1
        val c = IntArray(25); c[12]=1
        val m = OriginalArenaTransitions.moveBomb(5,5,f,c,OriginalArenaTransitions.MovingBomb(10240,10240,4096,4096,4),1,2048,18432,2048,18432)
        assertEquals(0,m.bomb.dx); assertEquals(4096,m.bomb.dy)
        assertEquals(17,m.cellIndex); assertEquals(4,m.bomb.counter)
        assertFalse(m.requestDetonation)
    }
}

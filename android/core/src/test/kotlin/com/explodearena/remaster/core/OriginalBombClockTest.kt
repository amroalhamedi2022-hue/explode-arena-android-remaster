package com.explodearena.remaster.core

import org.junit.Assert.*
import org.junit.Test

class OriginalBombClockTest {
    @Test fun countdownRequestsDetonationOnlyOnTransitionToZero() {
        assertEquals(OriginalBombClock.Tick(2, false), OriginalBombClock.advance(3, 0))
        assertEquals(OriginalBombClock.Tick(0, true), OriginalBombClock.advance(1, 0))
        assertEquals(OriginalBombClock.Tick(0, false), OriginalBombClock.advance(0, 0))
        assertEquals(OriginalBombClock.Tick(-2, false), OriginalBombClock.advance(-1, 0))
        assertEquals(OriginalBombClock.Tick(Int.MAX_VALUE, false), OriginalBombClock.advance(Int.MIN_VALUE, 0))
    }
    @Test fun nonzeroGateFreezesCounter() {
        for (gate in listOf(-1, 1, 2, Int.MAX_VALUE)) {
            assertEquals(OriginalBombClock.Tick(1, false), OriginalBombClock.advance(1, gate))
            assertEquals(OriginalBombClock.Tick(-1, false), OriginalBombClock.advance(-1, gate))
            assertEquals(OriginalBombClock.Tick(0, false), OriginalBombClock.advance(0, gate))
        }
    }
    @Test fun stationaryBombCentersSignedRawCoordinates() {
        assertEquals(2048, OriginalBombClock.stationaryCenter(0))
        assertEquals(2048, OriginalBombClock.stationaryCenter(4095))
        assertEquals(6144, OriginalBombClock.stationaryCenter(4096))
        assertEquals(-2048, OriginalBombClock.stationaryCenter(-1))
        assertEquals(Int.MIN_VALUE + 2048, OriginalBombClock.stationaryCenter(Int.MIN_VALUE))
    }
}

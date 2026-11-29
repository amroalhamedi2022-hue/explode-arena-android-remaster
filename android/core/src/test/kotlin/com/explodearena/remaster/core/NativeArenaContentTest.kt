package com.explodearena.remaster.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NativeArenaContentTest {
    @Test fun builtInArenaCreatesAMatchWithoutReadingGameFiles() {
        val stage = NativeArenaContent().stages().single()
        val round = NativeArenaRoundStateFactory.create(stage)
        assertFalse(StageCollision.blocked(stage, round.player.x, round.player.y))
        assertEquals(1, round.opponents.aliveCount)
        assertTrue(round.simulation.place(round.player, otherActors = round.opponents.blockingActors()))

        val initialX = round.player.x
        repeat(12) {
            NativeArenaTick.advance(
                stage, round.player, round.playerVitality, round.opponents,
                round.simulation, round.roundFlow, round.tickClock.nextTick(),
                dx = 1.0, dy = 0.0, hasNextStage = false,
            )
        }
        assertTrue(round.player.x > initialX)
        assertTrue(round.simulation.bombs.isNotEmpty())
    }
}

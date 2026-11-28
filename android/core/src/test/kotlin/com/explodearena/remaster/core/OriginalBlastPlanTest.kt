package com.explodearena.remaster.core

import org.junit.Assert.*
import org.junit.Test

class OriginalBlastPlanTest {
    private fun c(x: Int, y: Int) = OriginalBlastPlan.Cell(x,y)
    @Test fun openGridUsesOrderedCardinalRaysThenCenter() {
        val p = OriginalBlastPlan.compute(5,5,IntArray(25),BooleanArray(25),c(2,2),2,false)
        assertEquals(listOf(c(2,1),c(2,0),c(2,3),c(2,4),c(1,2),c(0,2),c(3,2),c(4,2),c(2,2)),p.spawn)
        assertEquals(p.spawn.dropLast(1),p.touch)
        assertTrue(p.chain.isEmpty())
    }
    @Test fun wallsStopBeforeOrAfterContact() {
        val f = IntArray(49); f[2*7+3]=1; f[4*7+3]=2
        val p = OriginalBlastPlan.compute(7,7,f,BooleanArray(49),c(3,3),3,false)
        assertFalse(c(3,2) in p.spawn); assertTrue(c(3,4) in p.spawn); assertFalse(c(3,5) in p.spawn)
        val passing=OriginalBlastPlan.compute(7,7,f,BooleanArray(49),c(3,3),3,true)
        assertTrue(c(3,6) in passing.spawn); assertFalse(c(3,2) in passing.spawn)
    }
    @Test fun occupiedSoftCellRequestsChainAndSuppressesFinalEndpoint() {
        val f = IntArray(81); val o = BooleanArray(81); f[3*9+4]=2; o[3*9+4]=true
        val p = OriginalBlastPlan.compute(9,9,f,o,c(4,4),3,false)
        assertEquals(listOf(OriginalBlastPlan.Chain(c(4,3),4)),p.chain)
        assertTrue(c(4,2) in p.spawn); assertFalse(c(4,1) in p.spawn)
    }
    @Test fun boundsAreHardStops() {
        val p=OriginalBlastPlan.compute(2,2,IntArray(4),BooleanArray(4),c(0,0),255,false)
        assertEquals(listOf(c(0,1),c(1,0),c(0,0)),p.spawn)
    }
}

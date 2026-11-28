package com.explodearena.remaster.core

import org.junit.Assert.*
import org.junit.Test

class OriginalStageGridTest {
    private fun section(type:Int,fmt:Int,w:Int,h:Int,words:IntArray,ox:Int=0,oy:Int=0): ByteArray {
        val b=ByteArray(52+words.size*2)
        fun u16(p:Int,v:Int){b[p]=v.toByte();b[p+1]=(v shr 8).toByte()}
        fun i32(p:Int,v:Int){u16(p,v);u16(p+2,v shr 16)}
        i32(0,type);i32(4,fmt);i32(12,ox);i32(16,oy)
        u16(40,w);u16(42,h);u16(44,w*8);u16(46,h*8)
        words.forEachIndexed{i,v->u16(52+2*i,v)}
        return b
    }

    @Test fun rawTilesRetainHighBit() {
        val l=OriginalStageGrid.decodeSection(section(2,1,2,2,intArrayOf(0,32768,7,65535)))
        assertArrayEquals(intArrayOf(0,32768,7,65535),l.tiles())
    }

    @Test fun compressedRowsHandleIncrementDecrementConstantAndFooter() {
        // One row: 10,11,12, 20,19, 5,5, 0,0.
        // Footer bytes: first 3 unmarked; next 6 with bit 15.
        val l=OriginalStageGrid.decodeSection(section(1,8193,9,1,intArrayOf(0,8,
            0x9003,10,0xa002,20,0xb002,5,0x8002,0x8603)))
        assertArrayEquals(intArrayOf(10,11,12,32788,32787,32773,32773,32768,32768),l.tiles())
    }

    @Test fun gridUsesTwoByTwoTilesAndRespectsLayerOffsetsAndOddHeight() {
        val base=OriginalStageGrid.decodeSection(section(1,1,4,3,IntArray(12)))
        val soft=OriginalStageGrid.decodeSection(section(2,1,4,3,intArrayOf(0,0,0,0,0,9,0,7,0,0,0,0)))
        val hard=OriginalStageGrid.decodeSection(section(3,1,4,4,intArrayOf(0,0,0,0,0,0,0,0,0,0,0,32768,0,0,0,0),oy=-8))
        val g=OriginalStageGrid.fromLayers(listOf(base,hard,soft))
        assertEquals(2,g.width);assertEquals(1,g.height)
        assertArrayEquals(intArrayOf(2,3),g.flags)
        assertArrayEquals(intArrayOf(0,0,0,9),g.softTiles[0])
        assertArrayEquals(intArrayOf(0,0,0,7),g.softTiles[1])
    }

    @Test fun malformedRunsAndFootersAreRejected() {
        for(words in listOf(intArrayOf(0,2,0x8003,2),intArrayOf(0,2,0x8002,0),intArrayOf(0,3,0x9002,10))) {
            val result=runCatching { OriginalStageGrid.decodeSection(section(1,8193,2,1,words)) }
            assertTrue(result.isFailure)
        }
    }
}

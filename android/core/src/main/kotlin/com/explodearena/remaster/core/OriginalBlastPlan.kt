package com.explodearena.remaster.core

/** Pure blast traversal for a verified raw-flag grid; not a live damage or rendering engine. */
object OriginalBlastPlan {
    data class Cell(val x: Int, val y: Int)
    data class Chain(val cell: Cell, val delayTicks: Int)
    data class Plan(val spawn: List<Cell>, val touch: List<Cell>, val chain: List<Chain>)

    fun compute(width: Int, height: Int, flags: IntArray, occupied: BooleanArray,
                center: Cell, radius: Int, passSoft: Boolean): Plan {
        require(width > 0 && height > 0 && width.toLong() * height == flags.size.toLong())
        require(occupied.size == flags.size && flags.all { it in 0..255 })
        require(center.x in 0 until width && center.y in 0 until height && radius in 1..255)
        val spawn = mutableListOf<Cell>(); val touch = mutableListOf<Cell>(); val chain = mutableListOf<Chain>()
        for ((dx, dy) in listOf(0 to -1, 0 to 1, -1 to 0, 1 to 0)) {
            var endpoint = true
            for (d in 1..radius) {
                val x = center.x.toLong() + d * dx; val y = center.y.toLong() + d * dy
                if (x !in 0L until width.toLong() || y !in 0L until height.toLong()) break
                val c = Cell(x.toInt(), y.toInt()); val i = c.y * width + c.x; val f = flags[i]
                if (f and 1 != 0 || (d == radius && !endpoint)) break
                val stops = f and 2 != 0 && !passSoft && d < radius
                if (stops) endpoint = false
                spawn.add(c); touch.add(c)
                if (occupied[i]) chain.add(Chain(c, 4))
                if (stops && !occupied[i]) break
            }
        }
        spawn.add(center)
        return Plan(spawn, touch, chain)
    }
}

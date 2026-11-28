package com.explodearena.remaster.core

/** Recovered original grid query contract. Coordinates are raw 12-fraction-bit units.
 * Flags and owner exceptions must come from a verified adapter; not the legacy visual-map grid.
 * Out-of-range box queries are rejected, because the original leaf has no bounds checks.
 */
class OriginalGridCollision(val width: Int, val height: Int, flags: IntArray, occupantTokens: IntArray = IntArray(flags.size) { -1 }) {
    init { require(width > 0 && height > 0 && width.toLong() * height == flags.size.toLong()); require(flags.all { it in 0..255 }); require(occupantTokens.size == flags.size && occupantTokens.all { it >= -1 }) }
    private val cellFlags = flags.copyOf()
    private val occupants = occupantTokens.copyOf()
    var dirty: Boolean = false
        private set

    fun pointMask(x: Int, y: Int, mask: Int): Int {
        require(mask in 0..255)
        return if (x !in 0 until width || y !in 0 until height) 3 else cellFlags[y * width + x] and mask
    }

    /** The original samples four corners only, not all interior cells.
     * ignoresOccupant is a pure predicate; no callback side effects are modeled.
     */
    fun blocked(x: Int, y: Int, halfX: Int, halfY: Int, mask: Int,
                ignoresOccupant: ((Int) -> Boolean)? = null): Boolean {
        require(halfX >= 0 && halfY >= 0 && mask in 0..255)
        val left = (x - halfX) shr 12; val right = (x + halfX) shr 12
        val top = (y - halfY) shr 12; val bottom = (y + halfY) shr 12
        require(left in 0 until width && right in 0 until width && top in 0 until height && bottom in 0 until height)
        fun hit(cx: Int, cy: Int): Boolean {
            val i = cy * width + cx
            val owner = occupants[i]
            val effectiveMask = if (owner >= 0 && ignoresOccupant?.invoke(owner) == true) mask and 0xfb else mask
            return (cellFlags[i] and effectiveMask) != 0
        }
        return hit(left, top) || hit(right, top) || hit(left, bottom) || hit(right, bottom)
    }

    /** Occupant token is a native adapter ID, never an original process pointer. */
    fun setOccupant(x: Int, y: Int, token: Int?) {
        require(token == null || token >= 0)
        val cx = x shr 12; val cy = y shr 12
        if (cx !in 0 until width || cy !in 0 until height) return
        val i = cy * width + cx
        occupants[i] = token ?: -1
        cellFlags[i] = if (token == null) cellFlags[i] and 0xfb else cellFlags[i] or 4
        dirty = true
    }

    fun occupantAt(x: Int, y: Int): Int? {
        require(x in 0 until width && y in 0 until height)
        return occupants[y * width + x].takeIf { it >= 0 }
    }
}

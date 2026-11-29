package com.explodearena.remaster.core

import com.badlogic.gdx.Gdx
import com.badlogic.gdx.files.FileHandle
import com.badlogic.gdx.graphics.Pixmap
import com.badlogic.gdx.graphics.Texture

/** Resources for the native engine. The default content has no external file dependencies. */
class NativeArenaContent(private val resolveFile: ((String) -> FileHandle)? = null) {
    fun stages(): List<StageData> {
        val catalog = resolveFile?.invoke("assets/stages.js") ?: return listOf(trainingArena())
        require(catalog.length() in 1L..1_000_000L) { "Invalid stage catalog size" }
        return StageCatalog.parse(catalog.readString("UTF-8"))
    }

    internal fun arena(stage: StageData): Texture {
        val file = resolveFile?.invoke(stage.image)
        if (file != null) return Texture(file)

        return generatedTexture(stage.width, stage.height) {
            for ((y, row) in stage.grid.withIndex()) {
                for ((x, cell) in row.withIndex()) {
                    setColor(when {
                        cell != 0 -> 0x49728AFF
                        (x + y) % 2 == 0 -> 0x182D36FF
                        else -> 0x203742FF
                    })
                    fillRectangle(x * StageCollision.CELL, y * StageCollision.CELL,
                        StageCollision.CELL, StageCollision.CELL)
                }
            }
        }
    }

    internal fun sprite(group: String, index: Int = 0): Texture {
        val name = "assets/sprites/${group}_${index.toString().padStart(3, '0')}.png"
        resolveFile?.invoke(name)?.let { return Texture(it) }
        return generatedTexture(16, 16) {
            val landscapeFlame = group == "g051"
            val verticalFlame = group == "g048"
            setColor(when (group) {
                "g000" -> 0x71E6BCFF
                "g042" -> 0xF0C473FF.toInt()
                else -> 0xFF853DFF.toInt()
            })
            when (group) {
                "g000" -> fillRectangle(3, 3, 10, 10)
                "g042" -> fillCircle(8, 8, 5)
                else -> fillRectangle(
                    if (verticalFlame) 4 else 0, if (landscapeFlame) 4 else 0,
                    if (verticalFlame) 8 else 16, if (landscapeFlame) 8 else 16,
                )
            }
        }
    }

    internal fun sound(name: String) =
        resolveFile?.invoke("assets/sfx/$name.wav")?.let { Gdx.audio.newSound(it) }

    private fun trainingArena(): StageData {
        val columns = 24
        val rows = 16
        return StageData(
            id = 0,
            image = "",
            width = columns * StageCollision.CELL,
            height = rows * StageCollision.CELL,
            obstacleX = 0,
            obstacleY = 0,
            grid = List(rows) { row ->
                IntArray(columns) { column ->
                    val border = row == 0 || row == rows - 1 || column == 0 || column == columns - 1
                    val pillar = row in 6..9 && (column in 7..8 || column in 15..16)
                    if (border || pillar) 1 else 0
                }
            },
            spawns = listOf(Spawn(28.0, 28.0), Spawn(164.0, 100.0)),
        )
    }

    private fun generatedTexture(width: Int, height: Int, draw: Pixmap.() -> Unit): Texture {
        val pixmap = Pixmap(width, height, Pixmap.Format.RGBA8888)
        try {
            pixmap.draw()
            return Texture(pixmap)
        } finally {
            pixmap.dispose()
        }
    }
}

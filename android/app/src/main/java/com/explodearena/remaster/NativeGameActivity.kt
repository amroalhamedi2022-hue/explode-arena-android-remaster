package com.explodearena.remaster

import android.os.Bundle
import com.badlogic.gdx.Gdx
import com.badlogic.gdx.backends.android.AndroidApplication
import com.badlogic.gdx.backends.android.AndroidApplicationConfiguration
import com.explodearena.remaster.core.ExplodeArenaNativeGame
import com.explodearena.remaster.core.NativeArenaContent

class NativeGameActivity : AndroidApplication() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val config = AndroidApplicationConfiguration()
        config.useImmersiveMode = true
        val content = if (BuildConfig.LEGACY_BUNDLED_CONTENT) {
            NativeArenaContent { path -> Gdx.files.internal(path) }
        } else {
            NativeArenaContent()
        }
        initialize(ExplodeArenaNativeGame(content), config)
    }
}

// Plays a recording shipped in the app's assets (audio/<file>, from mobile/assets/audio) for the course's
// listening and pronunciation steps. JS side: src/audio.ts. iOS twin: ios/IBeto/IBetoAudio.m.
package com.ibeto

import android.media.AudioAttributes
import android.media.MediaPlayer
import com.facebook.react.ReactPackage
import com.facebook.react.bridge.NativeModule
import com.facebook.react.bridge.Promise
import com.facebook.react.bridge.ReactApplicationContext
import com.facebook.react.bridge.ReactContextBaseJavaModule
import com.facebook.react.bridge.ReactMethod
import com.facebook.react.uimanager.ViewManager

class AudioModule(context: ReactApplicationContext) : ReactContextBaseJavaModule(context) {
  private var player: MediaPlayer? = null
  private var pending: Promise? = null

  override fun getName() = "IBetoAudio"

  /** Resolves true when the recording played to the end, false when it was stopped or replaced. */
  @Synchronized
  private fun finish(done: Boolean, from: MediaPlayer? = null) {
    if (from != null && from !== player) return
    player?.let {
      runCatching { it.stop() }
      it.release()
    }
    player = null
    pending?.resolve(done)
    pending = null
  }

  @ReactMethod
  fun play(file: String, promise: Promise) {
    finish(false)
    if (file.split('/').any { it == ".." }) {
      promise.reject("audio", "no recording $file in the app")
      return
    }
    val p = MediaPlayer()
    try {
      reactApplicationContext.assets.openFd("audio/$file").use { p.setDataSource(it.fileDescriptor, it.startOffset, it.length) }
      p.setAudioAttributes(
        AudioAttributes.Builder()
          .setUsage(AudioAttributes.USAGE_MEDIA)
          .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
          .build(),
      )
      p.setOnCompletionListener { finish(true, it) }
      p.setOnErrorListener { mp, _, _ ->
        finish(false, mp)
        true
      }
      p.prepare()
      synchronized(this) {
        player = p
        pending = promise
      }
      p.start()
    } catch (e: Exception) {
      p.release()
      promise.reject("audio", e.message ?: "the recording could not be played", e)
    }
  }

  @ReactMethod
  fun stop(promise: Promise) {
    finish(false)
    promise.resolve(null)
  }

  override fun invalidate() {
    finish(false)
    super.invalidate()
  }
}

class AudioPackage : ReactPackage {
  override fun createNativeModules(context: ReactApplicationContext): List<NativeModule> = listOf(AudioModule(context))

  override fun createViewManagers(context: ReactApplicationContext): List<ViewManager<*, *>> = emptyList()
}

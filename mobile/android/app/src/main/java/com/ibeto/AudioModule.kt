// Plays a recording shipped in the app's assets (audio/<file>, from mobile/assets/audio) for the course's
// listening and pronunciation steps; speak() says a flashcard word with the phone's own voice (the packs have no
// per-word recordings). JS side: src/audio.ts. iOS twin: ios/IBeto/IBetoAudio.m.
package com.ibeto

import android.media.AudioAttributes
import android.media.MediaPlayer
import android.speech.tts.TextToSpeech
import java.util.Locale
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
  private var tts: TextToSpeech? = null
  private var ttsReady = false
  private var ttsWaiting: (() -> Unit)? = null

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

  /** Says `text` in `lang` (BCP 47, e.g. "fr-FR") with the system voice; resolves false when there is no voice
   * for that language (or no speech engine). The engine starts on first use. */
  @ReactMethod
  fun speak(text: String, lang: String, promise: Promise) {
    finish(false)
    val say = say@{
      val t = tts
      val locale = Locale.forLanguageTag(lang)
      if (!ttsReady || t == null || t.isLanguageAvailable(locale) < TextToSpeech.LANG_AVAILABLE) {
        promise.resolve(false)
        return@say
      }
      t.language = locale
      t.setSpeechRate(0.85f)
      promise.resolve(t.speak(text, TextToSpeech.QUEUE_FLUSH, null, "word") == TextToSpeech.SUCCESS)
    }
    synchronized(this) {
      if (tts == null) {
        ttsWaiting = say
        tts = TextToSpeech(reactApplicationContext) { status ->
          val run = synchronized(this) {
            ttsReady = status == TextToSpeech.SUCCESS
            ttsWaiting.also { ttsWaiting = null }
          }
          run?.invoke()
        }
        return
      }
      if (!ttsReady && ttsWaiting != null) {
        promise.resolve(false) // still starting with the first word
        return
      }
    }
    say()
  }

  @ReactMethod
  fun stop(promise: Promise) {
    finish(false)
    tts?.stop()
    promise.resolve(null)
  }

  override fun invalidate() {
    finish(false)
    tts?.shutdown()
    tts = null
    super.invalidate()
  }
}

class AudioPackage : ReactPackage {
  override fun createNativeModules(context: ReactApplicationContext): List<NativeModule> = listOf(AudioModule(context))

  override fun createViewManagers(context: ReactApplicationContext): List<ViewManager<*, *>> = emptyList()
}

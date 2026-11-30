import { useEffect, useRef, useState } from 'react';
import { errorKey } from '../services/api';
import { canRecordAudio, recordWav } from '../services/audio';

export const speechLocale = (language) => language === 'hi' ? 'hi-IN' : 'en-IN';
const browserRecognition = () => window.SpeechRecognition || window.webkitSpeechRecognition;

export function useVoice() {
  const [status, setStatus] = useState(null);
  const active = useRef(null);

  function cleanup() {
    const previous = active.current;
    active.current = null;
    previous?.controller.abort();
    window.speechSynthesis?.cancel();
  }

  function cancel() {
    cleanup();
    setStatus(null);
  }

  useEffect(() => () => {
    const previous = active.current;
    active.current = null;
    previous?.controller.abort();
    window.speechSynthesis?.cancel();
  }, []);

  function speak(text, language, onError) {
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance || !text) return false;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = speechLocale(language);
    utterance.rate = 0.9;
    const voices = window.speechSynthesis.getVoices();
    utterance.voice = voices.find((voice) => voice.lang === utterance.lang)
      ?? voices.find((voice) => voice.lang.startsWith(language))
      ?? null;
    utterance.onerror = ({ error }) => {
      if (error !== 'canceled' && error !== 'interrupted') onError?.();
    };
    try {
      window.speechSynthesis.speak(utterance);
      return true;
    } catch {
      return false;
    }
  }

  function start({ language, transcribe, onTranscript, onError }) {
    if (active.current) return;
    window.speechSynthesis?.cancel();
    const controller = new AbortController();
    const capture = { controller, stop: cancel };
    active.current = capture;
    const useServer = transcribe && canRecordAudio();
    const Recognition = browserRecognition();

    function finish(value, error) {
      if (active.current !== capture) return;
      active.current = null;
      controller.abort();
      setStatus(null);
      if (error) onError(error);
      else if (value?.trim()) onTranscript(value.trim());
      else onError('silence');
    }

    function startBrowser() {
      if (!Recognition) {
        finish(null, 'unsupported');
        return;
      }
      let recognition;
      try {
        recognition = new Recognition();
      } catch {
        finish(null, 'voice');
        return;
      }
      let finalText = '';
      let timer;
      recognition.lang = speechLocale(language);
      recognition.interimResults = false;
      recognition.continuous = false;
      capture.stop = () => {
        try { recognition.stop(); } catch { finish(finalText, finalText ? null : 'voice'); }
      };
      controller.signal.addEventListener('abort', () => {
        window.clearTimeout(timer);
        recognition.onend = null;
        recognition.onerror = null;
        recognition.onresult = null;
        try { recognition.abort(); } catch { /* Recording already ended. */ }
      }, { once: true });
      recognition.onresult = (event) => {
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          if (event.results[index].isFinal) {
            finalText += ` ${event.results[index][0].transcript}`;
          }
        }
      };
      recognition.onerror = ({ error }) => {
        const key = error === 'not-allowed' ? 'permission' : error === 'no-speech' ? 'silence' : 'voice';
        finish(null, key);
      };
      recognition.onend = () => finish(finalText);
      try {
        recognition.start();
        setStatus('listening');
        timer = window.setTimeout(() => {
          if (active.current === capture) finish(finalText, finalText ? null : 'silence');
        }, 30_000);
      } catch {
        finish(null, 'voice');
      }
    }

    async function startServer() {
      try {
        capture.stop = cancel;
        setStatus('connecting');
        const recording = await recordWav(controller.signal);
        if (controller.signal.aborted) return;
        capture.stop = recording.stop;
        setStatus('listening');
        const audio = await recording.result;
        controller.signal.throwIfAborted();
        if (!audio) return finish();
        capture.stop = cancel;
        setStatus('transcribing');
        capture.uploading = true;
        const result = await transcribe(audio, controller.signal);
        if (result.simulated) return finish(null, 'unsupported');
        finish(result.transcript);
      } catch (failure) {
        if (controller.signal.aborted) return;
        const speechErrors = {
          no_speech: 'silence', invalid_audio: 'invalidAudio', sensitive_credential: 'speechSecret',
          unsupported_language: 'unsupportedLanguage',
        };
        const providerFailed = failure.code === 'provider_unavailable' ||
          [429, 502, 503, 504].includes(failure.status) || (capture.uploading && failure instanceof TypeError);
        if (Recognition && providerFailed) return finish(null, 'browserRetry');
        const key = ['NotAllowedError', 'SecurityError'].includes(failure.name)
          ? 'permission' : (speechErrors[failure.code] ?? errorKey(failure, 'voice'));
        finish(null, key);
      }
    }

    if (useServer) void startServer();
    else startBrowser();
  }

  return {
    status, start, speak, cancel, stop: () => active.current?.stop(),
    available: !!browserRecognition(), canRecord: canRecordAudio(),
  };
}

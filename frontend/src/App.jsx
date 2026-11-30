import { useEffect, useRef, useState } from 'react';
import { Header } from './components/Controls';
import { useBankingSession } from './hooks/useBankingSession';
import { useVoice } from './hooks/useVoice';
import { assistantReply, copy } from './i18n';
import { Home } from './pages/Home';
import { Journey } from './pages/Journey';
import { api, downloadPdf } from './services/api';
import { DEPOSIT, SERVICES, inputError } from './services/details';

export default function App() {
  const [language, setLanguage] = useState('hi');
  const [home, setHome] = useState(true);
  const [catalog, setCatalog] = useState(SERVICES);
  const [serverSpeech, setServerSpeech] = useState(false);
  const [preferBrowser, setPreferBrowser] = useState(false);
  const [editor, setEditor] = useState(null);
  const [draft, setDraft] = useState('');
  const [localError, setLocalError] = useState(null);
  const [downloadStatus, setDownloadStatus] = useState(false);
  const banking = useBankingSession();
  const voice = useVoice();
  const autoSpeak = useRef(false);
  const panel = useRef(null);
  const screenVersion = useRef(0);
  const text = copy[language];
  const session = banking.session;
  const showHome = home || !session;
  const terminal = ['CANCELLED', 'COMPLETED'].includes(session?.state);

  useEffect(() => {
    const controller = new AbortController();
    api.workflows(controller.signal).then(({ workflows }) => {
      if (!controller.signal.aborted) {
        setCatalog(SERVICES.filter((id) => workflows.some((workflow) => workflow.id === id)));
      }
    }).catch(() => {});
    api.capabilities(controller.signal).then((capability) => {
      if (!controller.signal.aborted) {
        setServerSpeech(capability.available && !capability.simulated && capability.auth === 'session');
      }
    }).catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => { document.documentElement.lang = language; }, [language]);
  useEffect(() => {
    panel.current?.querySelector('h1')?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [showHome, session?.session_id, terminal]);
  useEffect(() => {
    if (!home && !session) {
      screenVersion.current += 1;
      autoSpeak.current = false;
      setHome(true);
      setEditor(null);
      setDraft('');
      setDownloadStatus(false);
    }
  }, [home, session]);

  function clearError() {
    banking.clearError();
    setLocalError(null);
  }

  function clearDraft() {
    setEditor(null);
    setDraft('');
  }

  function goHome(reset = false) {
    screenVersion.current += 1;
    voice.cancel();
    autoSpeak.current = false;
    clearDraft();
    clearError();
    setDownloadStatus(false);
    setHome(true);
    if (reset) banking.reset();
  }

  function changeLanguage(value) {
    voice.cancel();
    clearError();
    setLanguage(value);
  }

  function speakReply(result, force = false) {
    if (result && (force || autoSpeak.current)) {
      const reply = assistantReply(result.assistant_message, result.language);
      if (!voice.speak(reply.text, result.language, () => setLocalError('playback'))) setLocalError('playback');
    }
  }

  async function start(workflow, message, spoken = false) {
    clearError();
    const result = await banking.create(language, workflow, message, spoken);
    if (!result) return;
    voice.cancel();
    autoSpeak.current = spoken;
    clearDraft();
    setDownloadStatus(false);
    setHome(false);
    speakReply(result);
  }

  async function resume() {
    clearError();
    if (await banking.resume()) {
      clearDraft();
      setHome(false);
    }
  }

  async function submit(event) {
    event.preventDefault();
    clearError();
    const failure = inputError(draft);
    if (failure) {
      if (failure === 'secrets') setDraft('');
      setLocalError(failure);
      return;
    }
    const message = draft.trim();
    if (showHome) {
      await start(undefined, message, editor === 'speech');
      return;
    }
    const version = screenVersion.current;
    const spoken = editor === 'speech';
    const result = await banking.message(message, spoken);
    if (version !== screenVersion.current) return;
    if (result) {
      clearDraft();
      if (spoken) autoSpeak.current = true;
      speakReply(result);
    }
  }

  async function action(name, forceSpeech = false) {
    clearError();
    const version = screenVersion.current;
    const result = await banking.action({ action: name });
    if (version !== screenVersion.current) return;
    if (result?.state === 'CANCELLED') {
      clearDraft();
      voice.cancel();
    }
    speakReply(result, forceSpeech);
  }

  async function correct(field, value) {
    clearError();
    const failure = inputError(value, 120);
    if (failure) {
      setLocalError(failure);
      return false;
    }
    const version = screenVersion.current;
    const result = await banking.action({ action: 'CORRECT', field, value: value.trim() });
    if (version !== screenVersion.current) return false;
    speakReply(result);
    return !!result;
  }

  async function transcribe(audio, signal) {
    if (!showHome) return api.transcribe(banking.credentials(), audio, language, signal);
    // Home capture needs a short-lived capability before the intent is known.
    const starter = await api.create({ language, workflow_id: DEPOSIT }, signal);
    const auth = { id: starter.session_id, token: starter.session_token };
    try {
      return await api.transcribe(auth, audio, language, signal);
    } finally {
      void api.action(auth, { action: 'CANCEL' }, AbortSignal.timeout(4000)).catch(() => {});
    }
  }

  function toggleMic() {
    if (voice.status) return voice.stop();
    clearError();
    clearDraft();
    voice.start({
      language,
      transcribe: serverSpeech && !preferBrowser ? transcribe : null,
      onTranscript(value) {
        if (inputError(value, Infinity) === 'secrets') {
          setLocalError('speechSecret');
          return;
        }
        setDraft(value);
        setEditor('speech');
      },
      onError(key) {
        if (key === 'browserRetry') {
          setPreferBrowser(true);
          setLocalError(key);
          return;
        }
        if (key === 'expired' && !showHome) {
          goHome(true);
        } else {
          setEditor('text');
        }
        setLocalError(key);
      },
    });
  }

  function openEditor() {
    voice.cancel();
    clearError();
    setEditor('text');
  }

  async function savePdf() {
    clearError();
    setDownloadStatus(false);
    const version = screenVersion.current;
    const blob = await banking.pdf();
    if (blob && version === screenVersion.current) {
      downloadPdf(blob);
      setDownloadStatus(true);
    }
  }

  const voiceProps = {
    status: voice.status, toggle: toggleMic, available: voice.available || (serverSpeech && voice.canRecord),
  };
  const editorProps = {
    editor, draft, onChange: setDraft, onSubmit: submit,
    onClose() { clearDraft(); clearError(); },
  };
  return (
    <div className={`app-shell ${showHome ? 'app-shell--home' : ''}`} ref={panel}>
      <Header {...{ text, language, changeLanguage }} onBack={showHome ? null : () => goHome()} />
      {showHome ? (
        <Home {...{ text, start, resume, openEditor }} voice={voiceProps} editor={editorProps}
          workflows={catalog} canResume={!!session} pending={banking.pending} error={localError ?? banking.error} />
      ) : (
        <Journey {...{ text, language, session, openEditor, action, correct, savePdf, downloadStatus }}
          voice={voiceProps} editor={editorProps} conversation={banking.conversation} pending={banking.pending}
          error={localError ?? banking.error} review={banking.review} setError={setLocalError} startOver={() => goHome(true)}
          replay={() => speakReply(session, true)} />
      )}
    </div>
  );
}

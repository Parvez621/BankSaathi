import { ChevronDown, ChevronLeft, Keyboard, Landmark, Mic, Send, Square, Volume2, X } from 'lucide-react';

export function Header({ language, changeLanguage, onBack, text }) {
  return (
    <header className="header">
      {onBack && <button className="icon-button back-button" type="button" onClick={onBack} aria-label={text.back}><ChevronLeft /></button>}
      <div className="brand"><Landmark aria-hidden="true" /><span>BankSaathi</span></div>
      <label className="language">
        <span className="sr-only">{text.language}</span>
        <select value={language} onChange={(event) => changeLanguage(event.target.value)}>
          <option value="hi" lang="hi">हिंदी</option>
          <option value="en" lang="en">English</option>
        </select>
        <ChevronDown aria-hidden="true" size={18} />
      </label>
    </header>
  );
}

export function Microphone({ label, status, onClick, disabled, hero = false }) {
  return (
    <button type="button" className={`microphone ${hero ? 'microphone--hero' : ''} ${status === 'listening' ? 'microphone--listening' : ''}`}
      aria-label={label} onClick={onClick} disabled={disabled}>
      {status ? <Square aria-hidden="true" /> : <Mic aria-hidden="true" />}
    </button>
  );
}

export function ConversationControls({ text, voiceStatus, onMic, onKeyboard, onReplay, disabled, editorOpen }) {
  const micLabel = voiceStatus ? text.stop : text.speak;
  return (
    <div className="conversation-controls">
      <div className="control-row">
        <button type="button" className="icon-button utility-control" onClick={onKeyboard} disabled={disabled || !!voiceStatus}
          aria-label={text.keyboard} aria-expanded={editorOpen}><Keyboard aria-hidden="true" /></button>
        <Microphone label={micLabel} status={voiceStatus} onClick={onMic} disabled={disabled} />
        <button type="button" className="icon-button utility-control" onClick={onReplay} disabled={disabled || !!voiceStatus}
          aria-label={text.replay}><Volume2 aria-hidden="true" /></button>
      </div>
      <p className={`voice-caption ${voiceStatus === 'listening' ? 'voice-caption--live' : ''}`} role="status">
        {voiceStatus && voiceStatus === 'listening' && <span className="recording-dot" aria-hidden="true" />}
        {voiceStatus ? text[voiceStatus] : disabled ? text.waiting : text.speak}
      </p>
    </div>
  );
}

export function Editor({ text, editor, draft, onChange, onSubmit, onClose, disabled, home }) {
  const voice = editor === 'speech';
  const label = voice ? text.transcript : home ? text.taskLabel : text.typeLabel;
  return (
    <form className="editor" onSubmit={onSubmit}>
      <div className="editor-heading">
        <label htmlFor="message-draft">{label}</label>
        <button type="button" className="icon-button" onClick={onClose} aria-label={text.close} disabled={disabled}><X size={20} /></button>
      </div>
      {voice && <p id="transcript-hint">{text.transcriptHint}</p>}
      <textarea autoFocus id="message-draft" rows="2" value={draft} onChange={(event) => onChange(event.target.value)}
        placeholder={home ? text.taskPlaceholder : text.typePlaceholder} required maxLength={500}
        autoComplete="off" spellCheck="false" aria-describedby={voice ? 'transcript-hint' : undefined}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
            event.preventDefault();
            event.currentTarget.form.requestSubmit();
          }
        }}
        disabled={disabled} />
      <button type="submit" className="button button--primary" disabled={disabled || !draft.trim()}>
        <Send aria-hidden="true" size={18} />{disabled ? text.waiting : text.send}
      </button>
    </form>
  );
}

export function Notice({ text, error }) {
  if (!error) return null;
  return <p className="notice" role="alert">{text.errors[error]}</p>;
}

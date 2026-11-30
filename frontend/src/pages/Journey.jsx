import { AudioLines, Check, ChevronLeft, ChevronRight, CircleAlert, Download, Landmark, RotateCcw, Volume2 } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { ConversationControls, Editor, Notice } from '../components/Controls';
import { DepositDetails, DepositReview } from '../components/DepositDetails';
import { DEBIT, DEPOSIT, PASSBOOK } from '../services/details';
import { serviceIcons } from './Home';

function Progress({ steps, session }) {
  const stage = session.state === 'COMPLETED' ? 2
    : session.requires_confirmation && !session.missing_fields.length ? 1 : 0;
  return (
    <ol className="progress">
      {steps.map((step, index) => (
        <li key={step} className={`progress-step ${index <= stage ? 'progress-step--active' : ''}`}
          aria-current={stage === index ? 'step' : undefined}>
          <span className="progress-dot" aria-hidden="true">{(stage === 2 || index < stage) && <Check size={14} strokeWidth={3} />}</span>
          <span>{step}</span>
        </li>
      ))}
    </ol>
  );
}

function Chat({ messages, label, compact }) {
  const log = useRef(null);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [messages]);
  return (
    <div className={`chat ${compact ? 'chat--compact' : ''}`} ref={log} role="log" aria-live="polite" aria-label={label} tabIndex="0">
      {messages.map(({ role, text, language, spoken }, index) => (
        <div className={`chat-message chat-message--${role}`} key={`${index}-${role}`}>
          {role === 'assistant' && <span className="chat-avatar"><Landmark size={21} aria-hidden="true" /></span>}
          <p lang={language}>
            {role === 'user' && spoken && <AudioLines size={20} aria-hidden="true" />}
            {text}
          </p>
        </div>
      ))}
    </div>
  );
}

function Completion({ text, session, language, pending, savePdf, startOver, downloadStatus }) {
  return (
    <div className="completion">
      <section className="success-panel" aria-labelledby="success-title">
        <span className="success-icon"><Check aria-hidden="true" size={32} strokeWidth={2.8} /></span>
        <h2 id="success-title">{text.success}</h2>
        <p>{text.successNote}</p>
      </section>
      <DepositDetails text={text} fields={session.fields} language={language} />
      <p className="prototype-note">{text.prototype}</p>
      <div className="completion-actions">
        <button type="button" className="button button--primary" onClick={savePdf} disabled={!!pending}>
          <Download aria-hidden="true" size={22} />{pending === 'pdf' ? text.downloading : text.download}
        </button>
        <button type="button" className="button button--outline" onClick={startOver} disabled={!!pending}>
          <RotateCcw aria-hidden="true" size={20} />{text.newTask}
        </button>
      </div>
      <p className="download-status" role="status">{downloadStatus ? text.downloaded : ''}</p>
    </div>
  );
}

function Passbook({ text, session, latest, pending, action }) {
  const step = session.current_step;
  return (
    <>
      <section className="instruction-card" aria-live="polite">
        <span className="instruction-icon"><Landmark aria-hidden="true" size={24} /></span>
        <h2>{text.passSteps[step]}</h2>
        <p lang={latest.language}>{latest.text}</p>
      </section>
      <div className="passbook-actions">
        <button type="button" className="button button--outline" onClick={() => action('BACK')} disabled={!!pending || step === 'intro'}>
          <ChevronLeft aria-hidden="true" size={20} />{text.previous}
        </button>
        <button type="button" className="button button--primary" onClick={() => action('NEXT')} disabled={!!pending || step === 'staff_help'}>
          {text.next}<ChevronRight aria-hidden="true" size={20} />
        </button>
        <button type="button" className="button button--outline" onClick={() => action('REPEAT', true)} disabled={!!pending}>
          <Volume2 aria-hidden="true" size={20} />{text.repeat}
        </button>
        <button type="button" className="button button--outline" onClick={() => action('MACHINE_ERROR')} disabled={!!pending || step === 'staff_help'}>
          <CircleAlert aria-hidden="true" size={20} />{text.machineError}
        </button>
      </div>
    </>
  );
}

export function Journey({ text, session, conversation, language, pending, error, voice, editor,
  openEditor, replay, action, review, correct, setError, startOver, savePdf, downloadStatus }) {
  const deposit = session.workflow_id === DEPOSIT;
  const passbook = session.workflow_id === PASSBOOK;
  const completed = session.state === 'COMPLETED';
  const cancelled = session.state === 'CANCELLED';
  const terminal = completed || cancelled;
  const Icon = serviceIcons[session.workflow_id];
  const title = session.workflow_id === DEBIT ? text.debit : text.workflows[session.workflow_id][0];
  const latest = conversation.at(-1);
  const controlsBusy = !!pending || !!voice.status || !!editor.editor;
  return (
    <main className="journey">
      <div className="journey-title">
        <span className={`service-icon service-icon--${session.workflow_id}`}><Icon aria-hidden="true" /></span>
        <div><h1 tabIndex="-1">{title}</h1>{!deposit && <p>{text.simulation}</p>}</div>
      </div>
      {deposit && !cancelled && <Progress steps={text.steps} session={session} />}
      <Notice text={text} error={error} />
      {session.language !== language && <p className="voice-note">{text.sessionLanguage}</p>}
      {deposit && completed && <Completion {...{ text, session, language, pending, savePdf, startOver, downloadStatus }} />}
      {terminal && (!deposit || cancelled) && (
        <section className="instruction-card" aria-live="polite">
          <h2>{cancelled ? text.cancelled : text.finished}</h2>
          <p lang={latest.language}>{latest.text}</p>
          <button type="button" className="button button--outline" onClick={startOver}>{text.newTask}</button>
        </section>
      )}
      {!terminal && (
        <>
          {deposit && <Chat messages={conversation} label={text.chat} compact={session.requires_confirmation} />}
          {deposit && session.requires_confirmation && (
            <DepositReview {...{ session, text, language, action, review, correct, setError }} pending={controlsBusy} />
          )}
          {passbook && <Passbook {...{ text, session, latest, action }} pending={controlsBusy} />}
          {!deposit && !passbook && <section className="instruction-card"><p lang={latest.language}>{latest.text}</p></section>}
          <div className="journey-controls">
            {editor.editor && <Editor {...editor} text={text} disabled={!!pending || !!voice.status} />}
            <ConversationControls text={text} voiceStatus={voice.status} onMic={voice.toggle} onKeyboard={openEditor}
              onReplay={replay} disabled={!!pending || !!editor.editor} editorOpen={!!editor.editor} />
            <div className="journey-footer">
              <p>{text.safety}</p>
              <button type="button" className="text-button" onClick={() => action('CANCEL')} disabled={controlsBusy}>{text.cancel}</button>
            </div>
          </div>
        </>
      )}
    </main>
  );
}

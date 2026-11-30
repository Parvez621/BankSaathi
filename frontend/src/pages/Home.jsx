import { Banknote, BookOpen, ChevronRight, Keyboard, LayoutGrid, RotateCcw, ShieldCheck } from 'lucide-react';
import { Editor, Microphone, Notice } from '../components/Controls';
import { DEBIT, DEPOSIT, PASSBOOK } from '../services/details';

export const serviceIcons = { [DEPOSIT]: Banknote, [PASSBOOK]: BookOpen, [DEBIT]: LayoutGrid };

export function Home({ text, start, resume, canResume, workflows, pending, error, voice, editor, openEditor }) {
  const mode = voice.status;
  return (
    <main className="home">
      <div className="home-intro">
        <h1 tabIndex="-1">{text.title}</h1>
        <p>{text.subtitle}</p>
      </div>
      <section className="voice-hero" aria-label={text.startVoice}>
        <div className="voice-wave" aria-hidden="true" />
        <Microphone hero label={mode ? text.stop : text.startVoice} status={mode}
          onClick={voice.toggle} disabled={!!pending || !!editor.editor} />
        <p className={`hero-caption ${mode === 'listening' ? 'voice-caption--live' : ''}`} role="status">
          {mode === 'listening' && <span className="recording-dot" aria-hidden="true" />}
          {mode ? text[mode] : text.startVoice}
        </p>
        {!editor.editor && (
          <button type="button" className="text-button" onClick={openEditor} disabled={!!pending || !!mode}>
            <Keyboard aria-hidden="true" size={18} />{text.typeTask}
          </button>
        )}
      </section>
      <Notice text={text} error={error} />
      {editor.editor && <Editor {...editor} home text={text} disabled={!!pending} />}
      {!error && !mode && !voice.available && <p className="voice-note">{text.errors.unsupported}</p>}
      <div className="divider"><span>{text.choose}</span></div>
      <div className="service-list" aria-busy={!!pending}>
        {workflows.map((id) => {
          const Icon = serviceIcons[id];
          const [title, description] = text.workflows[id];
          return (
            <button className="service-card" type="button" key={id} onClick={() => start(id)} disabled={!!pending || !!mode}>
              <span className={`service-icon service-icon--${id}`}><Icon aria-hidden="true" /></span>
              <span className="service-copy"><strong>{title}</strong><span>{description}</span></span>
              <ChevronRight className="service-chevron" size={20} aria-hidden="true" />
            </button>
          );
        })}
        {canResume && (
          <button className="button button--outline" type="button" disabled={!!pending || !!mode} onClick={resume}>
            <RotateCcw size={18} aria-hidden="true" />{text.resume}
          </button>
        )}
      </div>
      {pending && <p className="voice-note" role="status">{text.waiting}</p>}
      <div className="home-footer">
        <p><ShieldCheck aria-hidden="true" size={17} />{text.safety}</p>
        <p>{text.voicePrivacy}</p>
      </div>
    </main>
  );
}

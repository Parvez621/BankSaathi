import { Check, Eye, EyeOff, Pencil } from 'lucide-react';
import { useState } from 'react';
import { FIELDS, amountWords, formatAmount } from '../services/details';

export function DepositDetails({ text, fields, language, review, busy, title = text.detail }) {
  const [fullNumber, setFullNumber] = useState(null);
  async function reveal() {
    if (fullNumber) {
      setFullNumber(null);
    } else {
      const response = await review();
      if (response?.account_number) setFullNumber(response.account_number);
    }
  }
  return (
    <section className="details-card" aria-label={title}>
      <h2>{title}</h2>
      <dl>
        {FIELDS.map((field) => (
          <div className="detail-row" key={field}>
            <dt>{text.fields[field]}</dt>
            <dd>{field === 'amount' ? formatAmount(fields[field], language)
              : field === 'account_number' ? (fullNumber ?? fields[field] ?? '—') : (fields[field] ?? '—')}</dd>
          </div>
        ))}
        <div className="detail-row detail-row--words"><dt>{text.words}</dt><dd>{amountWords(fields.amount, language)}</dd></div>
      </dl>
      {review && fields.account_number && (
        <button type="button" className="text-button reveal-button" disabled={busy} onClick={reveal} aria-expanded={!!fullNumber}>
          {fullNumber ? <EyeOff size={18} aria-hidden="true" /> : <Eye size={18} aria-hidden="true" />}
          {fullNumber ? text.hideAccount : text.showAccount}
        </button>
      )}
    </section>
  );
}

export function DepositReview({ session, text, language, pending, action, review, correct, setError }) {
  const [editing, setEditing] = useState(false);
  const [field, setField] = useState('amount');
  const [value, setValue] = useState('');

  async function submit(event) {
    event.preventDefault();
    setError(null);
    if (await correct(field, value)) {
      setEditing(false);
      setValue('');
    }
  }

  return (
    <div className="review">
      <DepositDetails key={session.review_revision} fields={session.fields} text={text}
        language={language} title={text.review} review={review} busy={!!pending} />
      <p className="prototype-note">{text.prototype}</p>
      {editing ? (
        <form className="correction-form" onSubmit={submit}>
          <label>{text.field}<select value={field} onChange={(event) => { setField(event.target.value); setValue(''); }}>
            {FIELDS.map((item) => <option key={item} value={item}>{text.fields[item]}</option>)}
          </select></label>
          <label>{text.value}<input autoFocus value={value} onChange={(event) => setValue(event.target.value)}
            maxLength={120} required autoComplete="off" spellCheck="false"
            inputMode={field === 'account_number' ? 'numeric' : field === 'amount' ? 'decimal' : 'text'} /></label>
          <div className="button-pair">
            <button type="submit" className="button button--primary" disabled={!!pending || !value.trim()}>{text.save}</button>
            <button type="button" className="button button--outline" onClick={() => { setEditing(false); setValue(''); }} disabled={!!pending}>{text.close}</button>
          </div>
        </form>
      ) : (
        <div className="button-pair">
          <button type="button" className="button button--primary" onClick={() => action('CONFIRM')} disabled={!!pending}>
            <Check aria-hidden="true" size={20} />{text.confirm}
          </button>
          <button type="button" className="button button--outline" onClick={() => setEditing(true)} disabled={!!pending}>
            <Pencil aria-hidden="true" size={18} />{text.correct}
          </button>
        </div>
      )}
    </div>
  );
}

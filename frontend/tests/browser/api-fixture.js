import { expect } from '@playwright/test';

export const id = '82adcd3f-cbef-4c1e-bca2-027f1b759936';
export const token = 'fake-browser-test-session-token';
const deposit = 'deposit-slip-demo';
const passbook = 'passbook-update-demo';
const debit = 'debit-card-demo';
const empty = { amount: null, account_holder: null, account_number: null };

export async function mockApi(page, options = {}) {
  let session;
  const calls = [];
  const actions = [];
  const backendMessage = {
    amount: 'How many rupees would you like to deposit?',
    account_holder: "Enter the fictional account holder's name.",
    account_number: 'Enter a synthetic demo account number.',
    confirmation: 'Please confirm your details.',
    intro: 'Passbook simulation. Practice a visit using a fictional passbook.',
    practice: 'Simulation: imagine arriving at the passbook kiosk.',
    result: 'The practice update is shown as successful.',
    staff_help: 'At a real branch, ask bank staff for help.',
  };
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const body = request.postData();
    calls.push(path);
    if (path === '/api/workflows') return route.fulfill({ json: { workflows: [deposit, passbook, debit].map((id) => ({ id })) } });
    if (path === '/api/speech/capabilities') {
      return route.fulfill({ json: { available: !!options.serverSpeech, simulated: false, auth: options.serverSpeech ? 'session' : 'unavailable' } });
    }
    if (path === '/api/intents') {
      const input = JSON.parse(body);
      return route.fulfill({ json: { workflow_id: /deposit|जमा/.test(input.message) ? deposit : null } });
    }
    if (path === '/api/sessions') {
      if (options.unavailable) return route.fulfill({ status: 503, json: { detail: 'internal-only error' } });
      if (options.delay) await new Promise((resolve) => setTimeout(resolve, options.delay));
      const input = JSON.parse(body);
      const workflow = input.workflow_id;
      const current = workflow === passbook ? 'intro' : input.message ? 'account_holder' : 'amount';
      const language = input.language;
      session = {
        review_revision: 1, session_id: id, workflow_id: workflow, state: input.message ? 'COLLECTING' : 'CREATED', language,
        current_step: current,
        assistant_message: language === 'hi' && current === 'amount'
          ? 'Aap kitne rupaye jama karna chahte hain?' : backendMessage[current],
        fields: workflow === deposit ? { ...empty, amount: input.message ? '5000.00' : null } : {},
        missing_fields: workflow === deposit ? Object.keys(empty).slice(input.message ? 1 : 0) : [],
        requires_confirmation: false, simulation: true,
      };
      return route.fulfill({ status: 201, json: { ...session, session_token: token } });
    }
    expect(request.headers().authorization).toBe(`Bearer ${token}`);
    if (options.expired) return route.fulfill({ status: options.expired, json: { detail: 'Session unavailable' } });
    if (path === '/api/speech/transcribe') {
      expect(request.headers()['x-session-id']).toBe(id);
      const multipart = request.postDataBuffer();
      const header = multipart.indexOf('RIFF');
      expect(header).toBeGreaterThan(0);
      expect(multipart.toString('ascii', header + 8, header + 12)).toBe('WAVE');
      expect(multipart.readUInt16LE(header + 22)).toBe(1);
      expect(multipart.readUInt32LE(header + 24)).toBe(16000);
      expect(multipart.readUInt16LE(header + 34)).toBe(16);
      expect(multipart.toString('latin1')).toContain('name="language"');
      return route.fulfill({ json: { transcript: 'मुझे पाँच हज़ार रुपये जमा करने हैं', language: 'hi', requires_confirmation: true, simulated: false } });
    }
    if (path.endsWith('/review')) return route.fulfill({ json: { review_revision: session.review_revision, account_number: '9999001234' } });
    if (path.endsWith('/generate')) {
      expect(body).toBeNull();
      expect(session.state).toBe('COMPLETED');
      return route.fulfill({ contentType: 'application/pdf', body: '%PDF-1.5' });
    }
    if (path.endsWith('/message')) {
      const { message } = JSON.parse(body);
      const field = session.current_step;
      session.fields[field] = field === 'account_number' ? '••••1234'
        : field === 'amount' ? `${message}.00` : message;
      session.missing_fields = Object.keys(session.fields).filter((key) => !session.fields[key]);
      session.requires_confirmation = !session.missing_fields.length;
      session.current_step = session.missing_fields[0] || 'confirmation';
      session.state = session.requires_confirmation ? 'AWAITING_CONFIRMATION' : 'COLLECTING';
      session.assistant_message = backendMessage[session.current_step];
    }
    if (path.endsWith('/action')) {
      const action = JSON.parse(body);
      actions.push(action);
      if (action.action === 'CORRECT') session.fields[action.field] = `${action.value}.00`;
      if (action.action === 'CONFIRM') {
        session.state = 'COMPLETED';
        session.requires_confirmation = false;
      }
      if (action.action === 'CANCEL') {
        session.state = 'CANCELLED';
        session.assistant_message = 'Session cancelled.';
      }
      if (session.workflow_id === passbook && session.state !== 'CANCELLED') {
        session.state = 'COLLECTING';
        if (action.action === 'NEXT') session.current_step = 'practice';
        if (action.action === 'MACHINE_ERROR') session.current_step = 'staff_help';
        if (action.action === 'BACK') session.current_step = 'practice';
        session.assistant_message = backendMessage[session.current_step];
      }
    }
    return route.fulfill({ json: session });
  });
  return { calls, actions };
}

export async function showEnglish(page) {
  await page.getByRole('combobox').selectOption('en');
}

export async function sendReply(page, reply) {
  await page.getByRole('button', { name: 'Type a reply' }).click();
  await page.getByRole('textbox', { name: 'Your reply' }).fill(reply);
  await page.getByRole('button', { name: 'Send', exact: true }).click();
}

import { test, expect } from '@playwright/test';
import { mockApi, showEnglish } from './api-fixture.js';

async function browserSpeech(page, outcome) {
  await page.addInitScript((mode) => {
    window.webkitSpeechRecognition = undefined;
    if (mode === 'unsupported') {
      window.SpeechRecognition = undefined;
      return;
    }
    window.speechSynthesis.speak = (utterance) => {
      window.lastSpoken = { text: utterance.text, lang: utterance.lang };
    };
    window.SpeechRecognition = class {
      start() {
        window.requestedSpeechLocale = this.lang;
        this.timer = setTimeout(() => {
          if (mode === 'denied') this.onerror?.({ error: 'not-allowed' });
          if (mode === 'silence') this.onerror?.({ error: 'no-speech' });
          if (mode === 'success') {
            const result = [{ transcript: 'मुझे चार हज़ार रुपये जमा करने हैं' }];
            result.isFinal = true;
            this.onresult?.({ resultIndex: 0, results: [result] });
            this.onend?.();
          }
        }, 350);
      }
      stop() { clearTimeout(this.timer); this.onend?.(); }
      abort() { clearTimeout(this.timer); }
    };
  }, outcome);
}

test('uses the browser without a server provider, reviews transcript and plays the backend reply', async ({ page }) => {
  const { calls } = await mockApi(page);
  await browserSpeech(page, 'success');
  await page.goto('/');
  await page.getByRole('button', { name: 'बोलना शुरू करें', exact: true }).click();
  await expect(page.getByRole('button', { name: 'रिकॉर्डिंग रोकें' })).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'अपनी बोली गई बात जाँचें' })).toHaveValue('मुझे चार हज़ार रुपये जमा करने हैं');
  expect(calls).not.toContain('/api/intents');
  expect(calls).not.toContain('/api/sessions');
  await page.getByRole('textbox', { name: 'अपनी बोली गई बात जाँचें' }).fill('मुझे पाँच हज़ार रुपये जमा करने हैं');
  await page.getByRole('button', { name: 'भेजें', exact: true }).click();
  await expect(page.getByRole('log')).toContainText('मुझे पाँच हज़ार रुपये जमा करने हैं');
  await expect.poll(() => page.evaluate(() => window.lastSpoken?.lang)).toBe('hi-IN');
  expect(await page.evaluate(() => window.requestedSpeechLocale)).toBe('hi-IN');
  expect(calls).not.toContain('/api/speech/transcribe');
  await page.evaluate(() => { window.lastSpoken = null; });
  await page.getByRole('button', { name: 'जवाब फिर से सुनें' }).click();
  await expect.poll(() => page.evaluate(() => window.lastSpoken?.text)).toContain('fictional account holder');
});

for (const [mode, message] of [
  ['denied', 'Microphone access was denied'],
  ['unsupported', 'Speech recognition is unavailable'],
  ['silence', 'No speech was recognized'],
]) {
  test(`keeps a text fallback when browser speech is ${mode}`, async ({ page }) => {
    const { calls } = await mockApi(page);
    await browserSpeech(page, mode);
    await page.goto('/');
    await showEnglish(page);
    await page.getByRole('button', { name: 'Start speaking', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText(message);
    await expect(page.getByRole('textbox', { name: 'What would you like to do?' })).toBeEditable();
    expect(calls).not.toContain('/api/speech/transcribe');
  });
}

test('uploads converted microphone audio with the real-provider capability and requires review', async ({ page, context }) => {
  const { calls, actions } = await mockApi(page, { serverSpeech: true });
  await browserSpeech(page, 'unsupported');
  await context.grantPermissions(['microphone']);
  await page.goto('/');
  await expect.poll(() => calls.includes('/api/speech/capabilities')).toBe(true);
  await expect(page.getByText(/इस ब्राउज़र में आवाज़ पहचान उपलब्ध नहीं है/)).toHaveCount(0);
  await page.getByRole('button', { name: 'बोलना शुरू करें', exact: true }).click();
  await expect(page.getByText('सुन रहे हैं…', { exact: true })).toBeVisible();
  // Wait for the fake-device microphone to produce a complete MediaRecorder chunk.
  await page.waitForTimeout(550);
  await page.getByRole('button', { name: 'रिकॉर्डिंग रोकें' }).click();
  await expect(page.getByRole('textbox', { name: 'अपनी बोली गई बात जाँचें' })).toHaveValue('मुझे पाँच हज़ार रुपये जमा करने हैं');
  expect(calls).toContain('/api/speech/transcribe');
  expect(calls).not.toContain('/api/intents');
  await expect.poll(() => actions.some(({ action }) => action === 'CANCEL')).toBe(true);
});


for (const [status, code] of [[503, 'provider_unavailable'], [422, 'sensitive_credential']]) {
  test('handles server speech error ' + code, async ({ page, context }) => {
    await mockApi(page, { serverSpeech: true });
    await browserSpeech(page, 'success');
    let uploads = 0;
    await page.route('**/api/speech/transcribe', (route) => {
      uploads++;
      return route.fulfill({ status, json: { detail: { code } } });
    });
    await context.grantPermissions(['microphone']);
    await page.goto('/');
    await showEnglish(page);
    await page.getByRole('button', { name: 'Start speaking', exact: true }).click();
    const stop = page.getByRole('button', { name: /Stop recording/i });
    await expect(stop).toBeVisible();
    await page.waitForTimeout(600);
    await stop.click();
    const alert = page.getByRole('alert');
    if (status === 503) {
      await expect(alert).toContainText('Tap the microphone');
      expect(await page.evaluate(() => window.requestedSpeechLocale)).toBeUndefined();
      await page.getByRole('button', { name: 'Start speaking', exact: true }).click();
      await expect(page.getByRole('textbox')).toHaveValue('मुझे चार हज़ार रुपये जमा करने हैं');
      expect(await page.evaluate(() => window.requestedSpeechLocale)).toBe('en-IN');
    } else {
      await expect(alert).toHaveText('Never share your OTP, PIN, CVV, or banking password.');
      await expect(page.getByRole('textbox')).toHaveValue('');
    }
    expect(uploads).toBe(1);
  });
}

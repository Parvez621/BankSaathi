import { expect, test } from '@playwright/test';
import { execFileSync } from 'node:child_process';

async function reply(page, value) {
  await page.getByRole('button', { name: 'कीबोर्ड से लिखें' }).click();
  const input = page.getByRole('textbox', { name: 'अपना जवाब लिखें' });
  await input.fill(value);
  await input.press('Enter');
  await expect(input).toHaveCount(0);
}

test('keyless Hindi opening, correction and confirmed PDF against FastAPI', async ({ page, request }, info) => {
  let creations = 0;
  page.on('request', (req) => {
    if (req.method() === 'POST' && new URL(req.url()).pathname === '/api/sessions') creations++;
  });
  const capabilities = await request.get('/api/speech/capabilities');
  expect(await capabilities.json()).toMatchObject({ available: false, auth: 'unavailable' });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/');
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: info.outputPath('01-home.png'), fullPage: true });
  await page.getByRole('button', { name: 'अपनी ज़रूरत लिखें' }).click();
  await page.getByRole('textbox', { name: 'आप क्या करना चाहते हैं?' }).fill('Mujhe paanch hazaar rupaye jama karne hain.');
  const created = page.waitForResponse((res) =>
    res.request().method() === 'POST' && new URL(res.url()).pathname === '/api/sessions');
  await page.getByRole('button', { name: 'भेजें', exact: true }).click();
  const session = await (await created).json();
  await expect(page.getByRole('log')).toContainText('काल्पनिक खाताधारक');
  await page.screenshot({ path: info.outputPath('02-conversation.png'), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await reply(page, 'Asha Demo');
  await reply(page, '9999001234');
  let details = page.getByRole('region', { name: 'जमा विवरण जाँचें' });
  await expect(details).toContainText('₹5,000');
  await expect(details).toContainText('पाँच हज़ार रुपये');
  await expect(details).toContainText('••••1234');
  await expect(page.getByRole('button', { name: /PDF/ })).toHaveCount(0);
  const endpoint = '/api/sessions/' + session.session_id;
  expect((await request.get(endpoint + '/review')).status()).toBe(401);
  const correction = await request.post(endpoint + '/action', {
    headers: { Authorization: 'Bearer ' + session.session_token },
    data: { action: 'CORRECT', field: 'account_holder', value: 'Asha Test' },
  });
  expect(correction.ok()).toBe(true);
  await page.getByRole('button', { name: 'पुष्टि करें', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('विवरण बदल गए');
  await expect(details).toContainText('Asha Test');
  await expect(page.getByRole('button', { name: /PDF/ })).toHaveCount(0);
  await reply(page, '5000 nahi, 6000.');
  await expect(details).toContainText('₹6,000');
  await expect(details).toContainText('छह हज़ार रुपये');
  await page.screenshot({ path: info.outputPath('03-review-mobile.png'), fullPage: true });
  await page.getByRole('button', { name: 'पुष्टि करें', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'जमा पर्ची तैयार है!' })).toBeVisible();
  await expect(page.getByRole('region', { name: 'जमा विवरण', exact: true })).toContainText('₹6,000');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'जमा पर्ची (PDF) डाउनलोड करें' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toBe('banksaathi-deposit-slip.pdf');
  const path = await file.path();
  const extracted = execFileSync(process.env.BANKSAATHI_PYTHON || 'python', [
    '-c', 'import sys; from pypdf import PdfReader; print(PdfReader(sys.argv[1]).pages[0].extract_text())', path,
  ], { encoding: 'utf8' });
  expect(creations).toBe(1);
  expect(extracted).toContain('Asha Test');
  expect(extracted).toContain('INR 6,000.00');
  expect(extracted).toContain('Six thousand rupees only');
  expect(extracted).toContain('9999001234');
  expect(extracted).not.toContain('5,000');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.screenshot({ path: info.outputPath('04-completion-mobile.png'), fullPage: true });
  await page.getByRole('button', { name: 'नई सेवा शुरू करें' }).click();
  await expect(page.getByRole('heading', { name: 'आपका बैंकिंग साथी' })).toBeVisible();
});

test('real passbook API accepts Hindi commands and restores the current step', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: /पासबुक सहायता/ }).click();
  await expect(page.getByRole('heading', { name: 'शुरुआत', exact: true })).toBeVisible();
  await reply(page, 'आगे');
  await expect(page.getByRole('heading', { name: 'अभ्यास', exact: true })).toBeVisible();
  await reply(page, 'मशीन खराब है');
  await expect(page.getByRole('heading', { name: 'बैंक कर्मचारी से मदद' })).toBeVisible();
  await page.getByRole('button', { name: 'पिछला कदम' }).click();
  await expect(page.getByRole('heading', { name: 'अभ्यास', exact: true })).toBeVisible();
  await reply(page, 'आगे');
  await expect(page.getByRole('heading', { name: 'अभ्यास का परिणाम' })).toBeVisible();
  await page.getByRole('button', { name: 'आगे बढ़ें' }).click();
  await expect(page.getByRole('heading', { name: 'अभ्यास पूरा हुआ' })).toBeVisible();
});

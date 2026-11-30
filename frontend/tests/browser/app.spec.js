import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mockApi, sendReply, showEnglish, token } from './api-fixture.js';

const deposit = (page) => page.getByRole('button', { name: /Cash deposit/ });

test('renders Hindi home, switches to English, and is navigable by keyboard', async ({ page }) => {
  const fixture = await mockApi(page);
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'आपका बैंकिंग साथी' })).toBeVisible();
  await expect(page.getByRole('button', { name: /नकद जमा/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /पासबुक सहायता/ })).toBeVisible();
  await expect(page.getByRole('button', { name: /अन्य बैंकिंग सेवाएँ/ })).toBeVisible();
  await showEnglish(page);
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.getByRole('heading', { name: 'Your banking companion' })).toBeVisible();
  await page.getByRole('button', { name: 'Type what you need' }).focus();
  await page.keyboard.press('Tab');
  await expect(deposit(page)).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('log')).toContainText('How many rupees');
  expect(fixture.calls).toContain('/api/sessions');
  await expect(page.locator('[aria-current="step"]')).toHaveText('Details');
});

test('progresses through deposit, hides account input, corrects, confirms and downloads with bearer', async ({ page }) => {
  const { actions, calls } = await mockApi(page);
  await page.goto('/');
  await showEnglish(page);
  await deposit(page).click();
  await sendReply(page, '5000');
  await expect(page.getByRole('log')).toContainText('fictional account holder');
  await sendReply(page, 'Asha Demo');
  await sendReply(page, '9999001234');
  await expect(page.getByRole('heading', { name: 'Review deposit details' })).toBeVisible();
  await expect(page.locator('[aria-current="step"]')).toHaveText('Review');
  await expect(page.locator('body')).not.toContainText('9999001234');
  await page.getByRole('button', { name: 'Show full account number' }).click();
  await expect(page.getByRole('region', { name: 'Review deposit details' })).toContainText('9999001234');
  await page.getByRole('button', { name: 'Hide account number' }).click();
  await expect(page.locator('body')).not.toContainText('9999001234');
  expect(calls.some((path) => path.includes('/forms/'))).toBe(false);
  await page.getByRole('button', { name: 'Correct details' }).click();
  await page.getByRole('textbox', { name: 'Corrected detail' }).fill('6000');
  await page.getByRole('button', { name: 'Send correction' }).click();
  await expect(page.getByRole('region', { name: 'Review deposit details' })).toContainText('₹6,000');
  await expect(page.getByRole('region', { name: 'Review deposit details' })).toContainText('six thousand rupees');
  expect(actions).toContainEqual({ action: 'CORRECT', field: 'amount', value: '6000' });
  await page.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Your deposit slip is ready!' })).toBeVisible();
  const downloading = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download deposit slip (PDF)' }).click();
  expect((await downloading).suggestedFilename()).toBe('banksaathi-deposit-slip.pdf');
  expect(actions).toContainEqual({ action: 'CONFIRM', review_revision: 1 });
  const storage = await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }));
  expect(storage).not.toContain(token);
  expect(page.url()).not.toContain(token);
  await page.getByRole('button', { name: 'Start a new service' }).click();
  await expect(page.getByRole('heading', { name: 'Your banking companion' })).toBeVisible();
});

test('renders loading and a safe error when the backend is unavailable', async ({ page }) => {
  await mockApi(page, { unavailable: true, delay: 1000 });
  await page.route('**/api/sessions', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 700));
    await route.fulfill({ status: 503, json: { detail: 'internal-only error' } });
  });
  await page.goto('/');
  await showEnglish(page);
  await deposit(page).click();
  await expect(page.getByText('Please wait…', { exact: true })).toBeVisible();
  await expect(deposit(page)).toBeDisabled();
  await expect(page.getByRole('alert')).toContainText('temporarily unavailable');
  await expect(page.locator('body')).not.toContainText('internal-only error');
  await expect(deposit(page)).toBeEnabled();
});

for (const status of [401, 404]) {
  test(`returns home when a session is unavailable (${status})`, async ({ page }) => {
    await mockApi(page, { expired: status });
    await page.goto('/');
    await showEnglish(page);
    await deposit(page).click();
    await sendReply(page, '5000');
    await expect(page.getByRole('heading', { name: 'Your banking companion' })).toBeVisible();
    await expect(page.getByRole('alert')).toContainText('session is no longer available');
    await expect(page.getByRole('button', { name: 'Resume previous service' })).toHaveCount(0);
    await expect(page.getByRole('textbox')).toHaveCount(0);
  });
}

test('clears credential-like text before it reaches the backend', async ({ page }) => {
  const { calls } = await mockApi(page);
  await page.goto('/');
  await showEnglish(page);
  await deposit(page).click();
  await sendReply(page, 'My PIN is 1234');
  await expect(page.getByRole('alert')).toContainText('Remove any OTP');
  await expect(page.getByRole('textbox')).toHaveValue('');
  expect(calls.some((path) => path.endsWith('/message'))).toBe(false);
  await expect(page.locator('body')).not.toContainText('1234');
});

test('can return home and resume a session without exposing its capability', async ({ page }) => {
  const { calls } = await mockApi(page);
  await page.goto('/');
  await showEnglish(page);
  await deposit(page).click();
  await page.getByRole('button', { name: 'Back to home' }).click();
  await page.getByRole('button', { name: 'Resume previous service' }).click();
  await expect(page.getByRole('log')).toContainText('How many rupees');
  expect(calls.filter((path) => path.startsWith('/api/sessions/'))).toHaveLength(1);
});

test('shows passbook steps, machine help, repeat and cancellation', async ({ page }) => {
  const { actions } = await mockApi(page);
  await page.goto('/');
  await showEnglish(page);
  await page.getByRole('button', { name: /Passbook help/ }).click();
  await expect(page.getByRole('heading', { name: 'Getting started' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Previous step' })).toBeDisabled();
  await page.getByRole('button', { name: 'Next step' }).click();
  await expect(page.getByRole('heading', { name: 'Practice', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Machine error' }).click();
  await expect(page.getByRole('heading', { name: 'Ask bank staff' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Next step' })).toBeDisabled();
  await page.getByRole('button', { name: 'Previous step' }).click();
  await expect(page.getByRole('heading', { name: 'Practice', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Repeat instruction' }).click();
  await page.getByRole('button', { name: 'Cancel service' }).click();
  await expect(page.getByRole('heading', { name: 'Service cancelled' })).toBeVisible();
  expect(actions.map(({ action }) => action)).toEqual(['NEXT', 'MACHINE_ERROR', 'BACK', 'REPEAT', 'CANCEL']);
});

test('fits small Android layouts and has no automated axe violations on home', async ({ page }) => {
  await mockApi(page);
  await page.setViewportSize({ width: 320, height: 700 });
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'आपका बैंकिंग साथी' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
  expect(await page.locator('.microphone').evaluate((element) => element.getBoundingClientRect().width)).toBeGreaterThanOrEqual(44);
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
  await page.getByRole('button', { name: /नकद जमा/ }).click();
  await expect(page.getByRole('log')).toContainText('कितनी राशि');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320);
});

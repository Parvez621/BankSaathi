import test from 'node:test';
import assert from 'node:assert/strict';
import { amountWords, conversationValue, formatAmount, inputError } from '../../src/services/details.js';
import { encodeWav } from '../../src/services/audio.js';

test('preserves Indian grouping, rupees and paise from the canonical amount', () => {
  assert.equal(formatAmount('123456.05', 'en'), '₹1,23,456.05');
  assert.equal(formatAmount('6000.00', 'hi'), '₹6,000');
  assert.equal(amountWords('6000.00', 'hi'), 'छह हज़ार रुपये');
  assert.equal(amountWords('123456.05', 'en'), 'one lakh twenty-three thousand four hundred fifty-six rupees and five paise');
  assert.equal(amountWords('1.91', 'hi'), 'एक रुपया और इक्यानवे पैसे');
  assert.equal(amountWords('12xyz', 'en'), '—');
});

test('blocks labeled secrets and avoids echoing account input', () => {
  assert.equal(inputError('मेरा पिन 1234 है'), 'secrets');
  assert.equal(inputError('Example password'), 'secrets');
  assert.equal(inputError(''), 'invalid');
  assert.equal(inputError('a'.repeat(501)), 'tooLarge');
  assert.equal(conversationValue('9999001234'), '••••');
  assert.equal(conversationValue('नौ नौ नौ नौ शून्य शून्य एक दो तीन चार', { current_step: 'account_number' }), '••••');
});

test('encodes bounded mono 16 kHz little-endian PCM16 WAV', async () => {
  const samples = new Float32Array(480001);
  samples.set([-2, 0, 2]);
  const blob = encodeWav(samples);
  const bytes = Buffer.from(await blob.arrayBuffer());
  assert.equal(blob.type, 'audio/wav');
  assert.equal(bytes.toString('ascii', 0, 4), 'RIFF');
  assert.equal(bytes.readUInt32LE(4), bytes.length - 8);
  assert.equal(bytes.toString('ascii', 8, 12), 'WAVE');
  assert.equal(bytes.readUInt16LE(20), 1);
  assert.equal(bytes.readUInt16LE(22), 1);
  assert.equal(bytes.readUInt32LE(24), 16000);
  assert.equal(bytes.readUInt16LE(34), 16);
  assert.equal(bytes.toString('ascii', 36, 40), 'data');
  assert.equal(bytes.readUInt32LE(40), 960000);
  assert.deepEqual([44, 46, 48].map((offset) => bytes.readInt16LE(offset)), [-32768, 0, 32767]);
});

import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const source = await readFile(new URL('../../engagement.js', import.meta.url), 'utf8');
const { buildEngagement } = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
const account = minutes => ({ invoices: [{ cancelled: false }], timeSaved: { totalMinutes: minutes, services: [{ key: 'washFold', minutes }], bookedServices: ['washFold'], completedServices: ['washFold'] } });
for (const minutes of [0, 28.2, 179, 179.99]) {
  const result = buildEngagement(account(minutes));
  assert.equal(result.showHours, false);
  assert.equal(result.cards.every(card => card.hours === null), true);
  assert.doesNotMatch(JSON.stringify(result), /\d|estimated time saved/i);
  assert.match(result.copy, /more|discover/i);
}
for (const minutes of [180, 181, 1200]) {
  const result = buildEngagement(account(minutes));
  assert.equal(result.showHours, true);
  assert.match(result.total, /hours/);
  assert.match(result.cards[0].hours, /hours/);
}
const mixed = account(700);
mixed.timeSaved.services = [{ key: 'washFold', minutes: 650 }, { key: 'steamIron', minutes: 50 }];
assert.equal(buildEngagement(mixed).cards.find(card => card.key === 'steamIron').hours, null);
const empty = buildEngagement({ invoices: [], timeSaved: { totalMinutes: 0, services: [] } });
assert.equal(empty.showHours, false);
assert.doesNotMatch(empty.copy, /already|thanks for/i);
assert.notEqual(buildEngagement(account(28.2), 0).title, buildEngagement(account(28.2), 1).title);
console.log('PASS: below/exactly/above three hours, per-service threshold, mixed totals, new customers and rotating encouragement');

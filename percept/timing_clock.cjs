'use strict';

// Arm the treatment timer only after setup, once browser time is paused.
async function startClock(page) {
  const origin = Date.UTC(2026, 0, 1, 12);
  await page.clock.install({time:origin - 60000});
  await page.clock.pauseAt(origin);
  let previous = 0;
  async function advanceTo(ms) {
    if (!Number.isSafeInteger(ms) || ms < previous) throw Error('Invalid fixture clock time');
    if (ms > previous) await page.clock.runFor(ms - previous);
    const actual = await page.evaluate(() => Date.now());
    if (actual !== origin + ms) throw Error('Browser clock differs from scheduled time');
    previous = ms;
  }
  await advanceTo(0);
  return {origin, advanceTo};
}

module.exports = {startClock};

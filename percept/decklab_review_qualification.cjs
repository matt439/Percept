'use strict';

// Loaded only inside the disposable DeckLab suite processes. Preserve native
// actions and assertions while ensuring that the review never captures pixels.
const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {Review} = require('./common.js');
const guardContext = Review.prototype.guardContext;
const save = Review.prototype.save;
const suppressedLocatorTypes = new WeakSet();
const guardSha256 = createHash('sha256').update(readFileSync(__filename)).digest('hex');

Review.prototype.guardContext = async function(context) {
  const review = this;
  const suppressCapture = async () => {
    review.report.screenshot_free.page_requests_suppressed++;
  };
  function suppress(page) {
    page.screenshot = suppressCapture;
    const locatorType = Object.getPrototypeOf(page.locator('html'));
    if (!suppressedLocatorTypes.has(locatorType)) {
      locatorType.screenshot = suppressCapture;
      suppressedLocatorTypes.add(locatorType);
    }
  }
  context.pages().forEach(suppress);
  context.on('page', suppress);

  const newCDPSession = context.newCDPSession.bind(context);
  context.newCDPSession = async function(target) {
    const session = await newCDPSession(target);
    const send = session.send.bind(session);
    session.send = function(method, params) {
      if (method === 'Page.captureScreenshot') {
        review.report.screenshot_free.unexpected_cdp_requests++;
        throw new Error('Percept qualification forbids compositor screenshots');
      }
      return send(method, params);
    };
    return session;
  };
  return guardContext.call(review, context);
};

Review.prototype.save = function() {
  this.report.screenshot_free ??= {
    guard_sha256: guardSha256,
    page_requests_suppressed: 0,
    compositor_requests_skipped: 0,
    unexpected_cdp_requests: 0,
  };
  return save.call(this);
};

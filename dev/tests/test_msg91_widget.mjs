import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
const source = await readFile(new URL('../../msg91-widget.js', import.meta.url), 'utf8');
const moduleURL = 'data:text/javascript;base64,' + Buffer.from(source).toString('base64');
let scripts = [], initialized = [];
globalThis.window = {};
globalThis.document = {
  createElement: () => ({ remove() {} }),
  head: { appendChild(script) {
    scripts.push(script.src);
    queueMicrotask(() => {
      if (scripts.length === 1) script.onerror();
      else { window.initSendOTP = config => initialized.push(config); script.onload(); }
    });
  } }
};
const widget = await import(moduleURL);
await Promise.all([widget.loadWidget(), widget.loadWidget()]);
assert.deepEqual(scripts, ['https://verify.msg91.com/otp-provider.js', 'https://verify.phone91.com/otp-provider.js']);
await widget.openWidget({ identifier: '919000000001', success() {}, failure() {} });
assert.equal(initialized.length, 1);
assert.equal(initialized[0].exposeMethods, false);
assert.equal(typeof initialized[0].exposeMethods, 'boolean');
await assert.rejects(widget.openWidget({identifier:'919000000001'}), /already started/);
assert.equal(widget.accessTokenFrom({message:'synthetic-token'}), 'synthetic-token');
assert.throws(() => widget.accessTokenFrom({}), /no usable token/);
assert.match(widget.widgetFailure({message:'OTP expired'}), /expired.*Resend/);
assert.match(widget.widgetFailure({message:'invalid OTP'}), /wasn’t accepted/);
assert.match(widget.widgetFailure({}), /Start again/);
assert.match(widget.widgetFailure({message:'IPBlocked'}), /blocked requests/);
assert.match(widget.widgetFailure({message:'Invalid Request'}), /rejected this request/);
assert.equal(initialized.length, 1);
console.log('PASS singleton loader, fallback host, once-only init, boolean exposeMethods, access-token callback, expired/resend/error states');

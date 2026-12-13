// Widget token is public configuration, not the server-only MSG91 authkey.
export const WIDGET = Object.freeze({
  widgetId: '366c6c704f64373333393837',
  tokenAuth: '599349Tolt5i8KzjmZ6b1d7a24P1'
});
const SOURCES = ['https://verify.msg91.com/otp-provider.js', 'https://verify.phone91.com/otp-provider.js'];
let scriptPromise;
let initialized = false;
export function loadWidget() {
  if (scriptPromise) return scriptPromise;
  scriptPromise = (async () => {
    if (typeof window.initSendOTP === 'function') return;
    for (const src of SOURCES) {
      try {
        await new Promise((resolve, reject) => {
          const script = document.createElement('script');
          let finished = false;
          const finish = error => {
            if (finished) return;
            finished = true; clearTimeout(timer);
            script.onload = script.onerror = null;
            if (error) { script.remove(); reject(error); } else resolve();
          };
          const timer = setTimeout(() => finish(new Error('Widget load timed out.')), 15000);
          script.src = src; script.async = true;
          script.onload = () => finish(typeof window.initSendOTP === 'function' ? null : new Error('Widget did not load.'));
          script.onerror = () => finish(new Error('Widget could not load.'));
          document.head.appendChild(script);
        });
        return;
      } catch { /* Try the documented fallback host. */ }
    }
    throw new Error('We couldn’t load phone verification. Check your connection or ad blocker, then start again.');
  })();
  return scriptPromise;
}
export async function openWidget({ identifier, success, failure }) {
  if (!/^91[6-9][0-9]{9}$/.test(identifier)) throw new Error('Enter a valid Indian mobile number.');
  await loadWidget();
  if (initialized) throw new Error('Verification has already started. Use the popup, or start again.');
  initialized = true;
  window.initSendOTP({ ...WIDGET, identifier, exposeMethods: false, success, failure });
}
export function accessTokenFrom(result) {
  // MSG91's documented success payload carries the access token in message.
  const token = typeof result === 'string' ? result : result?.message;
  if (typeof token !== 'string' || !token || token.length > 16000) throw new Error('Verification returned no usable token. Please start again.');
  return token;
}
export function widgetFailure(error) {
  const message = typeof error === 'string' ? error : String(error?.message || error?.reason || '');
  if (/ip[ _-]*blocked/i.test(message)) return 'MSG91 has blocked requests from this network. Check the widget token’s IP settings before trying again.';
  if (/invalid[ _-]*request/i.test(message)) return 'MSG91 rejected this request. Check the widget settings and allowed request countries before trying again.';
  if (/expir|timeout|timed out/i.test(message)) return 'Your code has expired. Use Resend in the verification popup to get a new code, or start again.';
  if (/invalid|incorrect|wrong/i.test(message)) return 'That code wasn’t accepted. Try again in the popup, or use Resend for a new code.';
  return 'Phone verification could not be completed. Try again or use Resend in the popup. If you closed it, choose Start again.';
}

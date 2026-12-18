(() => {
  // Keep form submission disabled during the automatic part of the session.
  const proto = HTMLFormElement.prototype;
  const saved = {submit: proto.submit, requestSubmit: proto.requestSubmit};
  const block = event => {
    event.preventDefault();
    event.stopImmediatePropagation();
  };
  const blockButton = event => {
    if (event.target.closest?.('button, input[type=submit i], input[type=image i]')) block(event);
  };
  const blocked = () => {};
  proto.submit = proto.requestSubmit = blocked;
  window.addEventListener("submit", block, true);
  window.addEventListener("click", blockButton, true);

  let reason = null;
  function check() {
    if (reason) return reason;
    const text = (document.body?.innerText || "").replace(/\s+/g, " ");
    const warning = /captcha|(?:confirm|verify|prove|show).{0,25}human|(?:not|are you) (?:a )?(?:robot|bot)|are you (?:a )?human|human verification|bot[- ](?:check|challenge|detected|verification)|checking your browser|unusual traffic|security check|verification required|access denied/i;
    const frameCheck = [...document.querySelectorAll("iframe")].some(frame =>
      warning.test([frame.title, frame.name, frame.getAttribute("aria-label")].join(" ")));
    if (warning.test(text) || frameCheck || document.querySelector(
      '[data-sitekey], [class*="captcha" i], [id*="captcha" i], [name*="captcha" i], ' +
      '[class*="turnstile" i], [name*="turnstile" i], iframe[src*="captcha" i], ' +
      'iframe[src*="turnstile" i], iframe[src*="challenge" i], iframe[title*="challenge" i], iframe[title*="captcha" i], ' +
      'iframe[title*="human" i], [aria-label*="captcha" i]')) reason = "challenge";
    else if (document.querySelector('input[type=password i],input[autocomplete=one-time-code i]'))
      reason = "stopped";
    return reason;
  }
  window.reviewGate = {
    check,
    release() {
      for (const [method, original] of Object.entries(saved)) {
        if (proto[method] === blocked) proto[method] = original;
      }
      window.removeEventListener("submit", block, true);
      window.removeEventListener("click", blockButton, true);
      delete window.reviewGate;
    }
  };
})();

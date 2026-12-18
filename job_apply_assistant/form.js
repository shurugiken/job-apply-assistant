// This adapter only writes values to native fields. No clicks or keystrokes.
({adapter, answers}) => {
  const layouts = {
    greenhouse: ["#application-form, #job-application-form", ".field, .field-wrapper", ".label"],
    lever: ["#application-form, .application-form", ".application-question", ".application-label"],
    ashby: [".ashby-application-form-container", "[data-field-path]", ".ashby-application-form-question-title"],
    smartrecruiters: ["#application-form, #candidate-form", "[data-automation-id=formField], .form-group", ".label, .control-label"]
  };
  const [selector, container, title] = layouts[adapter];
  const roots = document.querySelectorAll(selector);
  const root = roots.length === 1 ? roots[0] : !roots.length && document.forms.length === 1 ? document.forms[0] : null;
  const result = {filled: [], ask: [], status: window.reviewGate.check()};
  if (result.status) return result;
  if (!root) return {...result, status: "stopped"};

  function caption(node) {
    if (!node) return "";
    const copy = node.cloneNode(true);
    copy.querySelectorAll("input,select,textarea,button,script,style").forEach(n => n.remove());
    return copy.textContent.replace(/\s+/g, " ").trim();
  }
  function prompt(el) {
    const refs = (el.getAttribute("aria-labelledby") || "").split(/\s+/);
    const linked = refs.map(id => caption(document.getElementById(id))).join(" ").trim();
    const own = Array.from(el.labels || [], caption).join(" ").trim();
    const heading = caption(el.closest(container)?.querySelector(title));
    const labels = [heading, own, linked, el.getAttribute("aria-label")].filter(Boolean);
    const clean = s => s.replace(/^\s*[*✱]|\s*([*✱]|\(required\))\s*$/gi, "").trim().replace(/\s+/g, " ");
    const label = clean(labels[0] || el.placeholder || el.name || "Unlabeled field");
    const conflict = labels.some(s => clean(s).toLowerCase() !== label.toLowerCase());
    return {label, conflict};
  }
  function visible(el) {
    const box = el.getBoundingClientRect();
    return el.isConnected && !el.closest('[hidden],[inert],[aria-hidden="true" i]') &&
      el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}) &&
      box.width > 0 && box.height > 0 && box.right > 0 && box.left < innerWidth && box.bottom + scrollY > 0;
  }
  function fill(el, value) {
    const select = el instanceof HTMLSelectElement;
    if (el.value || el.readOnly || el.matches('[role=combobox], [list], [aria-disabled=true]')) return false;
    if (select) {
      const options = [...el.options].filter(o => o.value && !o.matches(":disabled") &&
        o.label.trim().toLowerCase() === value.toLowerCase());
      if (el.multiple || options.length !== 1) return false;
      el.selectedIndex = options[0].index;
      value = options[0].value;
    } else {
      if (!["text", "email", "tel", "url", "number", "date", "textarea"].includes(el.type)) return false;
      const probe = el.cloneNode(false);
      probe.value = value;
      if (probe.value !== value || !probe.validity.valid ||
          (el.maxLength >= 0 && value.length > el.maxLength)) return false;
      const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
    }
    for (const type of ["input", "change"]) {
      el.dispatchEvent(new Event(type, {bubbles: true}));
      if (window.reviewGate.check()) break;
    }
    if (!el.isConnected || el.value !== value) return false;
    el.style.setProperty("outline", "2px solid #13836b", "important");
    el.style.setProperty("outline-offset", "1px", "important");
    return true;
  }

  function fields() {
    const selector = "input,textarea,select,[contenteditable=true],[role=combobox]";
    return [...root.querySelectorAll(selector)].filter(el =>
      visible(el) && !el.matches(":disabled,button") &&
      !["hidden", "image", "submit", "reset", "button"].includes(el.type) &&
      (!(root instanceof HTMLFormElement) || !el.form || el.form === root));
  }

  const written = new Map();
  for (const el of fields()) {
    result.status = window.reviewGate.check();
    if (result.status) return result;
    if (!visible(el) || el.matches(":disabled")) continue;
    const {label, conflict} = prompt(el);
    const key = label.toLowerCase();
    if (!conflict && Object.hasOwn(answers, key) && fill(el, answers[key])) {
      written.set(el, {label, value: el.value});
      result.filled.push(label);
    }
  }

  // A site may add or reveal a question after an input event. Only inspect it.
  window.reviewGate.summary = () => {
    const status = window.reviewGate.check();
    if (status) return {...result, status};
    if (!root.isConnected) return {...result, status: "stopped"};
    const filled = [], ask = [];
    for (const el of fields()) {
      const {label, conflict} = prompt(el);
      const saved = written.get(el);
      const matches = !conflict && saved?.label === label && saved.value === el.value;
      (matches ? filled : ask).push(label);
    }
    return {filled, ask, status: filled.length + ask.length ? "review" : "stopped"};
  };
  return {...result, status: window.reviewGate.check() || "review"};
}

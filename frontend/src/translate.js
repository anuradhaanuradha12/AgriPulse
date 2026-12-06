// Whole-page translation.
// The app's own i18n covers navigation labels; everything else (page headings,
// buttons, table content, alert and advice text produced by the backend) is
// translated in the browser by Google Translate's website widget, which rewrites
// the rendered text of the page whenever the user picks a language.
const INCLUDED = "kn,te,hi,mr,ta,pa,es";

let initStarted = false;
let requested = null;
let attempts = 0;

function combo() {
  return document.querySelector("select.goog-te-combo");
}

function apply(code) {
  const el = combo();
  if (!el) return false;
  if (el.value === code) return true;
  el.value = code;
  el.dispatchEvent(new Event("change"));
  return true;
}

function initWidget() {
  if (initStarted || typeof window === "undefined") return;
  initStarted = true;

  const host = document.createElement("div");
  host.id = "google_translate_element";
  host.setAttribute("aria-hidden", "true");
  document.body.appendChild(host);

  window.__agripulseTranslateInit = () => {
    try {
      new window.google.translate.TranslateElement(
        { pageLanguage: "en", includedLanguages: INCLUDED, autoDisplay: false, multilanguagePage: true },
        "google_translate_element",
      );
    } catch {
      /* the widget failed to boot; keep the app usable in English */
    }
  };

  const script = document.createElement("script");
  script.src = "https://translate.google.com/translate_a/element.js?cb=__agripulseTranslateInit";
  script.async = true;
  script.onerror = () => { initStarted = false; };
  document.body.appendChild(script);
}

function waitForCombo(code) {
  attempts += 1;
  if (apply(code) || attempts > 60) return; // ~15s of retries
  setTimeout(() => waitForCombo(code), 250);
}

function clearTranslationCookie() {
  const expired = "expires=Thu, 01 Jan 1970 00:00:00 GMT";
  document.cookie = `googtrans=; ${expired}; path=/`;
  document.cookie = `googtrans=; ${expired}; path=/; domain=${location.hostname}`;
  document.cookie = `googtrans=; ${expired}; path=/; domain=.${location.hostname}`;
}

/** Translate the whole page into `code` ("en" restores the original text). */
export function setPageLanguage(code) {
  const target = code || "en";
  requested = target;

  if (target === "en") {
    // The widget has no "English" entry, so reverting means dropping its cookie.
    const translated = document.documentElement.classList.contains("translated-ltr")
      || document.documentElement.classList.contains("translated-rtl")
      || document.cookie.includes("googtrans=");
    if (translated) {
      clearTranslationCookie();
      location.reload();
    }
    return;
  }

  initWidget();
  attempts = 0;
  waitForCombo(target);
}

/** Re-apply the active language after client-side navigation renders new text. */
export function refreshTranslation() {
  if (!requested || requested === "en") return;
  const el = combo();
  if (!el) return;
  // Reset first: the widget ignores a change event carrying its current value,
  // which would leave freshly rendered page text in English.
  el.value = "";
  el.dispatchEvent(new Event("change"));
  setTimeout(() => {
    el.value = requested;
    el.dispatchEvent(new Event("change"));
  }, 60);
}

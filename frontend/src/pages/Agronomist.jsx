import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useApp } from "../context/AppContext";
import { useFarm } from "../context/FarmContext";
import { LANGUAGES, speechCode } from "../i18n";
import Markdown from "../components/Markdown";
import Icon from "../components/Icon";

const SpeechRecognition = typeof window !== "undefined" && (window.SpeechRecognition || window.webkitSpeechRecognition);

export default function Agronomist() {
  const { t, lang } = useApp();
  const { farm, farmId } = useFarm();
  const [form, setForm] = useState({ crop: "", symptoms: "", irrigation_method: "" });
  const [question, setQuestion] = useState("");
  const [answers, setAnswers] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [listening, setListening] = useState(false);
  const [speakingIdx, setSpeakingIdx] = useState(null);
  const recRef = useRef(null);

  useEffect(() => {
    if (farm) setForm((f) => ({ ...f, crop: f.crop || farm.crop || "", irrigation_method: f.irrigation_method || farm.irrigation_method || "" }));
  }, [farm]);

  useEffect(() => () => window.speechSynthesis?.cancel(), []);

  const ask = async (mode) => {
    setBusy(true); setErr("");
    try {
      const d = await api("/ai/agronomist", {
        method: "POST", headers: { "X-Language": lang },
        body: { farm_id: farmId, ...form, question: mode === "chat" ? question : "", mode },
      });
      setAnswers((a) => [{ mode, question: mode === "chat" ? question : null, ...d, at: new Date() }, ...a]);
      if (mode === "chat") setQuestion("");
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  const startListening = () => {
    if (!SpeechRecognition) { setErr("Voice input needs Chrome or Edge. You can type your question instead."); return; }
    const rec = new SpeechRecognition();
    rec.lang = speechCode(lang);
    rec.interimResults = true;
    rec.onresult = (e) => setQuestion(Array.from(e.results).map((r) => r[0].transcript).join(" "));
    rec.onerror = (e) => { setErr(`Voice input stopped: ${e.error}`); setListening(false); };
    rec.onend = () => setListening(false);
    recRef.current = rec;
    rec.start(); setListening(true);
  };
  const stopListening = () => { recRef.current?.stop(); setListening(false); };

  const speak = (text, idx, answerLang) => {
    const synth = window.speechSynthesis;
    if (!synth) { setErr("This browser cannot read text aloud."); return; }
    if (speakingIdx === idx) { synth.cancel(); setSpeakingIdx(null); return; }
    synth.cancel();
    const code = speechCode(LANGUAGES.find((l) => l.name === answerLang)?.code || lang);
    const clean = text.replace(/[#*_>]/g, "");
    // split into chunks; some browsers stop long utterances early
    const chunks = clean.match(/[^.!?।\n]+[.!?।\n]*/g) || [clean];
    const voice = synth.getVoices().find((v) => v.lang === code) || synth.getVoices().find((v) => v.lang.startsWith(code.split("-")[0]));
    chunks.forEach((c, i) => {
      const u = new SpeechSynthesisUtterance(c);
      u.lang = code; if (voice) u.voice = voice;
      if (i === chunks.length - 1) u.onend = () => setSpeakingIdx(null);
      synth.speak(u);
    });
    setSpeakingIdx(idx);
  };

  if (!farm) return null;
  const langName = LANGUAGES.find((l) => l.code === lang)?.native;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="display text-3xl font-semibold">{t("agronomist")}</h1>
        <p className="muted">Advice based on your live sensor readings and soil profile, written in {langName}. Change the language from the top bar.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[360px_minmax(0,1fr)]">
        <div className="flex flex-col gap-6">
          <div className="glass p-6 flex flex-col gap-4">
            <h2 className="display text-lg font-semibold">About your crop</h2>
            <label className="field">Crop<input className="input" placeholder="e.g. tomato" value={form.crop} onChange={(e) => setForm({ ...form, crop: e.target.value })} /></label>
            <label className="field">What are you seeing on the plants?
              <textarea className="input" rows={3} placeholder="e.g. lower leaves turning yellow, brown spots" value={form.symptoms} onChange={(e) => setForm({ ...form, symptoms: e.target.value })} />
            </label>
            <label className="field">Irrigation method<input className="input" placeholder="drip, sprinkler, flood" value={form.irrigation_method} onChange={(e) => setForm({ ...form, irrigation_method: e.target.value })} /></label>
            <button className="btn btn-primary" disabled={busy} onClick={() => ask("report")}>{busy ? "Preparing advice…" : t("generateReport")}</button>
          </div>

          <form className="glass p-6 flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); if (question.trim()) ask("chat"); }}>
            <h2 className="display text-lg font-semibold">Ask a question</h2>
            <textarea className="input" rows={3} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={t("speak")} />
            <div className="flex gap-2">
              <button type="button" className={`btn ${listening ? "btn-danger" : ""}`} onClick={listening ? stopListening : startListening}
                aria-label={listening ? "Stop voice input" : "Start voice input"}>
                <Icon name="mic" /> {listening ? "Listening…" : "Voice"}
              </button>
              <button className="btn btn-primary flex-1" disabled={busy || !question.trim()}>{t("ask")}</button>
            </div>
          </form>
        </div>

        <div className="flex flex-col gap-4">
          {err && <div className="glass p-4 text-danger" role="alert">{err}</div>}
          {busy && <div className="glass p-6 muted"><span className="dot live-dot text-leaf mr-2" />Reading your field data and preparing advice…</div>}
          {answers.length === 0 && !busy && (
            <div className="glass p-8 muted">Your advice will appear here. Start with a full report, or ask a question by typing or speaking.</div>
          )}
          {answers.map((a, i) => (
            <article key={a.at.getTime()} className="glass p-6">
              <div className="flex flex-wrap items-center gap-3 justify-between mb-2">
                <div className="text-sm muted">
                  {a.mode === "report" ? "Full agronomy report" : `Q: ${a.question}`}
                  <span className="ml-2 text-xs">({a.engine}, {a.language})</span>
                </div>
                <button className="btn btn-sm" onClick={() => speak(a.text, i, a.language)}>
                  <Icon name="speaker" size={15} /> {speakingIdx === i ? "Stop" : t("listen")}
                </button>
              </div>
              {a.warning && <p className="text-xs text-sun mb-2">AI service error, offline advice shown: {a.warning}</p>}
              <Markdown text={a.text} />
            </article>
          ))}
        </div>
      </div>
    </div>
  );
}

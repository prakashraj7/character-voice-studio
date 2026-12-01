import { useCallback, useEffect, useRef, useState } from 'react';
import { STEP_NAMES } from './data';
import { api } from './api';
import Header from './components/Header';
import Upload from './components/Upload';
import Analysis from './components/Analysis';
import Voices from './components/Voices';
import Dialogue from './components/Dialogue';

export default function App() {
  const [step, setStep] = useState(0);
  const [maxStep, setMaxStep] = useState(0);
  const [file, setFile] = useState(null); // File object from the drop zone
  const [busy, setBusy] = useState(false);
  const [hasProject, setHasProject] = useState(false);
  const [backendUp, setBackendUp] = useState(null);

  // Project state from the backend.
  const [meta, setMeta] = useState({});
  const [chars, setChars] = useState([]);
  const [lines, setLines] = useState([]);
  const [voices, setVoices] = useState({});
  const [emotions, setEmotions] = useState([]);
  const [tune, setTune] = useState({ settings: {}, ranges: {} }); // emotion presets + slider ranges
  const [costs, setCosts] = useState(null);

  const [toastState, setToastState] = useState({ text: '', show: false });
  const toastTimer = useRef();
  const toast = useCallback((text) => {
    setToastState({ text, show: true });
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToastState((t) => ({ ...t, show: false })), 3200);
  }, []);

  const applyState = useCallback((s) => {
    setMeta(s.meta);
    setChars(s.chars);
    setLines(s.lines);
    setVoices(s.voices);
    setEmotions(s.emotions);
    setTune({ settings: s.emotion_settings || {}, ranges: s.ranges || {} });
    setCosts(s.costs);
  }, []);

  useEffect(() => {
    api
      .health()
      .then(() => setBackendUp(true))
      .catch(() => setBackendUp(false));
    fetch('/api/state').then((r) => r.ok && setHasProject(true)).catch(() => {});
  }, []);

  const go = (i) => {
    setStep(i);
    setMaxStep((m) => Math.max(m, i));
  };

  const analyze = async ({ sample = false, reset = false } = {}) => {
    setBusy(true);
    const started = Date.now();
    try {
      const s = await api.loadPlanner(sample ? null : file, reset);
      // Keep the loading screen up briefly so the step change isn't jarring.
      await new Promise((r) => setTimeout(r, Math.max(0, 1200 - (Date.now() - started))));
      applyState(s);
      setHasProject(true);
      setBackendUp(true);
      go(1);
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy(false);
    }
  };

  const confirmAnalysis = async () => {
    try {
      const s = await api.saveAnalysis(
        chars.map(({ id, name, role, look, pers }) => ({ id, name, role, look, pers })),
        lines.map(({ id, text, emo }) => ({ id, text, emo }))
      );
      applyState(s);
      go(2);
    } catch (e) {
      toast(e.message);
    }
  };

  const views = [
    () => (
      <Upload
        file={file}
        setFile={setFile}
        busy={busy}
        hasProject={hasProject}
        backendUp={backendUp}
        onAnalyze={analyze}
      />
    ),
    () => (
      <Analysis meta={meta} chars={chars} setChars={setChars} lines={lines} setLines={setLines} onConfirm={confirmAnalysis} />
    ),
    () => <Voices chars={chars} voices={voices} setVoices={setVoices} toast={toast} onNext={() => go(3)} />,
    () => (
      <Dialogue
        meta={meta}
        chars={chars}
        lines={lines}
        setLines={setLines}
        emotions={emotions}
        tune={tune}
        costs={costs}
        setCosts={setCosts}
        toast={toast}
      />
    ),
  ];

  return (
    <>
      <Header />
      <nav aria-label="Progress">
        {STEP_NAMES.map((n, i) => (
          <button
            key={n}
            className={i === step ? 'on' : i < maxStep ? 'done' : ''}
            disabled={i > maxStep}
            onClick={() => go(i)}
          >
            {i + 1}. {n}
            {i < maxStep ? ' ✓' : ''}
          </button>
        ))}
      </nav>
      <main>
        <div className="fade" key={step}>
          {views[step]()}
        </div>
      </main>
      <div id="toast" role="status" className={toastState.show ? 'show' : ''}>
        {toastState.text}
      </div>
    </>
  );
}

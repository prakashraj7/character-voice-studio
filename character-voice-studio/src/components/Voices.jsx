import { useRef, useState } from 'react';
import { PRESETS, colorFor } from '../data';
import { api } from '../api';
import { boom, playAudio, usd } from '../lib/audio';

const MODES = [
  ['up', 'Upload sample'],
  ['rec', 'Record with mic'],
  ['preset', 'Choose AI voice (preset)'],
];

function VoiceCard({ c, color, v, merge, toast, onApproved }) {
  const recorder = useRef(null);
  const [rec, setRec] = useState(false);
  const [localUrl, setLocalUrl] = useState(null);
  const [busy, setBusy] = useState(''); // 'preview' | 'upload' | 'approve'
  const [consent, setConsent] = useState(!!v.consent);

  const run = async (kind, fn) => {
    setBusy(kind);
    try {
      return await fn();
    } catch (e) {
      toast(e.message);
    } finally {
      setBusy('');
    }
  };

  const setMode = (m) => run('mode', async () => merge(await api.setVoice(c.id, { m, pre: v.pre, consent })));
  const setPreset = (pre) => run('mode', async () => merge(await api.setVoice(c.id, { m: 'preset', pre, consent })));

  const upload = (blob, name, mode) =>
    run('upload', async () => {
      merge(await api.uploadSample(c.id, blob, name, mode));
      toast('Sample saved. Preview it, then approve.');
    });

  const toggleRecording = async () => {
    if (rec) {
      recorder.current?.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks = [];
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setRec(false);
        const blob = new Blob(chunks, { type: mr.mimeType });
        if (localUrl) URL.revokeObjectURL(localUrl);
        setLocalUrl(URL.createObjectURL(blob));
        const ext = mr.mimeType.includes('mp4') ? 'm4a' : mr.mimeType.includes('ogg') ? 'ogg' : 'webm';
        upload(blob, `recording.${ext}`, 'rec');
      };
      mr.start();
      recorder.current = mr;
      setRec(true);
    } catch {
      toast('Microphone unavailable. Upload a sample instead.');
    }
  };

  const preview = () =>
    run('preview', async () => {
      const r = await api.previewVoice(c.id, { m: v.m, pre: v.pre, consent });
      toast(`Preview: ${r.source} · ${usd(r.usd)}`);
      playAudio(r.audio);
    });

  const approve = () =>
    run('approve', async () => {
      const out = await api.approveVoice(c.id, { m: v.m, pre: v.pre, consent });
      merge(out);
      onApproved();
    });

  return (
    <div className="card vc" style={{ '--c': color }}>
      <h3>
        {c.av} {c.name}
      </h3>
      <p className="meta">{c.pers}</p>
      <div className="tabs" style={{ '--c': color }}>
        {MODES.map(([m, label]) => (
          <button key={m} className={v.m === m ? 'on' : ''} disabled={!!busy} onClick={() => setMode(m)}>
            {label}
          </button>
        ))}
      </div>

      {v.m === 'preset' ? (
        <>
          <div className="chips">
            {PRESETS.map((p) => (
              <button key={p.id} className={v.pre === p.id ? 'on' : ''} disabled={!!busy} onClick={() => setPreset(p.id)}>
                <b>{p.n}</b>
                <small>{p.t}</small>
              </button>
            ))}
          </div>
        </>
      ) : (
        <>
          <label className="meta">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> I have the
            rights and consent to use this voice.
          </label>
          <br />
          {v.m === 'up' ? (
            <input
              type="file"
              accept="audio/*"
              aria-label="Upload a sample voice"
              disabled={!!busy}
              onChange={(e) => e.target.files[0] && upload(e.target.files[0], e.target.files[0].name, 'up')}
            />
          ) : (
            <>
              <button onClick={toggleRecording} disabled={busy === 'upload'}>
                {rec ? '⏹ Stop recording' : '🎙 Start recording'}
              </button>{' '}
              {localUrl && <audio controls src={localUrl} />}
            </>
          )}
          <p className="meta">A clean 5–15 second clip of one speaker works best.</p>
        </>
      )}
      <p className="meta">
        Voice source: <b>{v.source}</b>
      </p>

      <div className="row" style={{ justifyContent: 'flex-start', marginTop: 12 }}>
        <button onClick={preview} disabled={!!busy}>
          {busy === 'preview' ? (
            <>
              <span className="gen">⏳</span> Generating preview…
            </>
          ) : (
            '▶ Preview'
          )}
        </button>
        <button className="pri" onClick={approve} disabled={!!busy}>
          Approve voice
        </button>
      </div>
      {busy === 'preview' && <p className="meta">The first call after a pause starts a GPU, which can take up to a minute.</p>}
      {v.ok && (
        <div className="badge">
          ✓ Approved
          <span className="mini">
            {Array.from({ length: 5 }, (_, i) => (
              <i key={i} />
            ))}
          </span>
        </div>
      )}
    </div>
  );
}

export default function Voices({ chars, voices, setVoices, toast, onNext }) {
  const speaking = chars.filter((c) => c.speaks);
  const allOk = speaking.every((c) => voices[c.id]?.ok);
  const nextBtn = useRef(null);
  const merge = (id) => (v) => setVoices((vs) => ({ ...vs, [id]: { ...vs[id], ...v } }));

  const approved = (id) => {
    const others = speaking.filter((c) => c.id !== id).every((c) => voices[c.id]?.ok);
    if (others) requestAnimationFrame(() => boom(nextBtn.current));
    else toast('Voice approved');
  };

  return (
    <>
      <h2>Cast the voices</h2>
      <p className="meta">
        Pick how each speaking character sounds. Characters without lines need no voice. Presets use a reference clip
        from <code>backend/samples/voices/presets/</code> when one is there, otherwise Chatterbox’s built-in voice.
      </p>
      <div className="vg" style={{ marginTop: 14 }}>
        {speaking.map((c) => (
          <VoiceCard
            key={c.id}
            c={c}
            color={colorFor(c.id, chars.indexOf(c))}
            v={voices[c.id] || { m: 'preset' }}
            merge={merge(c.id)}
            toast={toast}
            onApproved={() => approved(c.id)}
          />
        ))}
      </div>
      <div className="row" style={{ marginTop: 22 }}>
        <button ref={nextBtn} className="pri" disabled={!allOk} onClick={onNext}>
          {allOk ? 'Generate dialogue' : `Approve all ${speaking.length} voices to continue`}
        </button>
      </div>
    </>
  );
}

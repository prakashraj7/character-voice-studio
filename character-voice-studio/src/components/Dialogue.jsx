import { useEffect, useState } from 'react';
import { colorFor } from '../data';
import { api } from '../api';
import { boom, playAudio, usd } from '../lib/audio';
import ExportModal from './ExportModal';

function Slider({ label, hint, value, range, onChange }) {
  const [lo, hi] = range || [0, 2];
  return (
    <div className="sl">
      <label className="f">
        {label} <b>{Number(value).toFixed(2)}</b> <small>{hint}</small>
      </label>
      <input type="range" min={lo} max={hi} step="0.05" value={value} aria-label={label}
        onChange={(e) => onChange(Number(e.target.value))} />
    </div>
  );
}

function DialogueRow({ l, char, color, emotions, tune, playing, draft, setDraft, onGen, onPlay, onToggleOpen, onApprove }) {
  const t = l.take;
  const stale = l.st === 'idle' && l.ver > 0;
  return (
    <div className={`dl ${l.app ? 'app' : ''} ${playing ? 'playing' : ''}`} id={`r-${l.id}`} style={{ '--c': color }}>
      <div className="top">
        <b>{l.id}</b>
        <span className="tag" style={{ '--c': color }}>
          {char?.name || l.ch}
        </span>
        <span className="meta">
          {l.emo} · {l.norm}
        </span>
        {l.ver > 0 && <span className="meta">v{l.ver}</span>}
        {stale && <span className="flag">audio is stale</span>}
        {l.ex != null && <span className="meta">· fine-tuned</span>}
      </div>
      <q>{l.text}</q>
      <div className="meta">Delivery: {l.del}</div>
      <div className="row" style={{ justifyContent: 'flex-start', marginTop: 10 }}>
        {l.st === 'gen' ? (
          <span className="meta">
            <span className="gen">⏳</span> Generating on Modal…
          </span>
        ) : l.st === 'idle' || l.st === 'error' ? (
          <>
            {l.audio && <button onClick={onPlay}>▶ Play v{l.ver}</button>}
            <button onClick={onGen}>{l.st === 'error' ? '↻ Try again' : 'Generate'}</button>
          </>
        ) : (
          <>
            <button onClick={onPlay}>▶ Play</button>
            <button onClick={onToggleOpen}>↻ Regenerate</button>
            <button onClick={onApprove}>{l.app ? '✓ Approved' : 'Approve'}</button>
          </>
        )}
        {t && l.st !== 'gen' && (
          <span className="meta">
            {t.duration_s}s audio · intensity {t.exaggeration} · pace {t.cfg_weight} · {t.gpu_s}s on{' '}
            {t.gpu?.replace('NVIDIA ', '')} · {usd(t.usd)}
            {t.attempts > 1 ? ` · ${t.attempts} attempts` : ''}
          </span>
        )}
      </div>
      {l.st === 'error' && <p className="err">{l.error}</p>}
      {l.open && l.st === 'ready' && (
        <div className="panel">
          <div>
            <label className="f">Emotion</label>
            <select
              value={draft.norm}
              onChange={(e) => {
                const p = tune.settings[e.target.value] || {};
                // A new emotion resets the sliders to its preset.
                setDraft({ ...draft, norm: e.target.value, ex: p.exaggeration ?? draft.ex, cfg: p.cfg_weight ?? draft.cfg });
              }}
            >
              {emotions.map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="f">Delivery</label>
            <input type="text" value={draft.del} onChange={(e) => setDraft({ ...draft, del: e.target.value })} />
          </div>
          <button className="pri" onClick={() => onGen(draft)}>
            Regenerate this line
          </button>
          <div className="tune">
            <label className="meta">
              <input type="checkbox" checked={draft.fine} onChange={(e) => setDraft({ ...draft, fine: e.target.checked })} />{' '}
              <b>Fine-tune</b>: set intensity and pace yourself (replaces the emotion preset and delivery nudge)
            </label>
            {draft.fine && (
              <div className="sliders">
                <Slider label="Intensity" hint="exaggeration: calm → dramatic" value={draft.ex}
                  range={tune.ranges.exaggeration} onChange={(ex) => setDraft({ ...draft, ex })} />
                <Slider label="Pace" hint="cfg_weight: fast, loose → slow, deliberate" value={draft.cfg}
                  range={tune.ranges.cfg_weight} onChange={(cfg) => setDraft({ ...draft, cfg })} />
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function Dialogue({ meta, chars, lines, setLines, emotions, tune, costs, setCosts, toast }) {
  const [playing, setPlaying] = useState(null);
  const [exportOpen, setExportOpen] = useState(false);
  const [open, setOpen] = useState({}); // line id -> regenerate panel open
  const [drafts, setDrafts] = useState({}); // line id -> {norm, del}

  const total = lines.length;
  const ready = lines.filter((l) => l.st === 'ready').length;
  const approved = lines.filter((l) => l.app).length;
  const generating = lines.some((l) => l.st === 'gen');

  const refresh = async () => {
    const r = await api.lines();
    setLines(r.lines);
    setCosts(r.costs);
  };

  // Poll while anything is generating on Modal.
  useEffect(() => {
    if (!generating) return;
    const h = setInterval(() => refresh().catch(() => {}), 1500);
    return () => clearInterval(h);
  }, [generating]); // eslint-disable-line react-hooks/exhaustive-deps

  // Sliders start from the line's custom values, else the last take's, else the emotion preset.
  const initDraft = (l) => {
    const p = tune.settings[l.norm] || {};
    return {
      norm: l.norm,
      del: l.del,
      fine: l.ex != null,
      ex: l.ex ?? l.take?.exaggeration ?? p.exaggeration ?? 0.5,
      cfg: l.cfg ?? l.take?.cfg_weight ?? p.cfg_weight ?? 0.5,
    };
  };

  const replaceLine = (nl) => setLines((ls) => ls.map((l) => (l.id === nl.id ? nl : l)));

  const generate = async (l, draft) => {
    try {
      const body = draft
        ? { norm: draft.norm, del: draft.del, ex: draft.fine ? draft.ex : null, cfg: draft.fine ? draft.cfg : null }
        : {};
      replaceLine(await api.generate(l.id, body));
      setOpen((o) => ({ ...o, [l.id]: false }));
    } catch (e) {
      toast(e.message);
    }
  };

  const generateAll = async () => {
    try {
      const r = await api.generateAll();
      setLines(r.lines);
      toast(r.started.length ? `Generating ${r.started.length} line(s)` : 'Every line already has audio');
    } catch (e) {
      toast(e.message);
    }
  };

  const toggleApprove = async (l) => {
    try {
      replaceLine(await api.approveLine(l.id, !l.app));
      if (!l.app) boom(document.getElementById(`r-${l.id}`));
    } catch (e) {
      toast(e.message);
    }
  };

  const play = (l) =>
    playAudio(`${l.audio}?v=${l.ver}`, {
      onStart: () => setPlaying(l.id),
      onEnd: () => setPlaying((p) => (p === l.id ? null : p)),
    });

  const toggleOpen = (l) => {
    setDrafts((d) => ({ ...d, [l.id]: d[l.id] || initDraft(l) }));
    setOpen((o) => ({ ...o, [l.id]: !o[l.id] }));
  };

  const perLine = costs?.by_shot?.length ? costs.total_usd / costs.by_shot.length : null;

  return (
    <>
      <h2>Dialogue</h2>
      <p className="meta">
        Listen line by line. Regenerate only the lines that need it. You make the final call.
        {meta.title ? ` · ${meta.title}` : ''}
      </p>
      <div className="pg">
        <i style={{ width: `${total ? (ready / total) * 100 : 0}%` }} />
      </div>
      <div className="costs">
        <span>
          <b>{usd(costs?.total_usd ?? 0)}</b> spent
        </span>
        <span>
          <b>{costs?.gpu_seconds ?? 0}s</b> GPU
        </span>
        <span>
          <b>{costs?.calls ?? 0}</b> calls
        </span>
        <span>
          <b>{usd(perLine)}</b> per line
        </span>
        <span>
          <b>
            {ready}/{total}
          </b>{' '}
          ready
        </span>
      </div>
      <div className="row" style={{ justifyContent: 'flex-start', marginBottom: 16 }}>
        <button className="pri" onClick={generateAll} disabled={generating}>
          {generating ? 'Generating…' : 'Generate missing lines'}
        </button>
        <button onClick={() => setExportOpen(true)}>
          Export ({approved}/{total} approved)
        </button>
      </div>
      <p className="meta" style={{ marginTop: -6 }}>
        AI review (OpenAI audio) is not connected yet; you are the reviewer for now.
      </p>
      <div>
        {lines.map((l) => (
          <DialogueRow
            key={l.id}
            l={{ ...l, open: !!open[l.id] }}
            char={chars.find((c) => c.id === l.ch)}
            color={colorFor(
              l.ch,
              chars.findIndex((c) => c.id === l.ch)
            )}
            emotions={emotions}
            tune={tune}
            playing={playing === l.id}
            draft={drafts[l.id] || initDraft(l)}
            setDraft={(d) => setDrafts((all) => ({ ...all, [l.id]: d }))}
            onGen={(draft) => generate(l, draft)}
            onPlay={() => play(l)}
            onToggleOpen={() => toggleOpen(l)}
            onApprove={() => toggleApprove(l)}
          />
        ))}
      </div>
      {exportOpen && <ExportModal total={total} toast={toast} onClose={() => setExportOpen(false)} />}
    </>
  );
}

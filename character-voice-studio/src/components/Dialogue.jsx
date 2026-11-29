import { useEffect, useState } from 'react';
import { colorFor } from '../data';
import { api } from '../api';
import { boom, playAudio, usd } from '../lib/audio';
import ExportModal from './ExportModal';

function DialogueRow({ l, char, color, emotions, playing, draft, setDraft, onGen, onPlay, onToggleOpen, onApprove }) {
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
            {t.duration_s}s audio · {t.gpu_s}s on {t.gpu?.replace('NVIDIA ', '')} · {usd(t.usd)}
            {t.attempts > 1 ? ` · ${t.attempts} attempts` : ''}
          </span>
        )}
      </div>
      {l.st === 'error' && <p className="err">{l.error}</p>}
      {l.open && l.st === 'ready' && (
        <div className="panel">
          <div>
            <label className="f">Emotion</label>
            <select value={draft.norm} onChange={(e) => setDraft({ ...draft, norm: e.target.value })}>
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
        </div>
      )}
    </div>
  );
}

export default function Dialogue({ meta, chars, lines, setLines, emotions, costs, setCosts, toast }) {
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

  const replaceLine = (nl) => setLines((ls) => ls.map((l) => (l.id === nl.id ? nl : l)));

  const generate = async (l, draft) => {
    try {
      replaceLine(await api.generate(l.id, draft ? { norm: draft.norm, del: draft.del } : {}));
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
    setDrafts((d) => ({ ...d, [l.id]: d[l.id] || { norm: l.norm, del: l.del } }));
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
            playing={playing === l.id}
            draft={drafts[l.id] || { norm: l.norm, del: l.del }}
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

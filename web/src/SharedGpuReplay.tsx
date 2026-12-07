import { useEffect, useRef, useState } from 'react';
import type { InferenceReport, Observation } from './InferenceReview';

type Phase = 'Scheduled' | 'Queued' | 'Executing' | 'Streaming';

function requestState(row: Observation, arrival: number, time: number): Phase | string {
  if (time < arrival) return 'Scheduled';
  if (time >= row.end_ms) return row.status === 'complete' ? 'Completed' : row.status;
  if (row.admitted_ms == null || time < row.admitted_ms) return 'Queued';
  if (row.chunks_ms.length && time >= row.chunks_ms[0]) return 'Streaming';
  return 'Executing';
}

function ms(value: number | undefined) {
  return value === undefined ? '—' : `${value.toFixed(1)} ms`;
}

export function SharedGpuReplay({ artifact }: { artifact: InferenceReport['artifact'] }) {
  const [role, setRole] = useState<'baseline' | 'candidate' | 'recovery'>('candidate');
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [selected, setSelected] = useState(artifact.manifest[0].id);
  const cursor = useRef(0);
  const run = artifact[role] ?? artifact.candidate;
  const end = Math.ceil(run.window_ms ?? Math.max(...run.rows.map(row => row.end_ms)));
  const row = run.rows.find(item => item.id === selected);
  const work = artifact.manifest.find(item => item.id === selected);
  const env = run.environment;
  const markers = row && work ? [
    { time: work.at_ms, label: 'Arrival' },
    { time: row.admitted_ms, label: 'Admission' },
    { time: row.chunks_ms[0], label: 'First content' },
    { time: row.end_ms, label: 'Terminal' },
  ] : [];

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    const started = performance.now();
    const from = cursor.current;
    function tick(now: number) {
      const next = Math.min(end, from + (now - started) * end / 6500);
      cursor.current = next;
      setTime(next);
      if (next < end) frame = requestAnimationFrame(tick);
      else setPlaying(false);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, end]);

  function seek(next: number) {
    setPlaying(false);
    cursor.current = next;
    setTime(next);
  }

  return <section className="inference-replay" aria-label="Two-model request replay">
    <h3>Two models on one GPU</h3>
    <div className="shared-gpu-device">
      <div className="inference-gpu-stage" aria-hidden="true"><div className="inference-gpu">
        <div className="inference-gpu-pins" /><div className="inference-gpu-core"><span /></div>
      </div></div>
      <p>{env?.gpu}</p>
    </div>
    <div className="controls">
      <label>Replay policy<select value={role} onChange={event => {
        seek(0);
        setRole(event.target.value as typeof role);
      }}>
        <option value="baseline">Immediate admission</option>
        <option value="candidate">Two long jobs at a time</option>
        {artifact.recovery && <option value="recovery">Restored immediate admission</option>}
      </select></label>
      <button type="button" onClick={() => {
        if (playing) setPlaying(false);
        else if (matchMedia('(prefers-reduced-motion: reduce)').matches) seek(end);
        else {
          if (cursor.current >= end) seek(0);
          setPlaying(true);
        }
      }}>{playing ? 'Pause replay' : 'Play request replay'}</button>
      <label>Replay time <output>{ms(time)}</output><input type="range" aria-label="Replay time" min={0} max={end} step="1"
        value={Math.floor(time)} onChange={event => seek(Number(event.target.value))} /></label>
    </div>
    <div className="shared-gpu-models">
      {(['short', 'long'] as const).map(kind => <div className="shared-gpu-model" key={kind}>
        <h4>{kind === 'short' ? 'Short questions' : 'Long logs'}</h4>
        <p>{env?.[kind].model}</p>
        <ul>{artifact.manifest.filter(item => item.kind === kind).map(item => {
          const trace = run.rows.find(entry => entry.id === item.id);
          if (!trace) return null;
          const state = requestState(trace, item.at_ms, time);
          return <li key={item.id}><button type="button" aria-pressed={selected === item.id} onClick={() => setSelected(item.id)}>
            <span>{item.id}</span><span data-phase={state}>{state}</span>
          </button></li>;
        })}</ul>
      </div>)}
    </div>
    {row && work && <div className="inference-track shared-gpu-track" aria-hidden="true">
      <div className="inference-playhead" style={{ left: `${2 + time / end * 96}%` }} />
      {markers.map(marker => marker.time == null ? null : <i key={marker.label}
        title={marker.label} data-arrived={marker.time <= time}
        style={{ left: `${2 + marker.time / end * 96}%` }} />)}
    </div>}
    {row && work && <dl className="shared-gpu-detail">
      <div><dt>Request</dt><dd>{row.id}</dd></div>
      <div><dt>Model</dt><dd>{row.model}</dd></div>
      <div><dt>Queued before send</dt><dd>{ms(row.sent_ms == null ? undefined : row.sent_ms - work.at_ms)}</dd></div>
      <div><dt>Arrival to first content</dt><dd>{ms(row.chunks_ms.length ? row.chunks_ms[0] - work.at_ms : undefined)}</dd></div>
      <div><dt>Result</dt><dd>{row.status} at {ms(row.end_ms)}</dd></div>
    </dl>}
  </section>;
}

import { useEffect, useState } from 'react';
import './inference.css';
import { SharedGpuReplay } from './SharedGpuReplay';

export type Observation = { id: string; sent_ms: number | null; chunks_ms: number[]; end_ms: number; status: string; model?: string; admitted_ms?: number | null };
export type Run = { window_ms?: number; environment?: { gpu: string; short: { model: string }; long: { model: string } }; rows: Observation[]; config: Record<string, string | number | boolean> };
type Metrics = { scheduled: number; misses: number; first_p95_ms: number | null; gap_p95_ms: number | null; scheduled_first_p95_ms?: number | null; completion_p95_ms?: number | null };
export type InferenceReport = {
  id: string; reason?: string; followup?: { experiment: string; approved_at: string | null }; decision: 'pass' | 'pause' | 'inconclusive'; recovery_verified: boolean;
  artifact: { schema_version?: number; source: 'gpu' | 'synthetic'; changed_setting: string; baseline: Run; candidate: Run; recovery?: Run;
    manifest: { id: string; kind: 'short' | 'long'; at_ms: number }[] };
  summaries: Record<string, { classes: { short: Metrics; long: Metrics }; tokens_per_second: number | null }>;
};
const decisions = { pass: 'Release passed', pause: 'Hold the release', inconclusive: 'Inconclusive comparison' };
const labels = { baseline: 'Baseline (old settings)', candidate: 'Candidate (new settings)', recovery: 'Restored settings' };
const experiments: Record<string, string> = {
  repeat_mixed_load: 'Repeat the mixed workload with the same settings.',
  isolate_short_requests: 'Repeat the experiment with only short requests and compare against a new baseline.',
  restore_baseline: 'Restore the baseline settings and capture a fresh mixed-load run.',
};

function gap(row: Observation) {
  return Math.max(0, ...row.chunks_ms.slice(1).map((value, index) => value - row.chunks_ms[index]));
}

export function InferenceReview({ sample, anchor = "inference" }: { sample?: InferenceReport; anchor?: string }) {
  const [report, setReport] = useState<InferenceReport | undefined>(sample);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const [playing, setPlaying] = useState(false);
  const [progress, setProgress] = useState(1);

  useEffect(() => {
    if (!playing) return;
    const start = performance.now();
    let frame = 0;
    function tick(now: number) {
      const next = Math.min(1, (now - start) / 4200);
      setProgress(next);
      if (next < 1) frame = requestAnimationFrame(tick);
      else setPlaying(false);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  async function request(path: string, body?: File | string) {
    setPending(true);
    setError('');
    try {
      const response = await fetch(path, { method: 'POST', body,
        headers: typeof body === 'string' ? { 'Content-Type': 'application/json' } : undefined });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Request failed');
      if (path.endsWith('/investigate') || path.endsWith('/approve')) {
        setReport(current => current && { ...current, followup: data });
      } else {
        setPlaying(false);
        setProgress(1);
        setReport(data);
        window.history.replaceState(null, '', `#inference/${data.id}`);
      }
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : 'Request failed');
    } finally {
      setPending(false);
    }
  }

  useEffect(() => {
    if (sample) return;
    const id = window.location.hash.match(/^#inference\/([a-f0-9]{64})$/)?.[1];
    if (!id) return;
    const controller = new AbortController();
    void fetch(`/api/inference/reports/${id}`, { signal: controller.signal })
      .then(response => {
        if (!response.ok) throw new Error('Saved inference report is unavailable');
        return response.json();
      }).then(setReport).catch(issue => {
        if (!controller.signal.aborted) setError(issue.message);
      });
    return () => controller.abort();
  }, [sample]);

  const artifact = report?.artifact;
  const shortIds = new Set(artifact?.manifest.filter(item => item.kind === 'short').map(item => item.id));
  const worst = artifact?.candidate.rows.filter(row => shortIds.has(row.id)).reduce(
    (slowest, row) => gap(row) > gap(slowest) ? row : slowest,
  );
  const schedule = artifact?.manifest.find(row => row.id === worst?.id)?.at_ms ?? 0;
  const lanes = artifact && worst ? Object.entries({
    baseline: artifact.baseline, candidate: artifact.candidate, recovery: artifact.recovery,
  }).flatMap(([role, run]) => {
    const row = run?.rows.find(item => item.id === worst.id);
    return row ? [{ role: role as keyof typeof labels, row }] : [];
  }) : [];
  const time = Math.max(1, ...lanes.map(({ row }) => row.end_ms - schedule));
  const longArrivals = artifact?.manifest.filter(item =>
    item.kind === 'long' && item.at_ms >= schedule && item.at_ms <= schedule + time,
  ) ?? [];

  function replay() {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setProgress(1);
      return;
    }
    setProgress(0);
    setPlaying(true);
  }

  return <section className="panel inference-review" id={anchor} aria-labelledby={`${anchor}-title`}>
    <h2 id={`${anchor}-title`}>GPU inference validation</h2>
    <p>Two requests share a GPU. One asks a short question. The other sends a long log.
      Compare the same short reply under old, new, and restored settings.</p>
    {!sample && <div className="controls">
      <button type="button" disabled={pending} onClick={() => void request('/api/inference/sample')}>Load simulated comparison</button>
      <button type="button" disabled={pending} onClick={() => void request('/api/inference/sample/multi')}>Load two-model example</button>
      <label>Import benchmark JSON<input type="file" accept="application/json,.json" disabled={pending}
        onChange={event => {
          const file = event.target.files?.[0];
          if (file) void request('/api/inference/reports', file);
          event.target.value = '';
        }} /></label>
    </div>}
    {error && <p role="alert" className="error">{error}</p>}
    {report && artifact && <>
      <h3>{decisions[report.decision]}</h3>
      <p>{artifact.source === 'synthetic' ? 'Simulated example' : 'Imported GPU capture'} · {artifact.schema_version === 2 ? 'Two-model admission comparison' : artifact.changed_setting === 'rmsnorm' ? 'CUDA normalization comparison' : artifact.schema_version === 3 ? 'Draft decoding comparison' : 'GPU scheduling comparison'}
        {report.recovery_verified && ' · Recovery verified'}</p>
      {report.reason && <p>{report.reason}</p>}
      {artifact.schema_version === 2 ? <SharedGpuReplay key={report.id} artifact={artifact} /> : <div className="inference-replay">
        <h3>Replay a short reply</h3>
        <p>Blue lights are pieces of the reply. The purple marks show when long requests were scheduled. Watch for the pause in the candidate lane.</p>
        <button type="button" disabled={playing} onClick={replay}>Play reply comparison</button>
        {lanes.map(({ role, row }) => <div className="inference-lane" key={role}>
          <strong>{labels[role]}</strong><span>Longest gap {row.chunks_ms.length > 1 ? `${gap(row).toFixed(1)} ms` : 'unavailable'}</span>
          <div className="inference-lane-visual">
          <div className="inference-gpu-stage" aria-hidden="true"><div className="inference-gpu">
            <div className="inference-gpu-pins" /><div className="inference-gpu-core"><span /></div>
          </div></div>
          <div className="inference-track" aria-label={`${row.chunks_ms.length} streamed chunks, ${row.status}`}>
            <div className="inference-playhead" aria-hidden="true" style={{left: `${2 + progress * 96}%`}} />
            {longArrivals.map(arrival => <b className="inference-arrival" key={arrival.id} aria-hidden="true"
              style={{left: `${2 + (arrival.at_ms - schedule) / time * 96}%`}} />)}
            {row.chunks_ms.map((stamp, index) => {
              const at = (stamp - schedule) / time;
              return <i key={index} style={{left: `${2 + at * 96}%`}} data-arrived={at <= progress} />;
            })}
          </div>
          </div>
        </div>)}
      </div>}
      <details className="inference-metrics" open={!sample}>
        <summary>Compare the timing numbers</summary>
      <div className="table-wrap"><table>
        <thead><tr><th>Run</th><th>Short requests missed</th><th>p95 to first reply</th><th>p95 longest gap</th>{artifact.schema_version === 2 ? <><th>Long requests missed</th><th>p95 long completion</th></> : <th>Output tokens/s</th>}</tr></thead>
        <tbody>{Object.entries(report.summaries).map(([key, { classes, tokens_per_second }]) =>
          <tr key={key}><th scope="row">{labels[key as keyof typeof labels]}</th>
            <td>{classes.short.misses} of {classes.short.scheduled}</td>
            <td>{(artifact.schema_version === 2 ? classes.short.scheduled_first_p95_ms : classes.short.first_p95_ms)?.toFixed(1) ?? '—'} ms</td>
            <td>{classes.short.gap_p95_ms?.toFixed(1) ?? '—'} ms</td>
            {artifact.schema_version === 2 ? <><td>{classes.long.misses} of {classes.long.scheduled}</td><td>{classes.long.completion_p95_ms?.toFixed(1) ?? '—'} ms</td></> : <td>{tokens_per_second?.toFixed(1) ?? '—'}</td>}</tr>)}</tbody>
      </table></div>
      </details>
      <div className="controls">
        <a download="inference-comparison.json" href={`data:application/json,${encodeURIComponent(JSON.stringify(artifact, null, 2))}`}>Download comparison JSON</a>
        {!sample && <>
          <a href={`/api/inference/reports/${report.id}`}>View raw report</a>
          <button type="button" disabled={pending} onClick={() => void request(`/api/inference/reports/${report.id}/investigate`)}>Ask local investigator</button>
        </>}
      </div>
      {report.followup && <p>{experiments[report.followup.experiment]} {report.followup.approved_at
        ? 'Approved for a separate capture. Import the resulting comparison here.'
        : <button type="button" disabled={pending} onClick={() => void request(
          `/api/inference/reports/${report.id}/approve`, JSON.stringify({ experiment: report.followup?.experiment }),
        )}>Approve follow-up</button>}</p>}
    </>}
  </section>;
}

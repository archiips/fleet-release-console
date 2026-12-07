import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { IncidentEvidence, type Dispatch, type Evidence } from './IncidentEvidence';
import { LiveBenchmarkReplay } from './LiveBenchmarkReplay';
import { InferenceReview } from './InferenceReview';
import '@fontsource-variable/inter';
import '@fontsource-variable/space-grotesk';
import './styles.css';
import './demo/showcase.css';

type Device = { id: string; kind: string; confirmed_version: string; requested_version: string | null; simulation?: { offline?: boolean } };
type Rollout = {
  id: string; scenario?: string; status: string; reason: string | null; version: string;
  baseline: string; canary: string; started_at: number; paused_at?: number; recovered_at?: number; recovery_reason?: string; investigation?: Investigation;
};
type Fleet = {
  active: Rollout | null;
  transport?: string;
  benchmark_enabled?: boolean;
  devices: Record<string, Device>;
  commands: Dispatch[];
  events: (Evidence & { operation_id?: string })[];
};

type Investigation = {
  status: 'ready' | 'invalid' | 'unavailable';
  summary: string;
  report: { explanation: string; evidence_ids: string[]; next_check: string } | null;
};

const statusText: Record<string, string> = {
  canary: 'Waiting for canary confirmation',
  observing: 'Comparing canary to baseline',
  promoting: 'Updating remaining targets',
  paused: 'Rollout paused',
  rolling_back: 'Waiting for rollback confirmation',
  verifying_recovery: 'Configuration restored, checking recovery',
  recovered: 'Recovery verified',
  rollback_failed: 'Recovery not verified',
  complete: 'Rollout complete',
};

const reasonText: Record<string, string> = {
  deadline_regression: 'The canary missed too many deadlines compared with the baseline.',
  ack_timeout: 'Canary did not confirm the requested version.',
  target_ack_timeout: 'A remaining target did not confirm the requested version.',
  insufficient_evidence: 'There were too few matched measurements to promote safely.',
  rollback_ack_timeout: 'The canary did not confirm restoration.',
  recovery_regression: 'The restored canary still misses too many deadlines.',
  insufficient_recovery_evidence: 'There were too few matched measurements to verify recovery.',
};

async function getFleet(options?: RequestInit) {
  const response = await fetch(options?.method ? '/api/rollouts' : '/api/fleet', options);
  if (!response.ok) throw new Error(options?.method ? 'Unable to start rollout.' : 'Unable to reach fleet service.');
  return (await response.json()) as Fleet;
}

function App() {
  const [fleet, setFleet] = useState<Fleet>();
  const [connectionError, setConnectionError] = useState('');
  const [actionError, setActionError] = useState('');
  const [scenario, setScenario] = useState('healthy');
  const [submitting, setSubmitting] = useState(false);
  const [investigating, setInvestigating] = useState(false);
  const [selectedEvidence, setSelectedEvidence] = useState<{ rolloutId: string; id: string }>();
  const [investigation, setInvestigation] = useState<{ id: string; result: Investigation }>();
  useEffect(() => {
    let disposed = false;
    let timer: number;
    async function refresh() {
      try {
        const state = await getFleet();
        if (!disposed) { setFleet(state); setConnectionError(''); }
      } catch {
        if (!disposed) setConnectionError('Unable to reach fleet service. Retrying…');
      } finally {
        if (!disposed) timer = window.setTimeout(refresh, 350);
      }
    }
    void refresh();
    return () => { disposed = true; window.clearTimeout(timer); };
  }, []);

  const rollout = fleet?.active;
  const busy = !!rollout && ['canary', 'observing', 'promoting', 'rolling_back', 'verifying_recovery'].includes(rollout.status);
  const commands = fleet?.commands.filter(command => command.rollout_id === rollout?.id) ?? [];
  const operations = new Set(commands.map(command => command.operation_id));
  const evidence = fleet?.events.filter(event => event.operation_id && operations.has(event.operation_id)) ?? [];
  const liveEvidence = evidence.filter(event => event.accepted && event.source === 'host_benchmark');
  const candidate = liveEvidence.find(event => event.device_id === rollout?.canary && event.run_id === rollout.id);
  const baseline = liveEvidence.find(event => event.device_id === rollout?.baseline &&
    event.run_id === candidate?.run_id && event.operation_id === candidate?.operation_id);
  const recovery = liveEvidence.findLast(event => event.device_id === rollout?.canary && event.run_id !== rollout.id);
  const report = investigation?.id === rollout?.id ? investigation?.result : rollout?.investigation;
  const canRollback = rollout?.status === 'paused' && rollout.reason === 'deadline_regression';
  const rolloutReason = rollout?.recovery_reason ?? rollout?.reason;
  async function incidentAction(action: 'investigate' | 'rollback') {
    if (!rollout) return;
    const activity = action === 'investigate' ? setInvestigating : setSubmitting;
    activity(true);
    setActionError('');
    try {
      const response = await fetch(`/api/rollouts/${rollout.id}/${action}`, { method: 'POST' });
      if (!response.ok) throw new Error(`Unable to ${action === 'rollback' ? 'approve rollback' : 'investigate the incident'}.`);
      if (action === 'rollback') setFleet(await response.json() as Fleet);
      else setInvestigation({ id: rollout.id, result: await response.json() as Investigation });
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      activity(false);
    }
  }

  async function start() {
    setActionError('');
    setSubmitting(true);
    try {
      setFleet(await getFleet({
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario }),
      }));
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="showcase operations"><main>
      <header>
        <p className="eyebrow">RELEASE OPERATIONS</p>
        <h1>Fleet Release Console</h1>
        <p><a href="./project.html">Project overview and demo</a> · <a href="#inference">GPU inference validation</a></p>
        <p>Stage configuration changes and compare a virtual canary with the baseline.
          {fleet?.transport === 'mqtt' && ' Device messages use local MQTT.'}</p>
      </header>
      <section className="panel" aria-labelledby="rollout-title">
        <div className="rollout">
          <div aria-live="polite">
            <h2 id="rollout-title">{rollout ? statusText[rollout.status] : 'Start a rollout'}</h2>
            <p>{rolloutReason && rollout?.status !== 'recovered' ? reasonText[rolloutReason] : rollout ? `Candidate configuration ${rollout.version}` : 'Choose how the virtual devices respond.'}</p>
          </div>
          <form onSubmit={event => { event.preventDefault(); void start(); }}>
            <label htmlFor="scenario">Simulation scenario</label>
            <div className="controls">
              <select id="scenario" value={scenario} onChange={event => setScenario(event.target.value)}>
                <option value="healthy">Healthy update</option>
                <option value="regression">Measured regression</option>
                <option value="missing_ack">Missing acknowledgment</option>
                <option value="missing_data">Missing measurement</option>
                {fleet?.benchmark_enabled && <option value="host_benchmark">Live laptop benchmark</option>}
              </select>
              <button disabled={!fleet || busy || submitting || !!connectionError}>{scenario === 'host_benchmark' ? 'Test update' : 'Start rollout'}</button>
            </div>
          </form>
        </div>
        {(scenario === 'host_benchmark' || rollout?.scenario === 'host_benchmark') &&
          <p>The laptop measures the C++ workload as it runs. Virtual devices handle version confirmations.</p>}
        {rollout?.reason && <div className="incident-actions">
          <button type="button" disabled={investigating} onClick={() => void incidentAction('investigate')}>
            {investigating ? 'Investigating…' : 'Investigate incident'}
          </button>
          {canRollback && <button type="button" disabled={submitting} onClick={() => void incidentAction('rollback')}>Approve canary rollback</button>}
        </div>}
        {(connectionError || actionError) && <p role="alert" className="error">{actionError || connectionError}</p>}
      </section>
      {rollout && baseline && candidate && <LiveBenchmarkReplay key={candidate.event_id} rolloutId={rollout.id}
        baseline={baseline.event_id} candidate={candidate.event_id} recovery={recovery?.event_id} />}
      {report && <section className="panel" aria-labelledby="report-title">
        <h2 id="report-title">Incident investigation</h2>
        {report.status === 'unavailable' && <p>Local model unavailable.</p>}
        {report.status === 'invalid' && <p>The model report failed evidence validation.</p>}
        <p>{report.summary}</p>
        {report.report && <>
          <p>{report.report.explanation}</p>
          <p><strong>Next check</strong> {report.report.next_check}</p>
          <ul>{report.report.evidence_ids.map((id, index) => (
            <li key={`${id}:${index}`}><a href="#timeline-title" onClick={() => {
              if (rollout) setSelectedEvidence({ rolloutId: rollout.id, id });
            }}>{evidence.find(event => event.event_id === id)?.device_id ?? 'Command'} evidence {id.slice(0, 8)}</a></li>
          ))}</ul>
        </>}
      </section>}
      <section className="panel" aria-labelledby="devices-title">
        <h2 id="devices-title">Devices</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Device</th><th>Role</th><th>Confirmed</th><th>Requested</th></tr></thead>
            <tbody>{Object.values(fleet?.devices ?? {}).map(device => (
              <tr key={device.id}>
                <th scope="row">{device.id} <small>{device.kind}{device.simulation?.offline && ' · offline'}</small></th>
                <td>{device.id === 'pico-03' ? 'Baseline' : device.id === 'pico-01' ? 'Canary' : 'Target'}</td>
                <td>{device.confirmed_version}</td><td>{device.requested_version ?? '—'}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </section>
      {rollout && <div className="panel">
        <IncidentEvidence key={rollout.id} rollout={rollout} commands={commands}
          events={evidence} citations={report?.report?.evidence_ids}
          selection={{
            id: selectedEvidence?.rolloutId === rollout.id ? selectedEvidence.id : undefined,
            select: id => setSelectedEvidence(id ? { rolloutId: rollout.id, id } : undefined),
          }} />
      </div>}
      {rollout && <section className="panel" aria-labelledby="evidence-title">
        <h2 id="evidence-title">Rollout evidence</h2>
        {evidence.length === 0 ? <p>No device events for this rollout yet.</p> : (
          <ul>{evidence.map(event => (
            <li key={event.event_id}>
              <details id={`evidence-${event.event_id}`}>
                <summary>{event.device_id} · {event.kind === 'ack' ? 'Version acknowledgment' : event.run_id !== rollout.id ? 'Recovery measurement' : 'Measurement'}{!event.accepted && ' · ignored'}</summary>
                <pre>{JSON.stringify(event, null, 2)}</pre>
              </details>
            </li>
          ))}</ul>
        )}
      </section>}
      <InferenceReview />
    </main></div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);

import { useState } from 'react';

export type Evidence = {
  event_id: string;
  device_id: string;
  kind: string;
  accepted: boolean;
  run_id?: string;
  operation_id?: string;
  received_at?: number;
  scheduled?: number;
  completed?: number;
  late?: number;
  source?: string;
  timing?: { p95_queue_us: number | null; p95_processing_us: number | null };
};

export type Dispatch = {
  operation_id: string;
  device_id: string;
  rollout_id: string;
  configuration_version: string;
  sent_at: number;
};

type Rollout = {
  id: string;
  canary: string;
  baseline: string;
  started_at: number;
  paused_at?: number;
  recovered_at?: number;
  reason: string | null;
};

type Entry = { id: string; title: string; time?: number; record?: Evidence | Dispatch };

function measurementLabel(event: Evidence, rollout: Rollout) {
  if (!event.accepted) return 'Ignored measurement';
  if (event.run_id !== rollout.id) return event.device_id === rollout.baseline
    ? 'Recovery baseline measurement' : 'Recovery measurement';
  return event.device_id === rollout.baseline ? 'Baseline measurement' : 'Candidate measurement';
}

function measurementRows(rollout: Rollout, events: Evidence[]) {
  const accepted = events.filter(event => event.kind === 'measurement' && event.accepted);
  const candidates = accepted.filter(event => event.device_id === rollout.canary);
  const candidate = candidates.findLast(event => event.run_id === rollout.id);
  const recovery = candidates.findLast(event => event.run_id !== rollout.id);
  const matchingBaseline = (sample?: Evidence) => sample && accepted.findLast(
    event => event.device_id === rollout.baseline && event.run_id === sample.run_id
      && event.operation_id === sample.operation_id && event.scheduled === sample.scheduled,
  );
  const baseline = matchingBaseline(candidate);
  const recoveryBaseline = matchingBaseline(recovery);
  return [
    { label: 'Baseline', event: baseline, shade: 'baseline' },
    { label: 'Candidate', event: baseline ? candidate : undefined, shade: 'candidate' },
    ...(recoveryBaseline ? [{ label: 'Recovery baseline', event: recoveryBaseline, shade: 'baseline' }] : []),
    { label: 'Recovery', event: recoveryBaseline ? recovery : undefined, shade: 'recovery' },
  ];
}

export function IncidentEvidence({ rollout, commands, events, citations = [], selection }: {
  rollout: Rollout;
  commands: Dispatch[];
  events: Evidence[];
  citations?: string[];
  selection?: { id?: string; select: (id?: string) => void };
}) {
  const [localSelection, selectLocal] = useState<string>();
  const selected = selection ? selection.id : localSelection;
  const setSelected = selection ? selection.select : selectLocal;
  const entries: Entry[] = [
    ...commands.map(command => ({
      id: command.operation_id, title: `Command sent to ${command.device_id}`,
      time: command.sent_at, record: command,
    })),
    ...events.map(event => ({
      id: event.event_id, time: event.received_at, record: event,
      title: event.kind === 'measurement' ? measurementLabel(event, rollout)
        : event.kind === 'ack' ? (event.accepted ? `Version confirmed by ${event.device_id}` : 'Ignored acknowledgment')
        : `${event.kind} from ${event.device_id}`,
    })),
  ];
  if (rollout.reason) entries.push({ id: 'pause', title: 'Rollout paused', time: rollout.paused_at });
  if (rollout.recovered_at !== undefined) {
    entries.push({ id: 'recovered', title: 'Recovery verified', time: rollout.recovered_at });
  }
  entries.sort((a, b) => (a.time ?? Infinity) - (b.time ?? Infinity));
  const current = entries.find(entry => entry.id === selected);

  return <div className="incident-evidence">
    <section aria-labelledby="comparison-title">
      <h2 id="comparison-title">Deadline misses</h2>
      <p>Late or unfinished readings out of scheduled readings.</p>
      <dl className="comparison">
        {measurementRows(rollout, events).map(({ label, event, shade }) => {
          const available = !!event?.scheduled && event.completed !== undefined && event.late !== undefined;
          const misses = available ? event.scheduled! - event.completed! + event.late! : 0;
          const percent = available ? misses / event.scheduled! * 100 : 0;
          return <div key={label} className={`comparison-row ${shade}`}>
            <dt>{label}</dt>
            <dd>{available ? <>
              <span>{Number(percent.toFixed(1))}% · {misses} of {event.scheduled}</span>
              <div className="comparison-track" aria-hidden="true">
                <div style={{ width: `${percent}%` }} />
              </div>
            </> : <span>No matched measurement yet</span>}</dd>
          </div>;
        })}
      </dl>
    </section>
    <section aria-labelledby="timeline-title">
      <h2 id="timeline-title">Incident timeline</h2>
      {citations.length > 0 && <p>Evidence cited in the investigation is marked below.</p>}
      <ol className="evidence-timeline">
        {entries.map(entry => <li key={entry.id}>
          <span className="timeline-time">{entry.time === undefined ? 'Time unavailable'
            : `+${Math.max(0, entry.time - rollout.started_at).toFixed(1)}s`}</span>
          {entry.record ? <button type="button" className="evidence-control"
            aria-pressed={selected === entry.id}
            onClick={() => setSelected(selected === entry.id ? undefined : entry.id)}>
            {entry.title}{citations.includes(entry.id) && <small>Cited evidence</small>}
          </button> : <strong>{entry.title}</strong>}
        </li>)}
      </ol>
      {current?.record && <section className="evidence-record" aria-label="Selected record">
        <h3>{current.title}</h3>
        {'source' in current.record && current.record.source === 'host_benchmark' && <>
          <p>Measured on this laptop.
            {current.record.timing?.p95_queue_us != null && ` p95 wait in queue: ${(current.record.timing.p95_queue_us / 1000).toFixed(2)} ms.`}
            {current.record.timing?.p95_processing_us != null && ` p95 processing: ${current.record.timing.p95_processing_us} µs.`}
          </p>
          {current.record.accepted && <a href={`/api/benchmark/traces/${encodeURIComponent(current.record.event_id)}`}>
            Download timing CSV
          </a>}
        </>}
        <pre>{JSON.stringify(current.record, null, 2)}</pre>
      </section>}
    </section>
  </div>;
}

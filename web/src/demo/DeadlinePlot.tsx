import { NumberTicker } from './magic-ui/number-ticker';
import type { Evidence } from '../IncidentEvidence';

export function DeadlinePlot({ records }: { records: Evidence[] }) {
  const windows = [
    { label: 'Baseline', id: 'baseline-reading', tone: 'reference' },
    { label: 'Candidate', id: 'candidate-reading', tone: 'candidate' },
    { label: 'Recovery', id: 'recovery-reading', tone: 'healthy' },
  ].map(window => ({ ...window, record: records.find(record => record.event_id === window.id) }));
  const current = windows[2].record ?? windows[1].record;
  const percentage = current?.scheduled ? (current.late ?? 0) / current.scheduled * 100 : 0;

  return <section className="deadline-panel" aria-labelledby="reading-plot-title">
    <div className="deadline-heading">
      <div><h2 id="reading-plot-title">Deadline miss matrix</h2>
        <p>Each cell represents a reading. Misses are grouped by outcome.</p></div>
      {current && <div className="deadline-metric" data-tone={percentage ? 'alert' : 'healthy'}>
        <strong><NumberTicker value={percentage} aria-hidden="true" /><span aria-hidden="true">%</span>
          <span className="visually-hidden">{percentage}%</span></strong>
        <span>{windows[2].record ? 'Recovery miss rate' : 'Candidate miss rate'}</span>
      </div>}
    </div>
    <div className="reading-legend"><span><i />Met deadline</span><span><i />Missed deadline</span></div>
    {windows.map(({ label, record, tone }) => <div className="reading-row" key={label} data-tone={tone}>
      <strong>{label}</strong>
      {record ? <>
        <div className="reading-cells" aria-hidden="true">
          {Array.from({ length: record.scheduled ?? 0 }, (_, index) => (
            <i key={index} data-missed={index < (record.late ?? 0)} />
          ))}
        </div>
        <span className="reading-count">{record.late} / {record.scheduled} missed</span>
      </> : <span className="reading-pending">Awaiting sample window</span>}
    </div>)}
  </section>;
}

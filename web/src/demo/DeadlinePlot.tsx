import { NumberTicker } from './magic-ui/number-ticker';
import type { Evidence } from '../IncidentEvidence';

export function DeadlinePlot({ records }: { records: Evidence[] }) {
  const windows = [
    { label: 'Old settings', id: 'baseline-reading', tone: 'reference' },
    { label: 'New settings', id: 'candidate-reading', tone: 'candidate' },
    { label: 'After undo', id: 'recovery-reading', tone: 'healthy' },
  ].map(window => ({ ...window, record: records.find(record => record.event_id === window.id) }));
  const current = windows[2].record ?? windows[1].record;
  const percentage = current?.scheduled ? (current.late ?? 0) / current.scheduled * 100 : 0;

  return <section className="deadline-panel" aria-labelledby="reading-plot-title">
    <div className="deadline-heading">
      <div><h2 id="reading-plot-title">How the devices did</h2>
        <p>Each square is a sensor reading, like a temperature sample. Orange means the device took too long to process it.</p></div>
      {current && <div className="deadline-metric" data-tone={percentage ? 'alert' : 'healthy'}>
        <strong><NumberTicker value={percentage} aria-hidden="true" /><span aria-hidden="true">%</span>
          <span className="visually-hidden">{percentage}%</span></strong>
        <span>{windows[2].record ? 'Late after undo' : 'Late on new settings'}</span>
      </div>}
    </div>
    <div className="reading-legend"><span><i />On time</span><span><i />Late</span></div>
    {windows.flatMap(({ label, record, tone }) => record ? [ <div className="reading-row" key={label} data-tone={tone}>
      <strong>{label}</strong>
      <>
        <div className="reading-cells" aria-hidden="true">
          {Array.from({ length: record.scheduled ?? 0 }, (_, index) => (
            <i key={index} data-missed={index < (record.late ?? 0)} />
          ))}
        </div>
        <span className="reading-count">{record.late} of {record.scheduled} late</span>
      </>
    </div>] : [])}
  </section>;
}

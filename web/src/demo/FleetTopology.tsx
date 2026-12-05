import { useRef, useState, type RefObject } from 'react';
import { AnimatedBeam } from './magic-ui/animated-beam';

type Role = 'baseline' | 'canary' | 'target';

const roles = {
  baseline: { name: 'Baseline', id: 'pico-03', detail: 'Stays on v1 and provides the comparison for each measurement window.' },
  canary: { name: 'Canary', id: 'pico-01', detail: 'Receives the candidate first. Its measurements determine whether the release can proceed.' },
  target: { name: 'Target', id: 'pico-02', detail: 'Waits for the canary to pass before it can receive the candidate.' },
};

export function FleetTopology({ step }: { step: number }) {
  const map = useRef<HTMLDivElement>(null);
  const controller = useRef<HTMLDivElement>(null);
  const baseline = useRef<HTMLButtonElement>(null);
  const canary = useRef<HTMLButtonElement>(null);
  const target = useRef<HTMLButtonElement>(null);
  const [selected, setSelected] = useState<Role>('canary');
  const regressed = step === 2 || step === 3;
  const version = step > 0 && step < 4 ? 'v2' : 'v1';
  const canaryState = step === 4 ? 'Restored' : regressed ? 'Regressed' : step === 1 ? 'Updated' : 'Ready';
  const nodes: { role: Role; ref: RefObject<HTMLButtonElement | null>; version: string; outcome: string }[] = [
    { role: 'baseline', ref: baseline, version: 'v1', outcome: 'Reference' },
    { role: 'canary', ref: canary, version, outcome: canaryState },
    { role: 'target', ref: target, version: 'v1', outcome: step >= 2 ? 'Protected' : 'Standing by' },
  ];
  const tone = regressed ? '#ffaf7d' : step === 4 ? '#86efd2' : '#77c8ff';
  const state = step === 4 ? 'Recovery verified' : regressed ? 'Rollout held' : step === 1 ? 'Canary updated' : 'Waiting for rollout';

  return <section className="fleet-panel" aria-labelledby="fleet-map-title">
    <div className="fleet-panel-head">
      <div><h2 id="fleet-map-title">Fleet topology</h2><p>Simulation replay</p></div>
      <span className="fleet-state" data-tone={regressed ? 'alert' : step === 4 ? 'healthy' : 'idle'}>
        <span aria-hidden="true" />{state}
      </span>
    </div>
    <div className="fleet-map" ref={map}>
      {nodes.map(node => <AnimatedBeam key={`${node.role}-${node.role === 'canary' ? step : 0}`}
        className="fleet-beam" containerRef={map} fromRef={controller} toRef={node.ref}
        pathColor={node.role === 'canary' ? tone : '#7296bf'} pathOpacity={node.role === 'canary' ? .65 : .28}
        gradientStartColor={tone} gradientStopColor="#eff8ff" vertical={node.role === 'canary'} reverse={step === 2}
        duration={1.55} repeat={node.role === 'canary' && (step === 1 || step === 2 || step === 4) ? 0 : -1}
        curvature={node.role === 'canary' ? -70 : -38} />)}
      <div className="map-controller" ref={controller}>
        <span className="controller-icon" aria-hidden="true"><i /><i /><i /></span>
        <span>Release controller</span>
      </div>
      <div className="fleet-nodes" role="group" aria-label="Inspect virtual devices">
        {nodes.map(node => <button key={node.role} type="button" ref={node.ref}
          className={`fleet-node ${node.role}`} data-alert={node.role === 'canary' && regressed}
          data-restored={node.role === 'canary' && step === 4}
          aria-pressed={selected === node.role} onClick={() => setSelected(node.role)}>
          <span className="node-top"><strong>{roles[node.role].name}</strong><code>{node.version}</code></span>
          <span className="node-id">{roles[node.role].id}</span>
          <span className="node-outcome">{node.outcome}</span>
        </button>)}
      </div>
    </div>
    <div className="fleet-inspector" aria-live="polite">
      <strong>{roles[selected].name}</strong><p>{roles[selected].detail}</p>
    </div>
  </section>;
}

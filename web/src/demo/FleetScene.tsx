import { useEffect, useRef, useState } from 'react';
import type { SceneView, createFleetScene } from './fleet-scene';

const statuses = ['All devices on old settings', 'Update applied to the middle device',
  'Orange shows the late readings', 'Eight readings finished late on the new settings', 'Old settings restored on the middle device'];

export function FleetScene({ step }: { step: number }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ReturnType<typeof createFleetScene> | null>(null);
  const [ready, setReady] = useState(false);
  const [view, setView] = useState<SceneView>('perspective');

  useEffect(() => {
    let disposed = false;
    void import('./fleet-scene').then(({ createFleetScene }) => {
      if (disposed || !canvas.current) return;
      scene.current = createFleetScene(canvas.current);
      setReady(true);
    }).catch(() => {
      // The schematic remains usable on browsers without WebGL.
    });
    return () => { disposed = true; scene.current?.dispose(); scene.current = null; };
  }, []);
  useEffect(() => { if (ready) scene.current?.setStep(step); }, [ready, step]);
  useEffect(() => { if (ready) scene.current?.setView(view); }, [ready, view]);

  return <figure className="spatial-scene" data-step={step} data-renderer={ready ? 'webgl' : 'schematic'}>
    <div className="spatial-render">
      <div className="scene-halo" aria-hidden="true" />
      <canvas ref={canvas} aria-hidden="true" onPointerMove={event => {
        if (event.pointerType !== 'mouse') return;
        const bounds = event.currentTarget.getBoundingClientRect();
        scene.current?.point((event.clientX - bounds.left) / bounds.width - .5,
          (event.clientY - bounds.top) / bounds.height - .5);
      }} onPointerLeave={() => scene.current?.point(0, 0)} />
      {!ready && <div className="scene-fallback" aria-hidden="true">
        <i /><i /><i />
      </div>}
      <div className="scene-orientation" role="group" aria-label="3D camera view">
        {ready && <>
          <button type="button" aria-pressed={view === 'perspective'} onClick={() => setView('perspective')}>Angle</button>
          <button type="button" aria-pressed={view === 'overhead'} onClick={() => setView('overhead')}>Overhead</button>
        </>}
      </div>
    </div>
    <figcaption>
      {step > 0 && <dl className="scene-device-labels">
        <div><dt>Left</dt><dd>Old settings</dd></div>
        <div data-spotlight="true"><dt>Middle · Test device</dt><dd>{step === 4 ? 'Old settings restored' : 'New settings'}</dd></div>
        <div><dt>Right</dt><dd>{step >= 2 ? 'Update held' : 'Waiting'}</dd></div>
      </dl>}
      <strong>{statuses[step]}</strong>
    </figcaption>
  </figure>;
}

import {
  AmbientLight, BoxGeometry, CatmullRomCurve3, CylinderGeometry, DirectionalLight,
  Group, HemisphereLight, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  OrthographicCamera, PointLight, Scene, SphereGeometry, TubeGeometry, Vector3,
  WebGLRenderer, type Material,
} from 'three';
import { events } from './trace';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

export type SceneView = 'perspective' | 'overhead';

const blue = '#9cb3ff';
const amber = '#ff905d';
const mint = '#61f0b5';

function material(color: string, metalness = 0.22, roughness = 0.38) {
  return new MeshStandardMaterial({ color, metalness, roughness });
}

function box(parent: Group, size: [number, number, number], surface: Material,
  x: number, y: number, z: number, rounded = false) {
  const geometry = rounded ? new RoundedBoxGeometry(...size, 3, 0.075) : new BoxGeometry(...size);
  const mesh = new Mesh(geometry, surface);
  mesh.position.set(x, y, z);
  parent.add(mesh);
  return mesh;
}

function board(x: number, z: number, angle: number) {
  const group = new Group();
  group.position.set(x, 0, z);
  group.rotation.y = angle;
  const platform = material('#141c35', 0.45);
  const pcb = material('#284d5a', 0.3);
  const chip = material('#171324', 0.25);
  const silver = material('#d5ccd8', 0.82, 0.29);
  const copper = material('#d8a77d', 0.74);
  const led = new MeshBasicMaterial({ color: blue });
  const frame = new MeshBasicMaterial({ color: blue, transparent: true, opacity: 0.46 });

  box(group, [1.84, 0.16, 2.72], platform, 0, .1, 0, true);
  box(group, [1.75, .025, 2.63], frame, 0, .185, 0, true);
  box(group, [1.57, .10, 2.45], pcb, 0, .237, 0, true);
  box(group, [.65, .095, .68], chip, 0, .344, .10, true);
  box(group, [.47, .03, .48], material('#3d3854'), 0, .398, .1, true);
  box(group, [.56, .22, .32], silver, 0, .38, -1.04, true);
  box(group, [.43, .11, .04], chip, 0, .38, -1.208);
  box(group, [.36, .055, .36], chip, .20, .32, .77);
  box(group, [.16, .05, .14], led, -.41, .328, -.69);
  for (const side of [-1, 1]) {
    for (let index = 0; index < 10; index++) {
      box(group, [.14, .024, .075], copper, side * .69, .304, -.89 + index * .195);
      box(group, [.09, .014, .025], silver, side * .36, .304, -.15 + index * .053);
    }
    box(group, [.045, .018, .55], copper, side * .51, .30, .42);
  }
  return { group, led, frame };
}

function cable(parent: Group, start: Vector3, end: Vector3) {
  const curve = new CatmullRomCurve3([
    start, new Vector3(start.x, .17, start.z + .30),
    new Vector3(end.x, .17, end.z - .30), end,
  ]);
  const surface = new MeshBasicMaterial({ color: '#586eaa', transparent: true, opacity: .48 });
  parent.add(new Mesh(new TubeGeometry(curve, 28, .032, 6, false), surface));
  return { curve, surface };
}

export function createFleetScene(canvas: HTMLCanvasElement) {
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
  renderer.setClearColor(0x000000, 0);
  const scene = new Scene();
  const camera = new OrthographicCamera(-5, 5, 3, -3, .05, 60);
  const assembly = new Group();
  scene.add(assembly);
  scene.add(new AmbientLight('#b8c5ff', 1.35), new HemisphereLight('#e4e5ff', '#252141', 2.2));
  const key = new DirectionalLight('#f7eeff', 2.25);
  key.position.set(1, 7, 4);
  const rim = new PointLight('#9784ff', 85, 21);
  rim.position.set(-3, 3, -2);
  scene.add(key, rim);

  const deck = material('#111a30', .30, .48);
  box(assembly, [8.65, .17, 5.55], deck, 0, -.04, .08, true);
  box(assembly, [8.45, .035, 5.34], material('#1e2945', .35), 0, .058, .08, true);
  const rails = new MeshBasicMaterial({ color: '#9d91f7', transparent: true, opacity: .3 });
  for (const side of [-1, 1]) {
    box(assembly, [8.08, .011, .019], rails, 0, .081, .08 + side * 2.46);
    box(assembly, [.019, .011, 4.94], rails, side * 4.04, .081, .08);
  }
  const hub = new Group();
  hub.position.set(0, 0, -1.60);
  box(hub, [1.62, .22, 1.04], material('#232941', .58), 0, .19, 0, true);
  box(hub, [1.48, .045, .89], material('#6d68a2', .52), 0, .315, 0, true);
  for (let index = 0; index < 6; index++) {
    box(hub, [.13, .022, .13], new MeshBasicMaterial({ color: index === 2 ? '#e3dcff' : '#a59cff' }),
      index * .21 - .525, .35, 0);
  }
  assembly.add(hub);
  const boards = [board(-2.60, 1.01, -.11), board(0, 1.20, 0), board(2.60, 1.01, .11)];
  const links = boards.map((node, index) => cable(
    assembly, new Vector3((index - 1) * .50, .19, -1.17),
    new Vector3(node.group.position.x, .19, node.group.position.z - 1.11),
  ));
  boards.forEach(node => assembly.add(node.group));
  const pulse = new Mesh(new SphereGeometry(.087, 12, 12), new MeshBasicMaterial({ color: blue }));
  pulse.visible = false;
  assembly.add(pulse);
  // Use aggregate outcomes. The replay does not specify individual completion order.
  const tokenGeometry = new SphereGeometry(.065, 8, 8);
  const onTime = new MeshBasicMaterial({ color: '#9eeaff' });
  const late = new MeshBasicMaterial({ color: amber });
  const restored = new MeshBasicMaterial({ color: mint });
  const readingTokens = [0, 1].map(index => {
    const record = events.find(event => event.event_id === (index === 0 ? 'baseline-reading' : 'candidate-reading'));
    return Array.from({ length: record?.scheduled ?? 0 }, (_, reading) => {
      const token = new Mesh(tokenGeometry, onTime);
      token.visible = false;
      assembly.add(token);
      const destination = new Vector3(
        boards[index].group.position.x + ((reading % 5) - 2) * .21,
        .73,
        boards[index].group.position.z + (Math.floor(reading / 5) - 1.5) * .25,
      );
      return { token, destination, isLate: reading < (record?.late ?? 0) };
    });
  });
  const tokenStart = new Vector3(0, .62, -1.45);
  const emphasis = new Mesh(new CylinderGeometry(.045, .045, .14, 12),
    new MeshBasicMaterial({ color: '#bec8ff' }));
  emphasis.position.set(0, .43, -.48);
  hub.add(emphasis);

  let step = 0;
  let view: SceneView = 'perspective';
  let frame = 0;
  let lastChange = performance.now();
  let active = true;
  let targetX = 0;
  let targetY = 0;
  const motionPreference = matchMedia('(prefers-reduced-motion: reduce)');
  const aim = new Vector3(0, .07, .12);

  function draw(now: number, settle = false) {
    const progress = Math.min(1, (now - lastChange) / 1750);
    const motion = !motionPreference.matches && !settle;
    const delivery = step === 1 || step === 4;
    const shot = motion && view === 'perspective' ? Math.sin(progress * Math.PI) ** 2 : 0;
    camera.zoom = 1 + shot * (delivery ? .19 : .08);
    aim.z = .12 + shot * (delivery ? .68 : .30);
    camera.lookAt(aim);
    camera.updateProjectionMatrix();

    const soften = motion ? .10 : 1;
    const desiredX = view === 'overhead' ? 0 : -.205 + targetY * .08;
    const desiredY = view === 'overhead' ? 0 : -.21 + targetX * .14;
    assembly.rotation.x += (desiredX - assembly.rotation.x) * soften;
    assembly.rotation.y += (desiredY - assembly.rotation.y) * soften;
    const lift = step === 1 || step === 2 || step === 3 ? .19 : .045;
    boards[1].group.position.y += (lift - boards[1].group.position.y) * soften;
    const signal = Math.min(1, progress / .56);
    pulse.visible = motion && signal < 1 && delivery;
    if (pulse.visible) {
      pulse.position.copy(links[1].curve.getPointAt(signal * signal * (3 - 2 * signal)));
      pulse.scale.setScalar(1 + Math.sin(signal * Math.PI) * .75);
    }
    const arrival = delivery ? Math.max(0, 1 - Math.abs(progress - .56) / .18) : 0;
    boards[1].frame.opacity = step >= 1 ? .76 + (motion ? arrival * .24 : 0) : .46;
    readingTokens.forEach((tokens, boardIndex) => {
      tokens.forEach(({ token, destination, isLate }, index) => {
        const delay = step === 4 && boardIndex === 1 ? .48 : 0;
        token.visible = step >= 2 && (!motion || progress >= delay);
        if (!token.visible) return;
        const travel = motion && (step === 2 || (step === 4 && boardIndex === 1))
          ? Math.min(1, Math.max(0, (progress - delay - index * .009) / (step === 4 ? .34 : .72)))
          : 1;
        token.position.lerpVectors(tokenStart, destination, travel);
        token.position.y += Math.sin(travel * Math.PI) * .48;
        token.material = step === 4 ? (boardIndex === 1 ? restored : onTime) : isLate ? late : onTime;
      });
    });
    renderer.render(scene, camera);
  }

  function renderWindow() {
    if (!active) return;
    cancelAnimationFrame(frame);
    lastChange = performance.now();
    if (motionPreference.matches) {
      draw(lastChange, true);
      return;
    }
    function animate(now: number) {
      draw(now);
      if (now - lastChange < 1850) frame = requestAnimationFrame(animate);
    }
    frame = requestAnimationFrame(animate);
  }

  function resize() {
    const bounds = canvas.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return;
    renderer.setSize(bounds.width, bounds.height, false);
    const aspect = bounds.width / bounds.height;
    const halfWidth = aspect < 1 ? 5.25 : 5.35;
    const halfHeight = halfWidth / aspect;
    camera.left = -halfWidth;
    camera.right = halfWidth;
    camera.top = halfHeight;
    camera.bottom = -halfHeight;
    camera.position.set(0, view === 'overhead' ? 11 : 8.8, view === 'overhead' ? .01 : 8.8);
    camera.lookAt(aim);
    camera.updateProjectionMatrix();
    draw(performance.now(), true);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(canvas);
  resize();

  return {
    setStep(next: number) {
      step = next;
      const color = step === 2 || step === 3 ? amber : step === 4 ? mint : blue;
      boards[1].led.color.set(color);
      boards[1].frame.color.set(color);
      links[1].surface.color.set(color);
      links[1].surface.opacity = step >= 1 ? .9 : .48;
      pulse.material.color.set(color);
      renderWindow();
    },
    setView(next: SceneView) {
      view = next;
      resize();
    },
    point(x: number, y: number) {
      if (view === 'overhead' || motionPreference.matches) return;
      targetX = x;
      targetY = y;
      if (active) draw(performance.now());
    },
    dispose() {
      active = false;
      cancelAnimationFrame(frame);
      observer.disconnect();
      const materials = new Set<Material>([onTime, late, restored]);
      const geometries = new Set<Mesh["geometry"]>();
      scene.traverse(object => {
        if (object instanceof Mesh) {
          geometries.add(object.geometry);
          if (!Array.isArray(object.material)) materials.add(object.material);
        }
      });
      geometries.forEach(geometry => geometry.dispose());
      materials.forEach(surface => surface.dispose());
      renderer.dispose();
    },
  };
}

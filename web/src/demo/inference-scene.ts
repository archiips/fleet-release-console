import * as THREE from 'three';

type Experiment = 'Drafting' | 'Diagnosis';

export function createInferenceScene(canvas: HTMLCanvasElement) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(37, 1, .1, 70);
  camera.position.set(0, 6.5, 9.8);
  camera.lookAt(0, .1, 0);
  scene.add(new THREE.HemisphereLight(0xe9dbff, 0x352753, 2));
  const key = new THREE.DirectionalLight(0xe8e4ff, 2.5);
  key.position.set(4, 9, 5);
  scene.add(key);

  const purple = 0xa18afa;
  const blue = 0x4dc4fb;
  const green = 0x53e0a2;
  const amber = 0xff935f;
  const mounts: THREE.Group[] = [];
  const packages: THREE.Mesh<THREE.BoxGeometry, THREE.MeshStandardMaterial>[] = [];
  const signals: THREE.Mesh<THREE.BoxGeometry, THREE.MeshStandardMaterial>[] = [];
  const mats = new Map<number, THREE.MeshStandardMaterial>();
  function box(x: number, y: number, z: number, color: number) {
    let material = mats.get(color);
    if (!material) {
      material = new THREE.MeshStandardMaterial({ color, roughness: .5, metalness: .25 });
      mats.set(color, material);
    }
    return new THREE.Mesh(new THREE.BoxGeometry(x, y, z), material);
  }

  const ground = box(10.9, .16, 5.4, 0x211b36);
  ground.position.y = -.28;
  scene.add(ground);
  for (let i = -5; i <= 5; i += 1) {
    const trace = box(.018, .012, 5.35, 0x3a305a);
    trace.position.set(i, -.18, 0);
    scene.add(trace);
  }
  for (let i = -2; i <= 2; i += 1) {
    const trace = box(10.9, .012, .018, 0x3a305a);
    trace.position.set(0, -.18, i);
    scene.add(trace);
  }

  [purple, blue, green].forEach(color => {
    const mount = new THREE.Group();
    const substrate = box(2.25, .18, 1.65, 0x4d416e);
    const chip = box(1.32, .28, 1.05, color);
    chip.position.y = .2;
    const core = box(.89, .055, .59, 0x252039);
    core.position.y = .37;
    mount.add(substrate, chip, core);
    for (const side of [-1, 1]) {
      for (let i = 0; i < 6; i += 1) {
        const pin = box(.22, .065, .072, 0xdfd0fb);
        pin.position.set(side * .79, .09, (i - 2.5) * .19);
        mount.add(pin);
      }
    }
    mounts.push(mount);
    packages.push(chip);
    scene.add(mount);
    const signal = box(.43, .23, .38, color);
    signals.push(signal);
    scene.add(signal);
  });
  const wordMaterials = new Map<string, THREE.SpriteMaterial>();
  function wordMaterial(word: string) {
    const cached = wordMaterials.get(word);
    if (cached) return cached;
    const image = document.createElement('canvas');
    image.width = 256;
    image.height = 96;
    const context = image.getContext('2d')!;
    context.fillStyle = '#161222';
    context.fillRect(2, 9, 252, 78);
    context.font = 'bold 48px system-ui';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillStyle = '#fff';
    context.fillText(word, 128, 48, 234);
    const texture = new THREE.CanvasTexture(image);
    texture.colorSpace = THREE.SRGBColorSpace;
    const material = new THREE.SpriteMaterial({ map: texture, transparent: true });
    wordMaterials.set(word, material);
    return material;
  }
  const words = ['The', 'cache', 'failed', 'warmed'].map(word => {
    const label = new THREE.Sprite(wordMaterial(word));
    label.scale.set(.65, .29, 1);
    scene.add(label);
    return label;
  });
  const stationLabels = mounts.map(mount => {
    const sign = new THREE.Sprite(wordMaterial(''));
    sign.scale.set(1.44, .44, 1);
    sign.position.set(0, .3, 1.04);
    mount.add(sign);
    return sign;
  });
  const replacement = box(.43, .23, .38, green);
  scene.add(replacement);

  const lineMaterial = new THREE.LineBasicMaterial({ color: 0xa189ed });
  const paths = [0, 1].map(() => {
    const path = new THREE.Line(new THREE.BufferGeometry(), lineMaterial);
    scene.add(path);
    return path;
  });
  const vector = (x: number, y: number, z: number) => new THREE.Vector3(x, y, z);
  const draft = [vector(-3.5, 0, 0), vector(0, 0, 0), vector(3.5, 0, 0)];
  const diagnosis = [vector(-3.4, 0, -1.45), vector(-3.4, 0, 1.45), vector(2.8, 0, 0)];
  const targets = signals.map(() => new THREE.Vector3());
  const starts = signals.map(() => new THREE.Vector3());
  const colors = [purple, blue, green];
  let mode: Experiment | undefined;
  let frame = 0;
  let disposed = false;

  function resize() {
    if (disposed) return;
    const { width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.fov = width < 540 ? 62 : 36;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(canvas);

  function show(next: Experiment, step: number, animate: boolean) {
    cancelAnimationFrame(frame);
    const swapped = next !== mode;
    mode = next;
    const lane = next === 'Drafting' ? draft : diagnosis;
    mounts.forEach((mount, index) => mount.position.copy(lane[index]));
    const names = next === 'Drafting' ? ['Draft', 'Verifier', 'Reader'] : ['Trace', 'Server log', 'Evidence join'];
    stationLabels.forEach((sign, index) => { sign.material = wordMaterial(names[index]); });
    packages.forEach((chip, index) => { chip.material = mats.get(colors[index])!; });
    paths.forEach((path, index) => {
      path.geometry.dispose();
      const endpoints = next === 'Drafting' ? [lane[index], lane[index + 1]] : [lane[index], lane[2]];
      path.geometry = new THREE.BufferGeometry().setFromPoints(endpoints.map(point => point.clone().setY(.06)));
    });

    replacement.visible = next === 'Drafting' && step === 2;
    signals.forEach((mesh, index) => {
      starts[index].copy(mesh.position);
      mesh.material = mats.get(colors[index])!;
      mesh.visible = next === 'Drafting' || index < 2;
      if (next === 'Drafting') {
        const destination = lane[step];
        targets[index].set(destination.x + (index - 1) * .72, .62, 0);
        mesh.material = mats.get(step === 2 ? green : purple)!;
        if (index === 2 && step >= 1) {
          mesh.material = mats.get(amber) ?? (replacement.material.clone());
          if (!mats.has(amber)) { mesh.material.color.set(amber); mats.set(amber, mesh.material); }
          targets[index].set(step === 1 ? .4 : 1.25, .26, 1.65);
        }
      } else {
        const destination = step === 2 ? lane[2] : lane[index];
        targets[index].set(destination.x + (step === 1 ? 1 : 0), .62,
          destination.z + (step === 2 ? (index - .5) * .53 : 0));
      }
    });
    replacement.position.set(draft[2].x + .72, .62, 0);
    words.forEach((label, index) => {
      label.visible = next === 'Drafting' ? index !== 3 || replacement.visible : index < 2;
      label.material = wordMaterial((next === 'Drafting'
        ? ['The', 'cache', 'failed', 'warmed']
        : ['Trace T1', 'Log L1'])[index] ?? '');
    });

    const started = performance.now();
    function tick(now: number) {
      const progress = animate && !swapped ? Math.min(1, (now - started) / 760) : 1;
      signals.forEach((mesh, index) => {
        mesh.position.lerpVectors(starts[index], targets[index], progress * progress * (3 - 2 * progress));
        if (progress < 1) mesh.position.y += Math.sin(progress * Math.PI) * .65;
      });
      words.forEach((label, index) => {
        label.position.copy(index === 3 ? replacement.position : signals[index].position);
        label.position.y += .4;
      });
      renderer.render(scene, camera);
      if (progress < 1) frame = requestAnimationFrame(tick);
    }
    resize();
    tick(started);
  }

  return { show, dispose() {
    disposed = true;
    observer.disconnect();
    cancelAnimationFrame(frame);
    scene.traverse(object => {
      if (object instanceof THREE.Mesh || object instanceof THREE.Line) object.geometry.dispose();
    });
    mats.forEach(material => material.dispose());
    wordMaterials.forEach(material => { material.map?.dispose(); material.dispose(); });
    lineMaterial.dispose();
    renderer.dispose();
  } };
}

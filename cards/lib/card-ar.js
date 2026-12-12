// Shared AR viewer for the Christmas cards: tracks the printed artwork with MindAR (in the phone browser)
// and makes the layered model rise up out of the card. The model follows the paper as it moves.
import * as THREE from 'three';
import { MindARThree } from './mindar/mindar-image-three.prod.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const easeOutBack = t => { const c1 = 1.5, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
const easeOutCubic = t => 1 - Math.pow(1 - t, 3);
const clamp01 = t => Math.min(1, Math.max(0, t));

/**
 * cfg: { target, model, scale, artAspect, standAt }
 *   scale      anchor units per model metre (the printed marker is 1 unit wide)
 *   artAspect  printed marker height / width
 *   standAt    where the back of the model stands, 0 = card centre, 1 = top edge of the art (default 0.9)
 * ui: { container, onProgress(fraction), onFound(), onLost(), onReady() }
 */
export async function startCard(cfg, ui) {
  const mind = new MindARThree({
    container: ui.container, imageTargetSrc: cfg.target,
    uiLoading: 'no', uiScanning: 'no', uiError: 'no',
    filterMinCF: 0.0001, filterBeta: 0.001, missTolerance: 5, warmupTolerance: 3,
  });
  const { renderer, scene, camera } = mind;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  scene.add(new THREE.HemisphereLight(0xffffff, 0x9a8f80, 2.2));
  const sun = new THREE.DirectionalLight(0xffffff, 1.4); sun.position.set(0.3, -0.6, 1); scene.add(sun);

  const anchor = mind.addAnchor(0);
  const rise = new THREE.Group();   // stands the model up: model +Y -> out of the paper, model front (+Z) -> card bottom
  rise.rotation.x = Math.PI / 2;
  const grow = new THREE.Group();   // animated: height and layer spread
  rise.add(grow); anchor.group.add(rise);

  let mixer = null, t0 = -1, s = 1, ready = false;
  const loader = new GLTFLoader();
  const modelP = new Promise((res, rej) => loader.load(cfg.model, res,
    e => ui.onProgress && e.total && ui.onProgress(e.loaded / e.total), rej)).then(gltf => {
    const model = gltf.scene;
    const box = new THREE.Box3().setFromObject(model);
    s = cfg.scale;                                           // anchor units per model metre (1 unit = printed marker width)
    const backY = (cfg.artAspect / 2) * (cfg.standAt ?? 0.9);
    rise.position.set(0, backY + box.min.z * s, 0);           // back of the model at backY
    grow.add(model); grow.scale.set(s, 0.001, s * 0.15);
    if (gltf.animations.length) {
      mixer = new THREE.AnimationMixer(model);
      gltf.animations.forEach(a => mixer.clipAction(a).play());
    }
    ready = true; ui.onReady && ui.onReady();
    if (anchor.group.visible) t0 = performance.now();
  });

  anchor.onTargetFound = () => { t0 = performance.now(); ui.onFound && ui.onFound(); };
  anchor.onTargetLost = () => { ui.onLost && ui.onLost(); };

  await mind.start();
  const clock = new THREE.Clock();
  renderer.setAnimationLoop(() => {
    const dt = clock.getDelta();
    if (ready) {
      if (mixer) mixer.update(dt);
      if (t0 >= 0) {
        const t = (performance.now() - t0) / 1100;
        const g = Math.max(0.001, easeOutBack(clamp01(t / 0.75)));
        const d = 0.15 + 0.85 * easeOutCubic(clamp01((t - 0.35) / 0.65));
        grow.scale.set(s, s * g, s * d);
      }
    }
    renderer.render(scene, camera);
  });
  await modelP;
  return { stop: () => { renderer.setAnimationLoop(null); mind.stop(); } };
}

/**
 * Entry point: const dispose = await mountScene3D(host, {version: "after"}).
 * Call dispose() when removing the viewer. Each host supports one active mount.
 * Place this import map before any imports (paths relative to web/index.html):
 * <script type="importmap">{"imports":{"three":"./vendor/three.module.js"}}</script>
 * <button type="button" onclick="const host=document.createElement('section'); this.replaceWith(host); import('./scene3d.js').then(m=>m.mountScene3D(host))">Explore site in 3D</button>
 * The module loads its own scoped stylesheet. See 3d.html for a persistent host.
 */
import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';

const mounts = new WeakMap();
const colors = {sewer: 0x995529, water: 0x266691, storm: 0x777c7c,
  fixed: 0x198152, engineer: 0xbc7912};
const vector = (p, y = 0) => new THREE.Vector3(p[0], y, -p[1]);
const tilt = new THREE.Vector3(-.40, .68, 1).normalize();
const plan = new THREE.Vector3(0, 1, .001).normalize();

function stylesheet() {
  const href = new URL('./scene3d.css', import.meta.url).href;
  if (![...document.querySelectorAll('link[rel="stylesheet"]')].some(link => link.href === href)) {
    const link = document.createElement('link');
    Object.assign(link, {rel: 'stylesheet', href});
    document.head.append(link);
  }
}

function line(points, color, opacity = 1) {
  const material = new THREE.LineBasicMaterial({color, transparent: opacity < 1, opacity, depthWrite: false});
  return new THREE.Line(new THREE.BufferGeometry().setFromPoints(points), material);
}

function mesh(geometry, color, opacity = 1) {
  const material = new THREE.MeshStandardMaterial({color, roughness: .9, transparent: opacity < 1,
    opacity, depthWrite: opacity === 1, side: THREE.DoubleSide});
  return new THREE.Mesh(geometry, material);
}

function footprint(points, color, opacity, bottom, top = bottom) {
  const shape = new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x, y)));
  const geometry = top === bottom ? new THREE.ShapeGeometry(shape) :
    new THREE.ExtrudeGeometry(shape, {depth: top - bottom, bevelEnabled: false});
  geometry.rotateX(-Math.PI / 2);
  const solid = mesh(geometry, color, opacity);
  solid.position.y = bottom;
  return solid;
}

function pipe(group, entity, elevation, color) {
  const pts = entity.points.map(p => vector(p, elevation));
  const radius = (entity.size_in ?? 1) / 24; // Untagged service laterals use a schematic stroke.
  for (let i = 1; i < pts.length; i++) {
    const axis = pts[i].clone().sub(pts[i - 1]);
    const tube = mesh(new THREE.CylinderGeometry(radius, radius, axis.length(), 12), color);
    tube.position.copy(pts[i - 1]).addScaledVector(axis, .5);
    tube.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), axis.normalize());
    group.add(tube);
  }
  // Keep small-diameter centerlines legible at the sheet-wide scale.
  group.add(line(pts, color));
}

function sheetNote(entity) {
  // Model-space lettering and insertion point come from the tagged DXF MTEXT.
  const lines = entity.text.split('\n');
  const width = entity.width;
  const height = entity.char_height * 1.55 * (lines.length + 1);
  const canvas = document.createElement('canvas');
  canvas.width = 1024;
  canvas.height = Math.ceil(1024 * height / width);
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#fffefa';
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  const size = entity.char_height * canvas.width / width;
  ctx.font = size+'px monospace';
  ctx.fillStyle = '#3c403a';
  lines.forEach((s, i) => ctx.fillText(s, size, (i+1)*size*1.55, canvas.width-size*2));
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const paper = new THREE.Mesh(new THREE.PlaneGeometry(width, height).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({map: texture}));
  const [x,y] = entity.points[0];
  paper.position.copy(vector([x+width/2, y-height/2], .12));
  const outline = [[x,y], [x+width,y], [x+width,y-height], [x,y-height], [x,y]];
  const group = new THREE.Group();
  group.add(paper, line(outline.map(p => vector(p,.18)), 0x888881));
  return group;
}

function makeModel(model, depths) {
  const group = new THREE.Group();
  const features = new Map();
  const site = new THREE.Box3();
  for (const e of Object.values(model.entities)) {
    const g = new THREE.Group();
    const p = e.points[0];
    const edge = (color, closed) => line((closed ? [...e.points, p] : e.points).map(pt => vector(pt, .08)), color);
    let part;
    switch (e.layer) {
      case 'SS-MAIN': pipe(g, e, depths[e.layer], colors.sewer); break;
      case 'W-MAIN': case 'W-SVC': pipe(g, e, depths[e.layer], colors.water); break;
      case 'SS-MH': {
        const [bottom, top] = depths[e.layer];
        part = mesh(new THREE.CylinderGeometry(4, 4, top - bottom, 20), colors.sewer);
        part.position.copy(vector(p, (bottom + top) / 2));
        g.add(part);
        break;
      }
      case 'W-METER':
        part = mesh(new THREE.BoxGeometry(5, 1, 5), colors.water);
        part.position.copy(vector(p, depths[e.layer]));
        g.add(part);
        break;
      case 'EX-STORM':
        g.add(footprint(e.points, colors.storm, .85, ...depths[e.layer]));
        break;
      case 'SS-ESMT': g.add(footprint(e.points, 0xb8a286, .30, .04), edge(0x928777, true)); break;
      case 'ROW': g.add(edge(0x777872, false)); break;
      case 'LOTS': g.add(edge(0xa7a7a0, true)); break;
      case 'NOTES': case 'STAMPS':
        g.add(sheetNote(e));
        g.visible = false;
        break;
      default: // A sheet annotation gets a locator at its true DXF insertion point when selected.
        part = mesh(new THREE.RingGeometry(2, 3, 24).rotateX(-Math.PI / 2), 0x565955);
        part.position.copy(vector(p, .15));
        g.add(part);
        g.visible = false;
    }
    if (g.visible) e.points.forEach(pt => site.expandByPoint(vector(pt)));
    features.set(e.id, g);
    group.add(g);
  }

  const slab = site.clone().expandByScalar(22);
  const {min, max} = slab;
  const corners = [[min.x, -min.z], [max.x, -min.z], [max.x, -max.z], [min.x, -max.z]];
  group.add(footprint(corners, 0xe2e1d8, .17, -11, depths.ground),
    footprint(model.row_band, 0xd0cec1, .21, .02));
  const grid = [];
  for (let x = Math.ceil(min.x / 25) * 25; x < max.x; x += 25)
    grid.push(new THREE.Vector3(x, 0, min.z), new THREE.Vector3(x, 0, max.z));
  for (let z = Math.ceil(min.z / 25) * 25; z < max.z; z += 25)
    grid.push(new THREE.Vector3(min.x, 0, z), new THREE.Vector3(max.x, 0, z));
  group.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(grid),
    new THREE.LineBasicMaterial({color: 0xb5b5ad, transparent: true, opacity: .35, depthWrite: false})));
  // A diffuse contact shadow under the cut face, rendered once as a tiny texture.
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const ctx = canvas.getContext('2d');
  ctx.shadowColor = '#48473e';
  ctx.shadowBlur = 6;
  ctx.fillStyle = '#48473e';
  ctx.fillRect(8, 8, 112, 112);
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry((max.x-min.x)*1.12,(max.z-min.z)*1.12),
    new THREE.MeshBasicMaterial({map: new THREE.CanvasTexture(canvas), transparent: true, opacity: .12, depthWrite: false}));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.copy(slab.getCenter(new THREE.Vector3()));
  shadow.position.y = -12;
  shadow.renderOrder = -2;
  group.add(shadow);
  return {group, features, site};
}

function release(group) {
  group.traverse(object => {
    object.geometry?.dispose();
    object.material?.map?.dispose();
    object.material?.dispose();
  });
  group.removeFromParent();
}

function viewer(root, renderer, data, version, signal) {
  root.innerHTML = `
    <div class="s3-toolbar"><div role="group" aria-label="Plan version"><button data-version="before">Before</button><button data-version="after">After</button></div>
    <button class="s3-reset">Reset view</button></div>
    <div class="s3-stage"><span class="s3-note">Schematic depths for illustration</span><span class="s3-pin" hidden></span></div>
    <div class="s3-controls"><span>Review replay</span><div class="s3-deltas" role="group" aria-label="Locate a review item"></div></div>
    <div class="s3-readout" role="status"></div>
    <details class="s3-excerpt" hidden><summary>Read sheet text</summary><pre></pre></details>
    <div class="s3-key"><span>Sewer</span><span>Water</span><span>Existing storm</span></div>
    <p class="s3-help">Drag to orbit · Scroll to zoom · Use arrow keys and + / − on the view</p>`;
  const get = s => root.querySelector(s);
  const stage = get('.s3-stage'), pin = get('.s3-pin'), canvas = renderer.domElement;
  stage.prepend(canvas);
  canvas.tabIndex = 0;
  canvas.setAttribute('aria-label', 'Utility plan cut-away. Arrow keys orbit. Plus and minus zoom.');
  const world = new THREE.Scene();
  world.background = new THREE.Color(0xf4f4f1);
  world.add(new THREE.HemisphereLight(0xfffdf7, 0xd4d4cf, 2));
  const light = new THREE.DirectionalLight(0xfff8ec, 2);
  light.position.set(-350, 700, 240);
  world.add(light);
  const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, .1, 6000);
  const controls = new OrbitControls(camera, canvas);
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  controls.enableDamping = !motion.matches;
  controls.minZoom = .15;
  controls.maxZoom = 160;
  controls.maxPolarAngle = Math.PI * .49;
  const listen = (element, event, fn) => element.addEventListener(event, fn, {signal});
  let model, selected, anchor, dimension, flight, pulseTime = 0, tinted = [];
  let frame = 0, lastTime = 0, visible = false, span = 1, width = 1, height = 1;
  function schedule() {
    if (visible && !document.hidden && !frame && !signal.aborted) frame = requestAnimationFrame(draw);
  }
  function draw(time) {
    frame = 0;
    const dt = lastTime ? Math.min(time - lastTime, 64) : 0;
    lastTime = time;
    if (flight) {
      flight.elapsed += dt;
      const t = motion.matches ? 1 : Math.min(1, flight.elapsed / flight.duration);
      const ease = t*t*(3-2*t);
      controls.target.lerpVectors(flight.from, flight.to, ease);
      camera.position.copy(flight.direction.clone().lerp(tilt, ease).normalize()
        .multiplyScalar(1800)).add(controls.target);
      camera.zoom = Math.exp(THREE.MathUtils.lerp(flight.logZoom, Math.log(flight.zoom), ease));
      camera.updateProjectionMatrix();
      if (t === 1) flight = null;
    }
    const moving = controls.update();
    pulseTime = motion.matches ? 0 : Math.max(0, pulseTime - dt);
    for (const {material, hue} of tinted) {
      material.color.copy(hue).multiplyScalar(1 + .55 * Math.sin(pulseTime / 135) ** 2);
    }
    renderer.render(world, camera);
    if (anchor) {
      const pt = anchor.clone().project(camera);
      pin.hidden = Math.abs(pt.x) > 1 || Math.abs(pt.y) > 1 || Math.abs(pt.z) > 1;
      pin.style.left = Math.min(Math.max((pt.x+1)*width/2, pin.offsetWidth/2+4), width-pin.offsetWidth/2-4)+'px';
      pin.style.top = Math.max(30, (1-pt.y)*height/2-8)+'px';
    }
    if (moving || flight || pulseTime) schedule();
    else lastTime = 0;
  }
  function resize() {
    if (!stage.clientWidth || !stage.clientHeight) return;
    width = stage.clientWidth; height = stage.clientHeight;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(width, height, false);
    const aspect = width / height;
    const size = model.site.getSize(new THREE.Vector3());
    span = Math.max(size.z + 65, (size.x + 100) / aspect);
    camera.left = -span * aspect / 2; camera.right = -camera.left;
    camera.top = span / 2; camera.bottom = -camera.top;
    camera.updateProjectionMatrix();
    schedule();
  }
  function fly(target, zoom, duration) {
    flight = {from: controls.target.clone(), to: target, elapsed: 0, duration,
      direction: camera.position.clone().sub(controls.target).normalize(), logZoom: Math.log(camera.zoom), zoom};
    schedule();
  }
  function clearSelection() {
    for (const {material, original} of tinted) material.color.copy(original);
    tinted = [];
    if (dimension) { release(dimension); dimension = null; }
    for (const [id, group] of model.features) if (data.versions[version].entities[id]?.text) group.visible = false;
    pin.hidden = true;
    anchor = null;
    get('.s3-excerpt').hidden = true;
    get('.s3-excerpt').open = false;
  }
  function focus(item) {
    clearSelection();
    selected = item;
    for (const b of get('.s3-deltas').children) b.setAttribute('aria-pressed', String(+b.dataset.delta === item?.delta));
    const readout = get('.s3-readout');
    const versionName = version === 'after' ? 'Revised' : 'Original';
    if (!item) {
      readout.textContent = versionName + ' utility plan';
      fly(model.site.getCenter(new THREE.Vector3()), 1, 900);
      return;
    }
    const check = item[version];
    const ids = new Set([...check.entity_ids, ...(version === 'after' ? item.changed_ids : []),
      ...(check.dimension?.entity_ids ?? [])]);
    const entities = data.versions[version].entities;
    const fixed = item.status === 'fixed';
    const hue = new THREE.Color(fixed ? colors.fixed : colors.engineer);
    const bounds = new THREE.Box3();
    for (const id of ids) {
      const group = model.features.get(id);
      if (!group) continue;
      group.visible = true;
      bounds.expandByObject(group);
      group.traverse(({material}) => {
        if (material && !material.map) tinted.push({material, original: material.color.clone(), hue});
      });
    }
    let target = bounds.getCenter(new THREE.Vector3());
    let extent = bounds.getSize(new THREE.Vector3());
    const sheetText = [...ids].map(id => entities[id]).find(e => e?.text && e.layer !== 'ANNO');
    let label = [...ids].filter(id => entities[id] && !entities[id].text).join(' · ');
    if (sheetText) {
      label = sheetText.id;
      get('.s3-excerpt').hidden = false;
      get('.s3-excerpt pre').textContent = sheetText.text;
    } else if (bounds.isEmpty()) {
      // The original plan has no sewer stamp. Use its revised insertion as a location only.
      const revised = data.versions.after.entities[check.entity_ids[0]];
      target = revised ? vector(revised.points[0]) : model.site.getCenter(new THREE.Vector3());
      label = 'Absent on original sheet';
    }
    if (check.dimension) {
      const [a,b] = check.dimension.points.map(p => vector(p, 1));
      dimension = new THREE.Group();
      const side = b.clone().sub(a).normalize();
      const tick = new THREE.Vector3(-side.z, 0, side.x).multiplyScalar(1.4);
      dimension.add(line([a,b], hue));
      for (const [i,p] of [a,b].entries()) {
        const layer = entities[check.dimension.entity_ids[i]].layer;
        dimension.add(line([p.clone().sub(tick),p.clone().add(tick)], hue),
          line([p, vector(check.dimension.points[i], data.elevations[layer])], hue, .75));
      }
      world.add(dimension);
      target = a.clone().lerp(b, .5);
      extent.set(70, 0, 58);
      label = check.measured+' '+check.units+' (min '+check.limit+' '+check.units+')';
    }
    anchor = target.clone();
    if (sheetText) anchor.copy(vector(sheetText.points[0]));
    pin.textContent = label;
    pin.dataset.state = fixed ? 'fixed' : 'engineer';
    readout.textContent = 'Δ'+item.delta+' · '+item.title+' — '+item.status+'. '+versionName+' sheet: '+check.message;
    const focusSpan = Math.max(50, extent.z * .85, extent.x * height/width) * 1.35;
    pulseTime = 2100;
    fly(target, THREE.MathUtils.clamp(span/focusSpan, .35, controls.maxZoom), 850);
  }

  for (const item of data.items) {
    const b = document.createElement('button');
    b.type = 'button'; b.textContent = 'Δ'+item.delta; b.dataset.delta = item.delta;
    b.title = item.title; b.setAttribute('aria-label', b.textContent+' · '+item.title);
    listen(b, 'click', () => focus(item));
    get('.s3-deltas').append(b);
  }
  function build(next) {
    if (model) { clearSelection(); release(model.group); }
    version = next;
    model = makeModel(data.versions[version], data.elevations);
    world.add(model.group);
    for (const b of root.querySelectorAll('[data-version]')) b.setAttribute('aria-pressed', String(b.dataset.version === version));
    resize();
  }
  build(version);
  controls.target.copy(model.site.getCenter(new THREE.Vector3()));
  camera.position.copy(controls.target).addScaledVector(motion.matches ? tilt : plan, 1800);
  controls.update();
  focus(null);
  flight.duration = 1900;
  for (const b of root.querySelectorAll('[data-version]')) listen(b, 'click', () => {
    if (b.dataset.version !== version) { build(b.dataset.version); focus(selected); }
  });
  listen(get('.s3-reset'), 'click', () => focus(null));
  controls.addEventListener('start', () => { flight = null; });
  controls.addEventListener('change', schedule);
  listen(canvas, 'keydown', event => {
    const actions = {ArrowLeft: () => controls.rotateLeft(.15), ArrowRight: () => controls.rotateLeft(-.15),
      ArrowUp: () => controls.rotateUp(.12), ArrowDown: () => controls.rotateUp(-.12),
      '+': () => controls.dollyIn(.8), '=': () => controls.dollyIn(.8), '-': () => controls.dollyOut(.8)};
    if (!Object.hasOwn(actions, event.key)) return;
    event.preventDefault(); flight = null; actions[event.key](); schedule();
  });
  listen(motion, 'change', () => { controls.enableDamping = !motion.matches; schedule(); });
  function visibility() {
    cancelAnimationFrame(frame); frame = 0; lastTime = 0; schedule();
  }
  const observer = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; visibility(); });
  observer.observe(stage);
  listen(document, 'visibilitychange', visibility);
  const resizer = new ResizeObserver(resize);
  resizer.observe(stage);
  return () => {
    cancelAnimationFrame(frame); observer.disconnect(); resizer.disconnect(); controls.dispose();
    if (dimension) release(dimension);
    release(model.group);
  };
}

export async function mountScene3D(container, {version = 'after'} = {}) {
  if (!['before','after'].includes(version)) throw new TypeError('Choose before or after.');
  mounts.get(container)?.();
  stylesheet();
  const root = document.createElement('section');
  root.className = 's3';
  root.setAttribute('aria-label', 'Site cut-away');
  root.textContent = 'Loading site cut-away…';
  container.append(root);
  const controller = new AbortController();
  let renderer, cleanViewer;
  function dispose() {
    if (controller.signal.aborted) return;
    controller.abort();
    cleanViewer?.();
    renderer?.dispose();
    renderer?.forceContextLoss();
    root.remove();
    mounts.delete(container);
  }
  mounts.set(container, dispose);
  try {
    renderer = new THREE.WebGLRenderer({antialias: true, powerPreference: 'low-power'});
  } catch {
    root.textContent = 'The 3D cut-away requires WebGL. The sheet comparison is available in the plan review.';
    return dispose;
  }
  try {
    const response = await fetch(new URL('./data/scene.json', import.meta.url), {signal: controller.signal});
    if (!response.ok) throw new Error('Scene data unavailable');
    const data = await response.json();
    if (!controller.signal.aborted) cleanViewer = viewer(root, renderer, data, version, controller.signal);
  } catch (error) {
    if (!controller.signal.aborted) {
      root.textContent = 'The site cut-away could not load. Reopen the view to try again.';
      console.error(error);
    }
  }
  return dispose;
}

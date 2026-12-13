// Entry point: mountReplay(container, parsedReview) installs a launch button and loads replay.css.
// Pass an existing <button> to use it as the launcher, or a wrapper to append one.
// playReplay() opens (or restarts) the most recently mounted replay.
// The returned cleanup function removes this instance, including its dialog.
const stylesheet = new URL('replay.css', import.meta.url).href;
const duration = 20000; // Presentation clock only.
const clamp = value => Math.min(1, Math.max(0, value));
let current;

function element(tag, className, content) {
  const node = document.createElement(tag);
  node.className = className;
  if (content != null) node.textContent = content;
  return node;
}

function label(node, content) {
  if (node.textContent !== content) node.textContent = content;
}

function button(content, className = '') {
  const node = element('button', className, content);
  node.type = 'button';
  return node;
}

function sheetImage(src, alt) {
  const node = element('img', 'rr-image');
  node.src = src;
  node.alt = alt;
  node.draggable = false;
  return node;
}

function measure(check) {
  return [check.measured, check.units].filter(v => v != null && v !== '').join(' ');
}

export function playReplay() {
  current?.start();
}

export function mountReplay(container, review) {
  current?.dispose();
  if (![...document.styleSheets].some(s => s.href === stylesheet) &&
      !document.querySelector(`link[href="${stylesheet}"]`)) {
    const link = element('link', '');
    link.rel = 'stylesheet';
    link.href = stylesheet;
    document.head.append(link);
  }

  const useExisting = container instanceof HTMLButtonElement;
  const launcher = useExisting ? container : button('▶ Play the review', 'rr-launch');
  if (!useExisting) container.append(launcher);
  const dialog = element('dialog', 'rr-dialog');
  dialog.setAttribute('aria-label', 'Utility plan review replay');
  dialog.innerHTML = `
    <div class="rr-head"><div><p class="rr-kicker">Redline / Review replay</p>
      <h2 class="rr-heading" aria-live="polite"></h2></div>
      <button type="button" class="rr-close" aria-label="Close replay">×</button></div>
    <div class="rr-layout">
      <section class="rr-drawing" aria-label="Utility plan sheet">
        <div class="rr-band"><strong>Utility plan</strong><span>${review.sheet || 'C-4.0'}</span></div>
        <div class="rr-canvas"><div class="rr-sheet"></div></div>
        <div class="rr-caption"><span class="rr-sheet-state"></span><strong></strong></div>
      </section>
      <section class="rr-tasks" aria-label="Review tasks"><div class="rr-band"><strong>Task register</strong>
        <span class="rr-task-count"></span></div><ol></ol></section>
    </div>
    <div class="rr-foot"><div class="rr-track" role="progressbar" aria-label="Replay progress"
      aria-valuemin="0" aria-valuemax="100"><i></i></div>
      <div class="rr-controls"><button type="button" class="rr-toggle">Pause</button>
      <button type="button" class="rr-skip">Skip to end</button></div></div>`;
  document.body.append(dialog);
  const get = selector => dialog.querySelector(selector);
  const sheet = get('.rr-sheet');
  sheet.style.aspectRatio = String(review.aspect);
  const before = sheetImage(review.before_image, 'Original Raleigh utility plan');
  const after = sheetImage(review.after_image, 'Revised Raleigh utility plan');
  const scan = element('div', 'rr-scan');
  sheet.append(before);
  const progress = get('.rr-track');
  const fill = progress.firstElementChild;
  const heading = get('.rr-heading');
  const caption = get('.rr-caption strong');
  const sheetState = get('.rr-sheet-state');
  const count = get('.rr-task-count');
  const toggle = get('.rr-toggle');
  const skip = get('.rr-skip');
  const fixed = review.items.filter(item => item.status === 'fixed');
  const rows = review.items.map(item => {
    const [l,t,r,b] = item.box;
    const box = element('div', 'rr-box');
    Object.assign(box.style, {left: l*100+'%', top: t*100+'%', width: (r-l)*100+'%', height: (b-t)*100+'%'});
    const marker = element('span', 'rr-marker', 'Δ'+item.delta);
    box.title = 'Δ'+item.delta+' · '+item.title;
    box.append(marker);
    const patch = item.status === 'fixed' ? sheetImage(review.after_image, '') : null;
    if (patch) sheet.append(patch);
    const chip = element('li', 'rr-chip');
    const title = element('strong', 'rr-title', item.title);
    const delta = element('span', 'rr-delta', 'Δ'+item.delta);
    const status = element('span', 'rr-status');
    const detail = element('div', 'rr-detail');
    chip.append(delta, title, status, detail);
    let approval;
    if (item.needs_engineer) {
      approval = button('Approve as engineer (demo)', 'rr-approval');
      approval.onclick = () => {
        approval.textContent = 'Approved locally (demo)';
        approval.disabled = true;
      };
      chip.append(approval);
    }
    get('.rr-tasks ol').append(chip);
    const script = item.script?.split('\n').filter(line => line.trim()).slice(0, 2).join('\n') || item.needs_engineer;
    return {item, patch, box, marker, chip, status, detail, approval, script, fixIndex: fixed.indexOf(item)};
  });
  sheet.append(after, ...rows.map(row => row.box), scan);
  const total = rows.length;
  const summary = review.counts.fixed+' fixed by Droids · '+review.counts.needs_engineer+' for the engineer';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let elapsed = 0, origin = 0, frame = 0, running = false;
  let lastFocusedChip = null;
  function draw() {
    const t = elapsed;
    const end = t >= duration;
    const deciding = t >= 16400;
    const verifying = t >= 9900;
    const writing = t >= 5500;
    const board = t >= 3300;
    label(heading, end ? summary : deciding ? 'Needs the engineer' : verifying ? 'Vercel Sandbox re-checks everything'
      : writing ? 'Factory Droids, in parallel' : board ? 'Vercel Board: '+total+' tasks'
      : 'Checking sheet '+(review.sheet || 'C-4.0')+' against the Raleigh rules: '+total+' fail');
    const position = clamp(t / 3100);
    scan.hidden = board;
    scan.style.left = position*100+'%';
    after.hidden = !end;
    label(sheetState, end ? 'After' : verifying ? 'Re-check' : 'Before');
    let note = 'Checking plan geometry';
    let latest = -1, visibleTasks = 0, activeChip = null;
    let focus = null; // the fix being re-checked (or the engineer's item): the camera zooms to it
    rows.forEach(({item, patch, box, marker, chip, status, detail, approval, script, fixIndex}, i) => {
      const [l,tBox,r,b] = item.box;
      const center = (l+r)/2;
      const reveal = fixIndex < 0 ? 0 : clamp((t-9900-fixIndex*6200/fixed.length)/650);
      const pending = Boolean(item.needs_engineer) && deciding;
      if (!end && ((verifying && !deciding && reveal > 0) || pending)) focus = item;
      box.hidden = end || (deciding ? !pending : verifying ? !(reveal > 0 && reveal < 1) : position < center);
      const pop = clamp((position-center)*18);
      marker.style.scale = board ? '1' : String(.8+.2*pop);
      box.classList.toggle('rr-amber', pending);
      box.style.opacity = pending ? String(.76+.24*Math.cos((t-16400)/260)) : '1';
      if (!board && position >= center && center > latest) {
        latest = center;
        note = 'Δ'+item.delta+' · '+item.title;
      }
      if (patch) {
        patch.hidden = reveal === 0 || end;
        if (reveal > 0 && !end) patch.style.clipPath = `inset(${100*tBox}% ${100*(1-l-(r-l)*reveal)}% ${100*(1-b)}% ${100*l}%)`;
      }
      const arrive = clamp((t-3300-i*1450/total)/340);
      chip.hidden = arrive === 0;
      if (arrive > 0) {
        visibleTasks++;
        if (!writing) activeChip = chip;
      }
      if ((verifying && reveal > 0) || pending) activeChip = chip;
      chip.style.opacity = String(arrive);
      chip.style.transform = arrive < 1 ? 'translateX('+((1-arrive)*16)+'px)' : 'none';
      const checked = reveal === 1;
      chip.dataset.state = pending ? 'engineer' : checked ? 'checked' : writing ? 'writing' : 'ready';
      label(status, pending ? 'Needs the engineer' : checked ? measure(item.before)+' → '+measure(item.after)
        : writing ? 'Droid writing fix…' : 'ready');
      let body = '';
      if (pending) body = item.needs_engineer;
      else if (checked) {
        const v = item.verdict;
        body = (v.accepted ? '✓ accepted' : 'rejected')+' · '+v.regressions+(v.regressions === 1 ? ' regression' : ' regressions');
      } else if (writing) body = script.slice(0, Math.ceil(script.length*clamp((t-5500)/3500)));
      label(detail, body);
      if (approval) approval.hidden = !end;
      if (verifying && reveal > 0 && !deciding) note = 'Δ'+item.delta+' · '+item.title;
    });
    if (focus && !reduced.matches) {
      const [l, tt, r, bb] = focus.box;
      const k = Math.min(3.2, Math.max(1, .55 / Math.max(r - l, bb - tt)));
      const x = Math.min(0, Math.max(1 - k, .5 - (l + r) / 2 * k));
      const y = Math.min(0, Math.max(1 - k, .5 - (tt + bb) / 2 * k));
      sheet.style.transform = `translate(${x * 100}%, ${y * 100}%) scale(${k})`;
    } else sheet.style.transform = '';

    if (activeChip && (activeChip !== lastFocusedChip || (end && !skip.disabled))) {
      const list = activeChip.parentElement;
      const bottom = activeChip.getBoundingClientRect().bottom - list.getBoundingClientRect().bottom;
      if (bottom > 0) list.scrollTop += bottom + 6;
      lastFocusedChip = activeChip;
    }
    if (board && !verifying) note = writing ? 'Droids drafting responses' : 'Redlines assigned to board tasks';
    if (deciding) note = end ? 'Revised utility plan' : rows.find(row => row.item.needs_engineer)?.item.title || '';
    label(caption, note);
    label(count, visibleTasks+' / '+total);
    fill.style.transform = 'scaleX('+t/duration+')';
    progress.setAttribute('aria-valuenow', Math.round(100*t/duration));
    label(toggle, end ? '↻ Play again' : running ? 'Pause' : 'Resume');
    skip.disabled = end;
  }

  function stop() {
    cancelAnimationFrame(frame);
    running = false;
  }
  function finish() {
    stop();
    elapsed = duration;
    draw();
  }
  function tick(now) {
    if (!running) return;
    elapsed = Math.min(duration, Math.max(0, now-origin));
    if (elapsed === duration) return finish();
    draw();
    frame = requestAnimationFrame(tick);
  }
  function resume() {
    running = true;
    origin = performance.now()-elapsed;
    draw();
    frame = requestAnimationFrame(tick);
  }
  function start() {
    stop();
    elapsed = 0;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    get('.rr-tasks ol').scrollTop = 0;
    lastFocusedChip = null;
    if (reduced.matches) finish();
    else resume();
    toggle.focus({preventScroll:true});
  }
  function motionChanged() {
    if (dialog.open && reduced.matches) finish();
  }
  toggle.onclick = () => {
    if (elapsed === duration) start();
    else if (running) {
      elapsed = Math.min(duration, performance.now()-origin);
      stop();
      draw();
    } else resume();
  };
  skip.onclick = () => { finish(); toggle.focus(); };
  get('.rr-close').onclick = () => dialog.close();
  dialog.addEventListener('close', () => { if (!dialog.open) stop(); });
  launcher.addEventListener('click', start);
  reduced.addEventListener('change', motionChanged);
  function dispose() {
    stop();
    reduced.removeEventListener('change', motionChanged);
    launcher.removeEventListener('click', start);
    dialog.remove();
    if (!useExisting) launcher.remove();
    if (current?.start === start) current = null;
  }
  current = {start, dispose};
  return dispose;
}

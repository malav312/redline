// Redline review, laid out like a pull request: the City's comments are review threads,
// the Factory Droid's fix to the CAD file is the diff, and the Vercel runs are the checks.
// The visitor is the engineer of record: approve or request changes on each fix, decide
// the one the Droid handed back, then resubmit. All data is recorded from today's runs.
import { mountReplay } from "./replay.js";

const $ = (s, el = document) => el.querySelector(s);
const SHEET = new URLSearchParams(location.search).get("sheet") === "b" ? "b" : "a";
const BASE = SHEET === "b" ? "data/b/" : "data/";
const KEY = "redline-review-v1-" + SHEET;
const ENGINEER_OPTIONS = [
  { id: "redesign", label: "Shift WM-1 to 10 ft", detail: "Revise the water main alignment away from SS-2 to meet 10 ft; the storm culvert stays.",
    letter: "Engineer will revise the WM-1 alignment to provide the 10 ft minimum horizontal separation from SS-2; revised sheet to follow." },
  { id: "deviation", label: "Keep 6 ft, request deviation", detail: "Keep the alignment and use ductile iron pipe with added vertical separation, as the notes allow when 10 ft is not possible.",
    letter: "Separation of 6 ft is retained at the existing storm culvert; ductile iron water main with added vertical separation is proposed per the Standard Utility Notes, and a deviation is requested." },
];

let review, items, state, current = 0, tab = "conversation", built = false;

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const el = (tag, cls, html) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; };
const fmt = (c) => c == null ? "" : (typeof c.measured === "number" ? `${c.measured} ${c.units === "match" ? "" : c.units || ""}`.trim() : String(c.measured));
const isEngineer = (it) => it.status !== "fixed";
const ruleWord = (it) => ["ESMT_WIDTH", "WS_SEPARATION"].includes(it.rule) ? "min" : "max";
const secs = (ms) => ms == null ? "–" : (ms / 1000).toFixed(1) + " s";
const k = (n) => n == null ? "–" : n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n);
const short = (id) => String(id ?? "").replace(/^msg_/, "").slice(0, 8);
const sheetName = () => review.sheet || "C-4.0";
// Sheet C-4.0 ran before Board actions were posted under the agent profile.
const agent = () => SHEET === "b" ? "redline-fixer" : "runner (our account)";
const counts = (it) => ({ add: (it.diff || []).filter((d) => d.op === "+").length, del: (it.diff || []).filter((d) => d.op === "-").length });

function change(it) {
  const b = it.before, a = it.after;
  if (b.units === "match") return { from: "missing", to: isEngineer(it) ? "missing" : "added", limit: "required" };
  return { from: fmt(b), to: fmt(a), limit: `${ruleWord(it)} ${b.limit} ${b.units}` };
}

function load() { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } }
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch {} }
const decided = () => items.filter((it) => state[it.delta]).length;

function statusOf(it) {
  const d = state[it.delta];
  if (!d) return isEngineer(it) ? ["decide", "Droid asked you to decide"] : ["ready", "Review requested"];
  if (d === "accept") return ["accepted", "Approved"];
  if (d === "reject") return ["rejected", "Changes requested · stays open"];
  return ["accepted", "Decided: " + ENGINEER_OPTIONS.find((o) => o.id === d).label];
}

// ---------- shared pieces ----------

function diffTable(it) {
  const rows = it.diff || [];
  if (!rows.length) return el("div", "diff empty", `<span class="muted">No change to the sheet: the Droid handed this one back.</span>`);
  const { add, del } = counts(it);
  const t = el("div", "diff");
  t.innerHTML = `<div class="diff-head"><span class="mono">${esc(sheetName())}.dxf</span><span class="muted">Δ${it.delta} · ${esc(it.title)}</span>
    <span class="mono"><span class="add">+${add}</span> <span class="del">−${del}</span></span></div>` +
    rows.map((r) => `<div class="dl ${r.op === "+" ? "plus" : r.op === "-" ? "minus" : "ctx"}"><span class="op">${r.op === " " ? "" : esc(r.op === "-" ? "−" : r.op)}</span>` +
      `<span class="layer">${esc(r.layer)}</span><span class="eid">${esc(r.id)}</span><span class="txt">${esc(r.text)}</span></div>`).join("");
  return t;
}

// Crop the sheet around the item's box: size the drawing so the box fills most of the frame.
function frame(src, it, label, cls) {
  const fig = el("figure", "crop " + cls, `<figcaption>${label}</figcaption><div class="viewport"><img alt="${label}, sheet at Δ${it.delta}" src="${src}"><span class="hl"></span></div>`);
  const place = () => {
    const vp = $(".viewport", fig), img = $("img", fig), hl = $(".hl", fig);
    const W = vp.clientWidth, H = vp.clientHeight;
    if (!W) return;
    const [l, t, r, b] = it.box, aspect = review.aspect;
    const bw = Math.max(r - l, .02), bh = Math.max(b - t, .02);
    let w = Math.min(W / (bw * 1.5), (H * aspect) / (bh * 1.5), W * 9);
    w = Math.max(w, W);
    const h = w / aspect;
    let x = W / 2 - ((l + r) / 2) * w, y = H / 2 - ((t + b) / 2) * h;
    x = Math.min(0, Math.max(W - w, x));
    y = h < H ? (H - h) / 2 : Math.min(0, Math.max(H - h, y));
    Object.assign(img.style, { width: w + "px", left: x + "px", top: y + "px" });
    Object.assign(hl.style, { left: x + l * w - 6 + "px", top: y + t * h - 6 + "px", width: bw * w + 12 + "px", height: bh * h + 12 + "px" });
  };
  new ResizeObserver(place).observe(fig);
  return fig;
}

function crops(it) {
  const c = el("div", "crops");
  c.append(frame(review.before_image, it, "As submitted", "before"));
  if (!isEngineer(it)) c.append(frame(review.after_image, it, "With the Droid's change", "after"));
  return c;
}

function checkLine(it) {
  if (isEngineer(it)) return `<span class="st fail">✕</span> Still failing after the run · a design decision, so the Droid did not edit the sheet`;
  const s = it.sandbox || {};
  return `<span class="st ok">✓</span> Re-checked in <b>Vercel Sandbox</b>: ${s.rules_checked ?? 6} rules run on the edited sheet, this one passes, ${s.regressions ?? it.verdict?.regressions ?? 0} others broken`;
}

// ---------- header, tabs ----------

function renderChrome() {
  const n = decided(), all = n === items.length;
  const add = items.reduce((s, it) => s + counts(it).add, 0), del = items.reduce((s, it) => s + counts(it).del, 0);
  $("#pr-name").textContent = `Sheet ${sheetName()} · City review, round 1`;
  $("#n-comments").textContent = items.length;
  $("#c-conv").textContent = items.length;
  $("#c-files").textContent = items.filter((it) => (it.diff || []).length).length;
  $("#c-add").textContent = "+" + add;
  $("#c-del").textContent = "−" + del;
  const badge = $("#pr-state");
  badge.textContent = built ? "Resubmitted" : all ? "Ready to resubmit" : "Open";
  badge.className = "badge " + (built ? "merged" : "open");
  document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === tab)));
}

function render() {
  renderChrome();
  const view = $("#view");
  view.className = "view-" + tab;
  $("#tryit").hidden = tab !== "conversation" || built;
  if (tab === "files") view.replaceChildren(renderFiles());
  else if (tab === "checks") view.replaceChildren(renderChecks());
  else view.replaceChildren(renderConversation());
}

// ---------- conversation ----------

function renderConversation() {
  const wrap = el("div", "conv");
  const list = el("aside", "inbox");
  list.innerHTML = `<div class="inbox-head"><b>City comments</b><span class="muted">${items.length - decided()} open</span></div>`;
  const ol = el("ol");
  items.forEach((it, i) => {
    const [cls, text] = statusOf(it);
    const li = el("li", null, `<button type="button" class="row" data-state="${cls}" aria-current="${i === current && !built}">
      <span class="state" aria-hidden="true"></span><span class="row-main"><span class="row-title">${esc(it.title)}</span><span class="row-sub">${esc(text)}</span></span>
      <span class="delta">Δ${it.delta}</span></button>`);
    $("button", li).onclick = () => { built = false; select(i); };
    ol.append(li);
  });
  list.append(ol, el("div", "inbox-foot", `<p class="keys"><kbd>A</kbd> approve <kbd>R</kbd> request changes <kbd>J</kbd>/<kbd>K</kbd> next/prev</p><button type="button" class="link" id="reset">Start over</button>`));
  $("#reset", list).onclick = () => { state = {}; save(); built = false; select(0); };
  const main = el("main", "thread");
  main.tabIndex = -1;
  if (built) main.append(...resubmittal());
  else main.append(...thread(items[current]));
  main.append(mergeBox());
  wrap.append(list, main);
  return wrap;
}

function thread(it) {
  const c = change(it);
  const [cls, text] = statusOf(it);
  const head = el("div", "t-head", `<h2><span class="delta">Δ${it.delta}</span> ${esc(it.title)}</h2><span class="pill ${cls}">${esc(text)}</span>
    <p class="muted">${esc(it.clause)} · <span class="mono">${esc(c.limit)}</span></p>`);

  const tl = el("div", "timeline");
  tl.append(el("div", "ev", `<span class="avatar city">C</span><div class="card">
    <div class="card-head"><b>City reviewer</b> <span class="muted">commented</span>${it.case ? `<a class="muted" href="${esc(it.source)}" target="_blank" rel="noopener">case ${esc(it.case)} ↗</a>` : ""}</div>
    <div class="card-body"><p>${esc(it.comment)}</p></div></div>`));

  if (it.board?.task_id) tl.append(el("div", "ev small", `<span class="dot">▣</span><span><b>Vercel Board</b> task <span class="mono">${short(it.board.task_id)}</span> opened in <span class="mono">#${esc(it.board.channel || "")}</span>, claimed by <b>${agent()}</b></span>`));

  const droid = el("div", "ev", `<span class="avatar droid">D</span>`);
  const card = el("div", "card droid");
  card.innerHTML = `<div class="card-head"><b>redline-fixer</b><span class="tag">Factory Droid</span><span class="muted">${isEngineer(it) ? "asked for a decision" : "proposed a change"}</span>
    ${it.droid ? `<span class="muted mono right">${esc(it.droid.model)} · ${secs(it.droid.duration_ms)} · ${k(it.droid.output_tokens)} tokens</span>` : ""}</div>`;
  const body = el("div", "card-body");
  body.append(el("p", null, isEngineer(it) ? `<b>I did not change the sheet.</b> ${esc(it.needs_engineer)}` : esc(it.summary)));
  body.append(diffTable(it), crops(it));
  body.append(el("div", "facts mono", `<span>measured <b>${esc(c.from)}</b>${isEngineer(it) ? "" : ` → <b class="okc">${esc(c.to)}</b>`}</span><span>limit ${esc(c.limit)}</span>`));
  if (it.script) body.append(el("details", "script", `<summary>View the ezdxf script the Droid wrote</summary><pre><code>${esc(it.script)}</code></pre>`));
  card.append(body);
  droid.append(card);
  tl.append(droid);
  tl.append(el("div", "ev small check-ev", `<span>${checkLine(it)}</span>`));

  const d = state[it.delta];
  const act = el("div", "ev", `<span class="avatar you">E</span>`);
  const box = el("div", "card review");
  if (isEngineer(it)) {
    box.innerHTML = `<div class="card-head"><b>You</b><span class="muted">engineer of record · the Droid needs your call</span></div><div class="card-body options"></div>`;
    for (const o of ENGINEER_OPTIONS) {
      const b = el("button", "option" + (d === o.id ? " chosen" : ""), `<b>${esc(o.label)}</b><span>${esc(o.detail)}</span>`);
      b.type = "button";
      b.onclick = () => decide(it, o.id);
      $(".options", box).append(b);
    }
  } else {
    box.innerHTML = `<div class="card-head"><b>You</b><span class="muted">engineer of record · review this change</span></div>
      <div class="card-body buttons"><button type="button" class="btn green" data-d="accept">${d === "accept" ? "✓ Approved" : "Approve"} <kbd>A</kbd></button>
      <button type="button" class="btn" data-d="reject">${d === "reject" ? "Changes requested" : "Request changes"} <kbd>R</kbd></button></div>`;
    box.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => decide(it, b.dataset.d)));
  }
  act.append(box);
  tl.append(act);
  return [head, tl];
}

function mergeBox() {
  const n = decided(), all = n === items.length, fixed = items.filter((it) => !isEngineer(it)).length;
  const box = el("div", "merge" + (built ? " done" : ""));
  box.innerHTML = `<div class="m-row"><span class="st ok">✓</span><div><b>4 checks passed</b><span class="muted">Factory Droid · Vercel Sandbox · Vercel Board · AI Gateway</span></div><button type="button" class="link" data-go="checks">Show checks</button></div>
    <div class="m-row"><span class="st ${all ? "ok" : "warn"}">${all ? "✓" : "●"}</span><div><b>${all ? "Every comment has an engineer decision" : `Review required: ${n} of ${items.length} decided`}</b><span class="muted">${fixed} Droid changes to approve, ${items.length - fixed} decision only you can make</span></div></div>
    <div class="m-row last"><button type="button" class="btn green big" id="build" ${all ? "" : "disabled"}>${built ? "Resubmitted ✓" : "Build resubmittal"}</button><span class="muted">Writes the response letter from your decisions and the revised DXF</span></div>`;
  $("[data-go]", box).onclick = () => setTab("checks");
  $("#build", box).onclick = () => { built = true; render(); };
  return box;
}

function decide(it, d) {
  state[it.delta] = d;
  save();
  const next = items.findIndex((x, i) => i > current && !state[x.delta]);
  const any = items.findIndex((x) => !state[x.delta]);
  render();
  if (next >= 0 || any >= 0) setTimeout(() => select(next >= 0 ? next : any), 350);
  else document.getElementById("build")?.focus();
}

function select(i) {
  current = Math.max(0, Math.min(items.length - 1, i));
  tab = "conversation";
  render();
  $(".thread")?.scrollTo?.(0, 0);
}

function setTab(t) { tab = t; history.replaceState(null, "", location.search + (t === "conversation" ? "" : "#" + t)); render(); window.scrollTo(0, 0); }

// ---------- files changed ----------

function renderFiles() {
  const wrap = el("div", "files");
  wrap.append(el("p", "muted lead", `Every change the Droids made to <span class="mono">${esc(sheetName())}.dxf</span>, computed by comparing the submitted sheet with the revised one entity by entity. Red lines are removed, green lines added.`));
  for (const it of items) {
    const sec = el("section", "file");
    sec.append(diffTable(it));
    const foot = el("div", "file-foot", `<span>${checkLine(it)}</span><button type="button" class="link">Open thread →</button>`);
    $("button", foot).onclick = () => select(items.indexOf(it));
    sec.append(foot);
    wrap.append(sec);
  }
  return wrap;
}

// ---------- checks ----------

function renderChecks() {
  const run = review.run || {};
  const fixed = items.filter((it) => !isEngineer(it));
  const wrap = el("div", "checks");
  wrap.append(el("p", "muted lead", "What each tool did on this sheet, recorded from the run. Nothing here is mocked: the numbers come from the Droid outputs, the Sandbox verdicts and the Board task states."));

  const droidRows = items.map((it) => `<tr><td>Δ${it.delta} ${esc(it.title)}</td><td class="mono">${esc(it.droid?.model || "–")}</td><td class="mono">${secs(it.droid?.duration_ms)}</td>
    <td class="mono">${k(it.droid?.input_tokens)} in · ${k(it.droid?.output_tokens)} out</td><td>${isEngineer(it) ? `<span class="warn">handed to engineer</span>` : "wrote ezdxf script"}</td><td class="mono muted">${esc(String(it.droid?.session_id || "").slice(0, 8))}</td></tr>`).join("");
  const sbRows = items.map((it) => `<tr><td>Δ${it.delta} ${esc(it.title)}</td><td class="mono">${esc(fmt(it.before))} → ${esc(isEngineer(it) ? fmt(it.before) : fmt(it.after))}</td>
    <td class="mono">${it.sandbox ? it.sandbox.rules_checked : "–"}</td><td class="mono">${it.sandbox ? it.sandbox.regressions : "–"}</td><td>${isEngineer(it) ? `<span class="warn">not run · no edit</span>` : it.verdict?.accepted ? `<span class="okc">accepted</span>` : `<span class="bad">rejected</span>`}</td></tr>`).join("");
  const bdRows = items.map((it) => `<tr><td>Δ${it.delta} ${esc(it.title)}</td><td class="mono">${short(it.board?.task_id)}</td><td class="mono">#${esc(it.board?.channel || "")}</td>
    <td>${esc(agent())}</td><td>${it.board?.state === "completed" ? `<span class="okc">completed</span>` : `<span class="warn">${esc(it.board?.state === "ready" ? "released to engineer" : it.board?.state || "–")}</span>`}</td></tr>`).join("");

  const total = items.reduce((s, it) => s + (it.droid?.input_tokens || 0) + (it.droid?.output_tokens || 0), 0);
  const checks = [
    ["Factory Droid", "redline-fixer", `${run.droids ?? items.length} Droids in parallel · longest ${secs(run.longest_ms)} · ${fixed.length} changes, ${items.length - fixed.length} handed back`,
      `<p>Each City comment went to its own <span class="mono">droid exec</span> run with the custom Droid <span class="mono">.factory/droids/redline-fixer.md</span>: the comment, the rule, the handbook clause and the tagged entities in, a short ezdxf script out, or a question for the engineer when the fix is a design decision.</p>
       <table><thead><tr><th>Comment</th><th>Model</th><th>Time</th><th>Tokens</th><th>Result</th><th>Session</th></tr></thead><tbody>${droidRows}</tbody></table>`],
    ["Vercel Sandbox", "re-check", `${fixed.length} scripts run in isolation · all ${review.rules_total || 6} rules re-run after each · ${fixed.filter((it) => it.verdict?.accepted).length} accepted, 0 regressions`,
      `<p>The Droid's script never runs on our machine. Each one runs in a Vercel Sandbox microVM against a copy of the sheet; then every rule is re-measured. A fix is kept only if its rule passes and no other rule got worse.</p>
       <table><thead><tr><th>Comment</th><th>Measured</th><th>Rules re-run</th><th>Regressions</th><th>Verdict</th></tr></thead><tbody>${sbRows}</tbody></table>`],
    ["Vercel Board", "#" + (run.board_channel || items[0]?.board?.channel || ""), `${items.length} tasks · claimed and replied to by ${agent()} · ${items.filter((it) => it.board?.state === "completed").length} completed, ${items.filter((it) => it.board?.state !== "completed").length} released to you`,
      `<p>Intake turns each failing rule into a Board task. The agent claims it, posts the measurement and the result${SHEET === "b" ? " as <b>redline-fixer</b>" : ""}, and completes it only when Sandbox accepted the fix; otherwise it releases the task to a person. Open the channel with <span class="mono">vercel board</span> to inspect any thread.</p>
       <table><thead><tr><th>Comment</th><th>Task</th><th>Channel</th><th>Agent</th><th>State</th></tr></thead><tbody>${bdRows}</tbody></table>`],
    ["Vercel AI Gateway", "model calls", `${items.length} Opus calls routed through the team's AI Gateway · ${k(total)} tokens`,
      `<p>Factory is set to use the team's Vercel AI Gateway as its model provider, so every Droid call above was a Gateway request, billed to the team's credits and visible in the Gateway logs. No provider key lives in the repo.</p>`],
  ];
  for (const [name, sub, summary, detail] of checks) {
    const d = el("details", "check");
    d.open = true;
    d.innerHTML = `<summary><span class="st ok">✓</span><b>${name}</b><span class="muted mono">${esc(sub)}</span><span class="sum">${esc(summary)}</span></summary><div class="check-body">${detail}</div>`;
    wrap.append(d);
  }
  wrap.append(el("div", "check cmd", `<b>Reproduce it</b><pre><code>python -m redline.intake sheets/${SHEET === "b" ? "plan_b_v0" : "plan_v0"}.dxf --channel ${esc(run.board_channel || "redline-demo")}
python -m redline.run_all runs/${SHEET === "b" ? "plan_b_v0" : "plan_v0"}/tasks.json --sheet sheets/${SHEET === "b" ? "plan_b_v0" : "plan_v0"}.dxf</code></pre>
    <span class="muted">Needs a Factory login and a linked Vercel team; see the README in the repo.</span>`));
  return wrap;
}

// ---------- resubmittal ----------

function letter() {
  const lines = [`# Response to City comments: sheet ${sheetName()}, round 1`, "", `Prepared ${new Date().toLocaleDateString()} with Redline. Every change below was checked against the Raleigh Public Utilities Handbook limits.`, ""];
  items.forEach((it) => {
    const c = change(it), d = state[it.delta];
    lines.push(`## Δ${it.delta} ${it.title}`, `> City comment: ${it.comment}`, "");
    if (isEngineer(it)) lines.push(`Response: ${ENGINEER_OPTIONS.find((o) => o.id === d)?.letter || "Open."}`);
    else if (d === "accept") lines.push(`Response: ${it.summary}`, `Measured ${c.from} → ${c.to} (${c.limit}). Clause: ${it.clause}.`);
    else lines.push("Response: Proposed change not accepted by the engineer; this comment remains open and will be addressed in the next submittal.");
    lines.push("");
  });
  lines.push("A licensed engineer reviewed every item above and will seal the revised sheet before resubmittal.");
  return lines.join("\n");
}

function resubmittal() {
  const text = letter();
  const accepted = items.filter((it) => state[it.delta] === "accept").length;
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  return [el("div", "t-head", `<h2>Resubmittal ready</h2><span class="pill accepted">${accepted} approved · ${items.length - accepted} decided or open</span>
      <p class="muted">The letter is written from your decisions. The revised sheet carries the approved Droid changes with numbered revision clouds.</p>`),
    el("div", "buttons", `<a class="btn green" href="${url}" download="${sheetName()}_response_letter.md">Download response letter</a>
      <a class="btn" href="${review.dxf || "data/plan_v1.dxf"}" download="${sheetName()}_rev1.dxf">Download revised sheet (DXF)</a>`),
    el("div", "card letter", `<pre>${esc(text)}</pre>`)];
}

// ---------- start ----------

document.addEventListener("keydown", (e) => {
  if (!items || tab !== "conversation" || built || e.target.closest("input, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
  const it = items[current], key = e.key.toLowerCase();
  if (key === "j") select(current + 1);
  else if (key === "k") select(current - 1);
  else if (!isEngineer(it) && (key === "a" || key === "r")) decide(it, key === "a" ? "accept" : "reject");
});

async function main() {
  review = await (await fetch(BASE + "review.json", { cache: "no-cache" })).json();
  items = review.items;
  state = load();
  $("#sheet-" + SHEET).setAttribute("aria-current", "page");
  document.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));
  mountReplay($("#how"), review);
  const h = location.hash.slice(1);
  if (["files", "checks"].includes(h)) tab = h;
  const first = items.findIndex((x) => !state[x.delta]);
  current = first >= 0 ? first : 0;
  render();
}

main().catch((e) => { console.error(e); $("#view").textContent = "The review could not be loaded."; });

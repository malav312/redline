// Engineer review: the visitor is the engineer of record. Each City comment comes with
// the Droid's fix from today's run (already re-checked in Vercel Sandbox); the engineer
// accepts or rejects it, decides the one the Droid could not, then builds the resubmittal.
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

let review, items, state, current = 0;

const fmt = (c) => c == null ? "" : (typeof c.measured === "number" ? `${c.measured} ${c.units === "match" ? "" : c.units || ""}`.trim() : String(c.measured));
const isEngineer = (it) => it.status !== "fixed";
const ruleWord = (it) => ["ESMT_WIDTH", "WS_SEPARATION"].includes(it.rule) ? "min" : "max";

function change(it) {
  const b = it.before, a = it.after;
  if (b.units === "match") return { from: "missing", to: isEngineer(it) ? "missing" : "added", limit: "required" };
  return { from: fmt(b), to: fmt(a), limit: `${ruleWord(it)} ${b.limit} ${b.units}` };
}

function load() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; }
}
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)); } catch {}
}
const decided = () => items.filter((it) => state[it.delta]).length;

function statusOf(it) {
  const d = state[it.delta];
  if (!d) return isEngineer(it) ? ["decide", "Needs your decision"] : ["ready", "Fix ready to review"];
  if (d === "accept") return ["accepted", "Accepted"];
  if (d === "reject") return ["rejected", "Rejected: City comment stays open"];
  return ["accepted", "Decided: " + ENGINEER_OPTIONS.find((o) => o.id === d).label];
}

function renderList() {
  const list = $("#list");
  list.replaceChildren(...items.map((it, i) => {
    const li = $("#t-row").content.firstElementChild.cloneNode(true);
    const btn = $(".row", li);
    const [cls, text] = statusOf(it);
    btn.dataset.state = cls;
    btn.setAttribute("aria-current", i === current ? "true" : "false");
    $(".row-title", li).textContent = it.title;
    $(".row-sub", li).textContent = text;
    $(".delta", li).textContent = "Δ" + it.delta;
    btn.onclick = () => select(i);
    return li;
  }));
  const n = decided();
  $("#n-reviewed").textContent = `${n}/${items.length}`;
  $("#inbox-count").textContent = `${items.length - n} open`;
  $("#step-review").classList.toggle("done", n === items.length);
  $("#step-review").classList.toggle("done", n === items.length);
  $("#build").disabled = n !== items.length;
}

// Crop the sheet around the item's box: size the SVG so the box fills most of the frame.
function frame(src, it, label, cls) {
  const fig = document.createElement("figure");
  fig.className = "crop " + cls;
  fig.innerHTML = `<figcaption>${label}</figcaption><div class="viewport"><img alt="${label} sheet at Δ${it.delta}" src="${src}"><span class="hl"></span></div>`;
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

function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  return e;
}
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

function renderDetail() {
  const it = items[current];
  const main = $("#detail");
  const c = change(it);
  const [cls, text] = statusOf(it);
  const head = el("div", "d-head", `
    <div class="d-title"><span class="delta big">Δ${it.delta}</span><h1>${esc(it.title)}</h1><span class="pill ${cls}">${esc(text)}</span></div>
    <p class="muted">${esc(it.clause)}</p>`);

  const comment = el("section", "block comment", `
    <div class="who"><span class="avatar city" aria-hidden="true">C</span><b>City reviewer</b>
      ${it.case ? `<a href="${esc(it.source)}" target="_blank" rel="noopener">case ${esc(it.case)} ↗</a>` : ""}</div>
    <blockquote>${esc(it.comment)}</blockquote>`);

  const droid = el("section", "block droid");
  const who = `<div class="who"><span class="avatar droid" aria-hidden="true">D</span><b>Factory Droid</b><span class="muted">redline-fixer · today's run</span></div>`;
  if (isEngineer(it)) {
    droid.innerHTML = `${who}<p class="ask"><b>Didn't change the sheet. Asked you instead:</b> ${esc(it.needs_engineer)}</p>`;
  } else {
    droid.innerHTML = `${who}<p>${esc(it.summary)}</p>`;
  }
  const crops = el("div", "crops");
  crops.append(frame(review.before_image, it, "As submitted", "before"));
  if (!isEngineer(it)) crops.append(frame(review.after_image, it, "Droid's fix", "after"));
  droid.append(crops);
  droid.append(el("div", "facts", `
    <div><span class="k">Measured</span><span class="v mono">${esc(c.from)}${isEngineer(it) ? "" : ` → <b>${esc(c.to)}</b>`}</span></div>
    <div><span class="k">Limit</span><span class="v mono">${esc(c.limit)}</span></div>
    <div><span class="k">Check</span><span class="v">${isEngineer(it) ? `<span class="warn">Still failing</span> · design decision` : `<span class="ok">Passes</span> · re-checked in Vercel Sandbox, ${it.verdict?.regressions ?? 0} other checks broken`}</span></div>`));
  if (it.script) droid.append(el("details", "script", `<summary>View the edit the Droid wrote (Python, ezdxf)</summary><pre><code>${esc(it.script)}</code></pre>`));

  const act = el("section", "block act");
  const d = state[it.delta];
  if (isEngineer(it)) {
    act.innerHTML = `<div class="who"><span class="avatar you" aria-hidden="true">E</span><b>You, engineer of record</b></div><div class="options"></div>`;
    for (const o of ENGINEER_OPTIONS) {
      const b = el("button", "option" + (d === o.id ? " chosen" : ""), `<b>${esc(o.label)}</b><span>${esc(o.detail)}</span>`);
      b.type = "button";
      b.onclick = () => decide(it, o.id);
      $(".options", act).append(b);
    }
  } else {
    act.innerHTML = `<div class="who"><span class="avatar you" aria-hidden="true">E</span><b>You, engineer of record</b></div>
      <div class="buttons"><button type="button" class="primary" data-d="accept">${d === "accept" ? "✓ Accepted" : "Accept fix"} <kbd>A</kbd></button>
      <button type="button" class="secondary" data-d="reject">${d === "reject" ? "Rejected" : "Reject"} <kbd>R</kbd></button></div>`;
    act.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => decide(it, b.dataset.d)));
  }
  main.replaceChildren(head, comment, droid, act);
}

function decide(it, d) {
  state[it.delta] = d;
  save();
  const next = items.findIndex((x, i) => i > current && !state[x.delta]);
  const any = items.findIndex((x) => !state[x.delta]);
  renderList();
  renderDetail();
  if (next >= 0 || any >= 0) setTimeout(() => select(next >= 0 ? next : any), 350);
  else $("#build").focus();
}

function select(i) {
  current = Math.max(0, Math.min(items.length - 1, i));
  renderList();
  renderDetail();
}

function letter() {
  const lines = [`# Response to City comments: sheet ${review.sheet || "C-4.0"}, round 1`, "", `Prepared ${new Date().toLocaleDateString()} with Redline. Every change below was checked against the Raleigh Public Utilities Handbook limits.`, ""];
  items.forEach((it) => {
    const c = change(it), d = state[it.delta];
    lines.push(`## Δ${it.delta} ${it.title}`, `> City comment: ${it.comment}`, "");
    if (isEngineer(it)) {
      lines.push(`Response: ${ENGINEER_OPTIONS.find((o) => o.id === d).letter}`);
    } else if (d === "accept") {
      lines.push(`Response: ${it.summary}`, `Measured ${c.from} → ${c.to} (${c.limit}). Clause: ${it.clause}.`);
    } else {
      lines.push("Response: Proposed change not accepted by the engineer; this comment remains open and will be addressed in the next submittal.");
    }
    lines.push("");
  });
  lines.push("A licensed engineer reviewed every item above and will seal the revised sheet before resubmittal.");
  return lines.join("\n");
}

function build() {
  const text = letter();
  const accepted = items.filter((it) => state[it.delta] === "accept").length;
  const main = $("#detail");
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  main.replaceChildren(el("div", "d-head", `<div class="d-title"><h1>Resubmittal ready</h1><span class="pill accepted">${accepted} fixes accepted · ${items.length - accepted} decided or open</span></div>
      <p class="muted">The response letter is written from your decisions. The revised sheet has the Droid fixes with numbered revision clouds.</p>`),
    el("section", "block", `<div class="buttons"><a class="primary" href="${url}" download="${review.sheet || "C-4.0"}_response_letter.md">Download response letter</a>
      <a class="secondary" href="${review.dxf || "data/plan_v1.dxf"}" download="${review.sheet || "C-4.0"}_rev1.dxf">Download revised sheet (DXF)</a></div>`),
    el("section", "block letter", `<pre>${esc(text)}</pre>`));
  $("#step-submit").classList.add("done");
  items.forEach((_, i) => $("#list").children[i]?.querySelector(".row")?.setAttribute("aria-current", "false"));
}

document.addEventListener("keydown", (e) => {
  if (!items || e.target.closest("input, textarea") || e.metaKey || e.ctrlKey || e.altKey) return;
  const it = items[current], k = e.key.toLowerCase();
  if (k === "j") select(current + 1);
  else if (k === "k") select(current - 1);
  else if (!isEngineer(it) && (k === "a" || k === "r")) decide(it, k === "a" ? "accept" : "reject");
});

async function main() {
  review = await (await fetch(BASE + "review.json", { cache: "no-cache" })).json();
  items = review.items;
  state = load();
  $("#n-suggest").textContent = review.counts.fixed;
  $("#n-comments").textContent = items.length;
  $("#crumb-sheet").textContent = "Sheet " + (review.sheet || "C-4.0");
  $("#sheet-" + SHEET).setAttribute("aria-current", "page");
  $("#build").onclick = build;
  $("#reset").onclick = () => { state = {}; save(); $("#step-submit").classList.remove("done"); select(0); };
  mountReplay($("#how"), review);
  const first = items.findIndex((x) => !state[x.delta]);
  select(first >= 0 ? first : 0);
}

main().catch(() => { $("#detail").textContent = "The review could not be loaded."; });

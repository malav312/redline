"use strict";
const $ = (selector) => document.querySelector(selector);
const clamp = (n, low, high) => Math.max(low, Math.min(n, high));
const viewer = $("#viewer");
const divider = $("#divider");
let aspect = 1, scale = 1, centerX = .5, centerY = .5, selected = null;

function geometry() {
  const w = viewer.clientWidth, h = viewer.clientHeight;
  const width = Math.min(w * .95, h * .94 * aspect) * scale;
  const height = width / aspect;
  return {w, h, width, height, left: w / 2 - centerX * width, top: h / 2 - centerY * height};
}

function paint() {
  const g = geometry();
  for (const image of viewer.querySelectorAll("img")) {
    Object.assign(image.style, {width: g.width + "px", height: g.height + "px",
      left: g.left + "px", top: g.top + "px"});
  }
  const outline = $("#outline");
  outline.hidden = !selected;
  if (selected) {
    const [l,t,r,b] = selected.box;
    Object.assign(outline.style, {left: g.left + l * g.width + "px", top: g.top + t * g.height + "px",
      width: (r-l) * g.width + "px", height: (b-t) * g.height + "px"});
  }
  $("#zoom").textContent = Math.round(100 * scale) + "%";
}

function zoom(factor, x = viewer.clientWidth / 2, y = viewer.clientHeight / 2) {
  const old = geometry();
  scale = clamp(scale * factor, 1, 32);
  const next = geometry();
  centerX = clamp(centerX + (x - old.w/2) * (1/old.width - 1/next.width), 0, 1);
  centerY = clamp(centerY + (y - old.h/2) * (1/old.height - 1/next.height), 0, 1);
  paint();
}

function split(value) {
  const percent = Math.round(clamp(value, 0, 100));
  viewer.style.setProperty("--split", percent + "%");
  divider.setAttribute("aria-valuenow", percent);
  divider.setAttribute("aria-valuetext", percent + "% original");
}

function selectItem(item, card) {
  document.querySelector("article.active")?.classList.remove("active");
  card.classList.add("active");
  selected = item;
  const [l,t,r,b] = item.box;
  scale = 1;
  const g = geometry();
  scale = clamp(.84 * Math.min(g.w / (g.width * (r-l)), g.h / (g.height * (b-t))), 1, 32);
  centerX = (l+r)/2;
  centerY = (t+b)/2;
  paint();
  if (matchMedia("(max-width: 800px)").matches) viewer.scrollIntoView({block: "center"});
}
$("#plus").onclick = () => zoom(1.4);
$("#minus").onclick = () => zoom(1/1.4);
$("#reset").onclick = () => {
  selected = null;
  document.querySelector("article.active")?.classList.remove("active");
  scale = 1;
  centerX = centerY = .5;
  split(50);
  paint();
};
new ResizeObserver(paint).observe(viewer);
viewer.addEventListener("wheel", e => {
  e.preventDefault();
  const rect = viewer.getBoundingClientRect();
  zoom(Math.exp(-clamp(e.deltaY, -100, 100) * .004), e.clientX - rect.left, e.clientY - rect.top);
}, {passive: false});
let drag;
viewer.addEventListener("pointerdown", e => {
  if (drag || e.button !== 0) return;
  drag = {id: e.pointerId, split: divider.contains(e.target), x: e.clientX, y: e.clientY};
  viewer.setPointerCapture(e.pointerId);
});
viewer.addEventListener("pointermove", e => {
  if (drag?.id !== e.pointerId) return;
  const g = geometry();
  if (drag.split) split(100 * (e.clientX - viewer.getBoundingClientRect().left) / g.w);
  else {
    centerX = clamp(centerX - (e.clientX - drag.x)/g.width, 0, 1);
    centerY = clamp(centerY - (e.clientY - drag.y)/g.height, 0, 1);
    paint();
  }
  drag.x = e.clientX;
  drag.y = e.clientY;
});
viewer.addEventListener("lostpointercapture", () => { drag = null; });
divider.addEventListener("keydown", e => {
  const current = Number(divider.getAttribute("aria-valuenow"));
  const values = {ArrowLeft: current-1, ArrowRight: current+1, ArrowDown: current-1,
    ArrowUp: current+1, Home: 0, End: 100, PageDown: current-10, PageUp: current+10};
  if (Object.hasOwn(values, e.key)) {
    e.preventDefault();
    split(values[e.key]);
  }
});

function addDecision(card, item) {
  card.querySelector(".question").textContent = item.needs_engineer || item.before.message;
  const button = card.querySelector(".approve");
  const key = "redline:demo-signoff:" + item.task_id;
  function markApproved() {
    button.textContent = "Approved · demo sign-off";
    button.disabled = true;
  }
  try { if (localStorage.getItem(key) === "approved") markApproved(); } catch {}
  button.onclick = () => {
    try {
      localStorage.setItem(key, "approved");
      markApproved();
    } catch {
      card.querySelector("small").textContent = "Browser storage is unavailable. Demo sign-off could not be saved.";
    }
  };
}

function addCard(item) {
  const card = $("#card").content.firstElementChild.cloneNode(true);
  const field = (selector, value) => { card.querySelector(selector).textContent = value; };
  const format = (value, units) => [value, units].filter(v => v !== "" && v != null).join(" ");
  field(".delta", "Δ" + item.delta);
  field(".status", item.status);
  field(".locate", item.title);
  card.querySelector(".locate").setAttribute("aria-label", "Locate Δ" + item.delta + " · " + item.title);
  field("blockquote", "“" + item.comment + "”");
  if (item.source && item.case) {
    field(".case", "City case " + item.case + " ↗");
    card.querySelector(".case").href = item.source;
  } else card.querySelector(".case").remove();
  const {before, after, verdict} = item;
  const fixed = item.status === "fixed";
  field(".measure", format(before.measured, before.units)
    + (fixed ? " → " + format(after.measured, after.units) : " now")
    + " · limit " + format(before.limit, before.units));
  field(".clause", item.clause);
  field(".verdict", verdict ? "Checked in Vercel Sandbox: " + (verdict.accepted ? "accepted" : "rejected")
    + ", " + verdict.regressions + (verdict.regressions === 1 ? " regression" : " regressions") : "Awaiting an engineer’s design decision.");
  if (item.script) {
    field("code", item.script);
    field(".response", item.summary);
  } else card.querySelector("details").remove();
  if (item.status === "needs engineer") {
    card.querySelector(".status").classList.add("engineer");
    addDecision(card, item);
  } else card.querySelector(".decision").remove();
  card.onclick = e => {
    if (!e.target.closest("a, details, .decision")) selectItem(item, card);
  };
  $("#items").append(card);
}

async function showReview() {
  const response = await fetch("data/review.json");
  if (!response.ok) throw new Error("Review unavailable");
  const review = await response.json();
  aspect = review.aspect;
  $("#before").src = review.before_image;
  $("#after").src = review.after_image;
  $("#counts").textContent = review.counts.fixed + " fixed by Droids · " + review.counts.needs_engineer + " for the engineer";
  review.items.forEach(addCard);
  paint();
}
showReview().catch(error => {
  $("#counts").textContent = "Review could not be loaded.";
  console.error(error);
});

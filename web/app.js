const select = (selector) => document.querySelector(selector);
select("#slider").addEventListener("input", (event) => {
  select("#compare").style.setProperty("--position", event.target.value + "%");
});

async function showReview() {
  const response = await fetch("data/summary.json");
  if (!response.ok) throw new Error("Summary unavailable");
  const review = await response.json();
  for (const name of ["before", "after"]) {
    select("#" + name).src = review[name + "_image"];
    select("#" + name + "-link").href = review[name + "_image"];
  }
  const { fixed, needs_engineer } = review.counts;
  select("#counts").textContent = fixed + " fixed · " + needs_engineer + " needing engineer review";
  for (const item of review.items) {
    const card = select("#card").content.cloneNode(true);
    const fields = {
      h3: "Δ" + item.delta + " · " + item.title,
      ".status": item.status,
      blockquote: item.comment,
      ".measurement": item.before + " → " + item.after,
      ".response": item.summary,
      ".clause": item.clause,
    };
    for (const [key, value] of Object.entries(fields)) {
      card.querySelector(key).textContent = value;
    }
    const link = card.querySelector(".case");
    if (item.case && item.source) {
      link.textContent = "Raleigh case " + item.case + " ↗";
      link.href = item.source;
    } else {
      link.remove();
    }
    select("#items").append(card);
  }
}

showReview().catch(() => {
  select("#counts").textContent = "Review comments could not be loaded.";
});

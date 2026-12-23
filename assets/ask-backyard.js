// Answer from published league snapshots only. Queries never leave the browser.
(() => {
  const form = document.getElementById("backyard");
  const input = document.getElementById("question");
  const answer = document.getElementById("answer");
  const cache = new Map();
  let revision = 0;

  function load(name) {
    if (!cache.has(name)) {
      const request = fetch("data/" + name + ".json").then(response => {
        if (!response.ok) throw new Error("Snapshot unavailable");
        return response.json();
      }).catch(error => {
        cache.delete(name);
        throw error;
      });
      cache.set(name, request);
    }
    return cache.get(name);
  }

  const normalize = text => text.normalize("NFD").replace(/\p{M}/gu, "")
    .toLowerCase().replace(/[.’']/g, "").replace(/[^a-z0-9]+/g, " ").trim();

  function line(parent, text, href) {
    const node = document.createElement(href ? "a" : "p");
    node.textContent = text;
    if (href) node.href = href;
    parent.append(node);
  }

  const topics = [
    [/\btrade block\b/, "tradeBlock"],
    [/\b(forfeit\w*|delinquent|unpaid|nonpayment)\b/, "2027-nonpayment"],
    [/\b(shortened|canceled|cancelled)\b/, "2027-canceled-season"],
    [/\b(dues|renew\w*|fees?|buy in)\b(?!.*picks?)/, "2027-renewal"],
    [/\b(how long|priority|process\w*|how many days)\b.*waivers?|waivers? (priority|order|period)/, "7-waiver-wire"],
    [/\b(lockout|strike|stoppage)\b.*(trade|move|transaction)|(trade|move|transaction).*\b(lockout|strike|stoppage)\b/, "2027-stoppage-transactions"],
    [/\bpicks?\b/, "2027-transactions"],
    [/\b(fypd|draft date|draft day|when .*draft|first year player draft)\b/, "2027-fypd"],
    [/\b(lockout|strike|stoppage|shortened|canceled)\b/, "2027-contingency"],
    [/\b(trades?|trading|waivers?|adds?|drops?|transactions?|picks?|offseason)\b/, "2027-transactions"],
    [/\b(dues|renew\w*|fees?|buy in|pay\w*|deadline|forfeit\w*)\b/, "2027-renewal"],
    [/\b(roster size|roster limits?|bench|reserves?|rosters)\b/, "4-rosters"],
    [/\b(eligibility|qualify|positions?)\b/, "5-position-eligibility"],
    [/\b(scoring|categories|stats)\b/, "6-scoring-categories"],
    [/\bdraft\b/, "2027-fypd"],
  ];

  async function rule(out, anchor) {
    if (anchor === "tradeBlock") {
      line(out, "Open Dynasty Rankings and select Trade block", "dynasty_rankings.html#tradeBlock");
      return;
    }
    const { sections } = await load("rules");
    const section = sections.find(s => s.anchor === anchor || s.blocks.some(b => b.anchor === anchor));
    const block = section.blocks.find(b => b.anchor === anchor);
    const year = anchor.startsWith("2027") ? "2027" : "2026 Fantrax settings";
    line(out, year + " · " + (block || section).title, "rules.html#" + anchor);
    if (anchor === "6-scoring-categories") {
      line(out, block.rows.map(row => row["Scoring Category"]).join(", "));
    } else if (block) {
      for (const item of block.items) line(out, item.label + " — " + item.value);
    } else if (section.summary) line(out, section.summary);
    else line(out, "See the league settings for category definitions and limits.");
  }

  async function players(out, q) {
    const term = q.replace(/^(who owns|who has|who rosters|where is|find|rank of|show me|what team owns|is) /, "")
      .replace(/ (available|owned|rostered|a free agent|rank|ranking)$/, "");
    const positions = term.replace(/\b(free agents?|unowned|available|waiver wire|top|best|at|the|players?)\b/g, " ").trim();
    const pool = /\b(free agents?|unowned|available|waiver wire)\b/.test(term);
    const slot = ({
      pitcher:"P", pitchers:"P", catcher:"C", catchers:"C", shortstop:"SS", shortstops:"SS",
      outfielder:"OF", outfielders:"OF", starters:"SP", relievers:"RP"
    })[positions] || positions.toUpperCase();
    const roles = { P:["P","SP","RP","MIRP","SIRP"], RP:["RP","MIRP","SIRP"], OF:["LF","CF","RF","OF"] };
    const eligible = roles[slot] || [slot];
    if (!pool && term.length < 2) return line(out, "Enter a player or team name, or ask about dues or waivers.");
    const data = await load("dynasty_rankings_latest");
    const ownership = data.source_dates?.ownership?.slice(0, 10);
    if (!ownership || !data.rankings.some(p => p.owned_by)) {
      line(out, "Ownership data unavailable. Check Fantrax before making moves.");
      return;
    }
    const owner = term.replace(/ roster$/, "");
    const team = data.rankings.find(p => p.owned_by &&
      [normalize(p.owned_by), normalize(p.owned_by) + "s"].includes(owner))?.owned_by;
    const matches = data.rankings.filter(p => pool
      ? p.owned_by === "" && p.positions.length && !p.positions.includes("PICK") &&
        (!slot || p.positions.some(pos => eligible.includes(pos)))
      : team ? p.owned_by === team
      : normalize(p.display_name).includes(term) || normalize(p.owned_by || "").includes(term));
    if (!matches.length) {
      line(out, "No match in the published rankings. Try a last name, team name or league rule.");
      return;
    }
    if (!pool && !team) matches.sort((a,b) => Number(normalize(b.display_name) === term) - Number(normalize(a.display_name) === term));
    line(out, (matches.length > 8 ? "First 8 of " : "") + matches.length +
      (pool ? " unowned" + (slot ? " · " + slot : "") : " found") +
      " · Ranked " + data.generated + " · Ownership " + ownership + ". Check Fantrax for changes.");
    for (const p of matches.slice(0, 8)) {
      const query = new URLSearchParams({ search: p.display_name, rank: p.rank });
      line(out, "#" + p.rank + " " + p.display_name + " · " + p.positions.join("/") + " · " +
        (p.owned_by === "" ? "Unowned" : p.owned_by || "Ownership unknown"), "dynasty_rankings.html?" + query);
    }
  }

  function calendarAnswer(out, q) {
    // Keep schedule answers in sync with the calendar, including unconfirmed dates.
    const event = [
      [/\btrade deadline\b/, "fantasy trade deadline"],
      [/\bopening day\b/, "opening day"],
      [/\bopening night\b/, "opening night"],
      [/\bspring (training|games)\b/, "spring games"],
      [/\b(home run derby|all star game)\b/, q.includes("derby") ? "home run derby" : "all star game"],
    ].find(([pattern]) => pattern.test(q));
    if (!event) return false;
    const item = [...document.querySelectorAll("#fullCalendar .calendar-event")]
      .find(node => normalize(node.textContent).startsWith(event[1]));
    if (!item) return false;
    const date = item.previousElementSibling.textContent;
    line(out, "2027 " + item.firstChild.textContent + " · " + date, "#fullCalendar");
    if (item.querySelector("small")) line(out, item.querySelector("small").textContent);
    return true;
  }

  async function ask() {
    const id = ++revision;
    const q = normalize(input.value);
    if (!q) return answer.replaceChildren();
    answer.textContent = "Checking league records…";
    const out = document.createDocumentFragment();
    const topic = topics.find(([pattern]) => pattern.test(q));
    try {
      if (!calendarAnswer(out, q)) {
        if (topic && (topic[1] === "7-waiver-wire" || !q.includes("waiver wire")) && !q.startsWith("who owns ")) await rule(out, topic[1]);
        else await players(out, q);
      }
      if (id === revision) answer.replaceChildren(out);
    } catch {
      if (id === revision) answer.textContent = "Couldn’t load league records. Try again or use the links below.";
    }
  }

  form.addEventListener("keydown", event => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    revision++;
    answer.replaceChildren();
    input.value = "";
    input.focus();
    form.classList.add("dismissed");
  });
  input.addEventListener("focus", () => form.classList.remove("dismissed"));
  input.addEventListener("input", () => {
    form.classList.remove("dismissed");
    revision++;
    answer.replaceChildren();
  });
  form.addEventListener("submit", event => { event.preventDefault(); ask(); });
  form.querySelectorAll(".examples button").forEach(button => button.addEventListener("click", () => {
    input.value = button.textContent;
    input.focus();
    ask();
  }));
  form.hidden = false;
})();

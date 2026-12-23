// The plans of an AgentSpeak program as blocks. The text is what counts: the blocks are drawn from
// it, and each change touches only its own rule.

// ----- the text -----
const OPEN = "([{", CLOSE = ")]}";

/** Goes through the code, without comments nor strings: visit(position, depth) may return true to stop. */
function walk(text, start, visit) {
  let depth = 0;
  for (let i = start; i < text.length; i++) {
    if (text.startsWith("//", i)) { const end = text.indexOf("\n", i); if (end < 0) return; i = end; }
    else if (text.startsWith("/*", i)) { const end = text.indexOf("*/", i); if (end < 0) return; i = end + 1; continue; }
    else if (text[i] === '"') { for (i++; i < text.length && text[i] !== '"'; i++) if (text[i] === "\\") i++; continue; }
    if (CLOSE.includes(text[i])) depth--;
    if (visit(i, depth)) return;
    if (OPEN.includes(text[i])) depth++;
  }
}
function split(text, mark) {
  const parts = []; let from = 0;
  walk(text, 0, (i, depth) => { if (depth === 0 && text.startsWith(mark, i)) { parts.push(text.slice(from, i)); from = i + mark.length; } });
  return [...parts, text.slice(from)].map(part => part.trim());
}
function find(text, test) { let at = -1; walk(text, 0, (i, depth) => { if (depth === 0 && test(i)) { at = i; return true; } }); return at; }

function balanced(text) { let least = 0; walk(text, 0, (_, depth) => { least = Math.min(least, depth); }); return least === 0; }

/** Without its "not", or null if it has none. */
export const denied = text => text.match(/^not(?=[\s(])\s*([^]+)$/)?.[1] ?? null;

/** `not can(A)` -> { not: true, name: "can", args: ["A"] }, or null if it is something else. */
export function literal(text) {
  const found = text.match(/^(not\s+)?((?:-\+|[-+!?])?\.?[a-z]\w*)\s*(?:\(([^]*)\))?$/);
  if (!found || found[2] === "not" || (found[3] !== undefined && !balanced(found[3]))) return null;
  return { not: Boolean(found[1]), name: found[2], args: found[3] === undefined ? [] : split(found[3], ",") };
}
export const write = ({ not, name, args }) => `${not ? "not " : ""}${name}${args.length ? `(${args.join(", ")})` : ""}`;

function read(core) {
  const code = core.replace(/\.$/, ""), other = { kind: "other" };
  if (/\/\/|\/\*/.test(code.replace(/"(\\.|[^"\\])*"/g, ""))) return other;   // its comments would be lost
  if (/^[+-]/.test(code)) {
    const arrow = find(code, i => code.startsWith("<-", i)), before = arrow < 0 ? code : code.slice(0, arrow);
    const colon = find(before, i => before[i] === ":" && before[i + 1] !== "-");
    const head = (colon < 0 ? before : before.slice(0, colon)).trim(), when = colon < 0 ? "" : before.slice(colon + 1).trim(), body = arrow < 0 ? "" : code.slice(arrow + 2).trim();
    const goal = head.match(/^([+-][!?]?)([a-z]\w*)\s*(?:\(([^]*)\))?$/);
    if (!goal) return other;
    const args = goal[3] === undefined ? [] : split(goal[3], ","), whole = find(when, i => when[i] === "|") >= 0;
    return { kind: "plan", head, args, group: `${goal[1]}${goal[2]}/${args.length}`, trigger: goal[1], goal: goal[2],
      when: !when || when === "true" ? [] : whole ? [`(${when})`] : split(when, "&"), body: !body || body === "true" ? [] : split(body, ";") };
  }
  if (find(code, i => code.startsWith(":-", i)) >= 0) return { kind: "rule" };
  const fact = literal(code.trim());
  return fact && /^[a-z]/.test(fact.name) && !fact.not ? { kind: "fact", ...fact } : other;
}

/** The statements of a program: where they are, and what they say. */
export function parse(text) {
  const found = []; let from = 0;
  for (;;) {
    let start = -1, end = -1;
    walk(text, from, (i, depth) => {
      if (start < 0) { if (/\s/.test(text[i])) return; start = i; }
      if (depth <= 0 && text[i] === "." && !/\w/.test(text[i + 1] || "")) { end = i + 1; return true; }
    });
    if (start < 0) return found;
    const core = text.slice(start, end < 0 ? text.length : end).trimEnd(), line = text.slice(0, start).split("\n").length;
    const note = text.slice(from, start).split(/\n\s*\n/).at(-1).split("\n").map(row => row.match(/^\s*\/\/ ?(.*)/)?.[1]).filter(row => row !== undefined).join(" ").replace(/-{3,}/g, "").trim();
    found.push({ start, end: start + core.length, core, line, last: line + core.split("\n").length - 1, note, ...(end < 0 ? { kind: "broken" } : read(core)) });
    if (end < 0) return found;
    from = end;
  }
}
export function plan({ head, when, body }) {
  const before = head + (when.length ? ` : ${when.join(" & ")}` : ""), after = `<- ${body.join("; ") || "true"}.`;
  return before.length + after.length < 88 ? `${before} ${after}` : `${before}\n    ${after}`;
}
const splice = (text, start, end, put) => text.slice(0, start) + put + text.slice(end);

/** The program with another text in a statement, or null if it would no longer be one like it. */
export function replace(text, item, core) {
  const now = parse(core);
  return now.length === 1 && now[0].kind === item.kind && now[0].core === core && now[0].group === item.group ? splice(text, item.start, item.end, core) : null;
}
export function remove(text, item) {
  const before = text.lastIndexOf("\n", item.start - 1) + 1, after = text.slice(item.end).match(/^[^\S\n]*(\/\/[^\n]*)?\n?/)[0].length;
  return text.slice(before, item.start).trim() ? splice(text, item.start, item.end, "") : splice(text, before, item.end + after, "");
}
/** Moves a statement among `items`, those of its group. The comments and the others stay. */
export function move(text, items, from, to) {
  const cores = items.map(item => item.core); cores.splice(to, 0, ...cores.splice(from, 1));
  return items.reduceRight((all, item, i) => splice(all, item.start, item.end, cores[i]), text);
}
export const always = item => item.when.length === 0 && item.args.every(arg => /^[A-Z_]\w*$/.test(arg));
/** Adds a statement to a group: before the one that always applies, or it would never be reached. */
export function add(text, items, core) {
  const last = items.at(-1);
  if (!last) return `${text.trimEnd()}${text.trim() ? "\n\n" : ""}${core}\n`;
  if (last.kind === "plan" && always(last)) return splice(text, last.start, last.start, `${core}\n`);
  const line = text.indexOf("\n", last.end), end = line < 0 ? text.length : line;
  return splice(text, end, end, `\n${core}`);
}

// ----- what it means -----
const ACTIONS = { roll: "roll the dice", end_turn: "end my turn", build_settlement: "build a settlement", build_city: "build a city", build_road: "build a road", buy_development_card: "buy a development card",
  play_knight_card: "play a knight", play_year_of_plenty: "play year of plenty", play_monopoly: "play monopoly", play_road_building: "play road building", maritime_trade: "trade with the bank", move_robber: "move the robber", discard_resource: "discard a card" };
const THINGS = { settlement: "a settlement", city: "a city", road: "a road", development_card: "a development card" };
const TYPES = { A: ACTIONS, G: THINGS, N: { 0: "0", 1: "1", 2: "2", 3: "3", 4: "4" }, P: { red: "Red", blue: "Blue", orange: "Orange", white: "White" }, H: { accept: "as it is", counter: "if they pay what I need" } };
const ANY = { A: ["do that", "do something"], G: ["that", "anything"], N: ["that many", "some"], P: ["that player", "anyone"] };   // a variable, and _
const WHEN = {   // the arguments go in the places with their type
  can: ["I can {A}", "can(build_road)"], forced: ["my only option is to {A}", "forced(A)"], missing: ["for {G} I lack {N} cards", "missing(city, 0)"], useful: ["to {A} brings me closer to {G}", "useful(maritime_trade, city)"],
  market: ["I may ask the others", "market(open)"], tradeable: ["I have a card to spare for one that {G} needs", "tradeable(city)"], rich: ["I have more than 7 cards", "rich"], robbed: ["the robber is on my land", "robbed"],
  leader: ["{P} is about to win", "leader(P)"], gains: ["the trade brings me closer to {G}, {H}", "gains(accept, G)", [1, 0]], committed: ["I am committed to {G}", "committed(G)"],
};
const DO = {
  ".play": ["{A}", ".play(build_road)"], ".negotiate": ["ask the others for what {G} needs", ".negotiate(city)"], ".accept": ["accept the trade", ".accept"], ".counter": ["ask for something else", ".counter"], ".refuse": ["refuse the trade", ".refuse"],
  "-+committed": ["commit to {G}", "-+committed(city)"], "-committed": ["forget my commitment to {G}", "-committed(_)"],
};
const GROUPS = { "+!decide/0": ["When it is my move", "+!decide", "+!decide : can(build_road) <- .play(build_road).", "+!decide <- .play(end_turn)."], "+!answer/1": ["When P offers me a trade", "+!answer(P)", "+!answer(P) : gains(accept, G) <- .accept.", "+!answer(P) <- .refuse."] };
const isGoal = item => item.kind === "plan" && item.trigger === "+!";

// ----- the page -----
const make = (tag, className, parent, text) => { const node = document.createElement(tag); if (className) node.className = className; if (text !== undefined) node.textContent = text; parent?.append(node); return node; };

/** Draws in `box` the program that get() gives; set(text) changes it. */
export function mount(box, { get, set, code }) {
  let problems = [], dragged = null;
  const change = (text, key) => { if (text === null) { draw(); return tell("That cannot be written there. Use the code view."); } set(text); draw(); if (key) box.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus(); };
  let said; const tell = text => { said?.remove(); said = make("p", "said", null, text); said.setAttribute("role", "alert"); box.prepend(said); setTimeout(() => said.remove(), 5000); };

  function pick(parent, value, type, variables, label, key, onpick) {
    const known = TYPES[type];
    if (!known) {
      const input = make("input", "", parent); input.value = value; input.size = Math.max(value.length, 2); input.spellcheck = false; input.setAttribute("aria-label", label); input.dataset.key = key;
      input.onchange = () => onpick(input.value.trim()); return;
    }
    const select = make("select", "", parent), options = { ...known }; select.setAttribute("aria-label", label); select.dataset.key = key;
    if (type !== "H") for (const name of new Set([...variables, type, "_"])) options[name] = name === "_" ? ANY[type][1] : `${ANY[type][0]} (${name})`;
    if (!(value in options)) options[value] = value;
    for (const name in options) make("option", "", select, options[name]).value = name;
    select.value = value; select.onchange = () => onpick(select.value);
  }
  function phrase(parent, raw, known, variables, key, onchange) {
    const said = literal(raw), [text] = (said && known[said.name]) || [], places = text?.match(/\{\w\}/g) || [], order = known[said?.name]?.[2];
    if (said && text && (places.length === said.args.length || (said.name === "market" && raw.endsWith("(open)")))) {
      let n = 0;
      for (const part of text.split(/(\{\w\})/)) {
        if (!/^\{\w\}$/.test(part)) { if (part) make("span", "", parent, part); continue; }
        const at = order ? order[n] : n; n++;
        pick(parent, said.args[at], part[1], variables, part[1] === "A" ? "Action" : part[1] === "G" ? "What to build" : part[1] === "N" ? "How many" : part[1] === "P" ? "Player" : "How", `${key}.${at}`, value => onchange(write({ ...said, args: said.args.map((arg, i) => i === at ? value : arg) })));
      }
    } else if (said && /^!/.test(said.name)) { make("span", "", parent, `see “${said.name.slice(1)}”`); if (said.args.length) make("code", "", parent, `(${said.args.join(", ")})`); }
    else pick(parent, raw, "", [], "In AgentSpeak", key, onchange);
    return said;
  }
  function chip(parent, className, raw, known, variables, key, onchange, ondelete) {
    const node = make("span", `chip ${className}`, parent), inner = className === "when" ? denied(raw) : null, no = inner !== null;
    if (className === "when") {
      const not = make("button", "not", node, no ? "not" : "+ not"); not.type = "button"; not.setAttribute("aria-pressed", no); not.title = "The opposite"; not.dataset.key = `${key}.not`;
      not.onclick = () => onchange(inner ?? `not ${raw}`, `${key}.not`);
    }
    phrase(node, inner ?? raw, known, variables, key, text => onchange(no ? `not ${text}` : text));
    const out = make("button", "out", node, "×"); out.type = "button"; out.setAttribute("aria-label", `Remove “${raw}”`); out.onclick = ondelete;
  }
  function menu(parent, title, options, key, onpick) {
    const select = make("select", "more", parent); select.setAttribute("aria-label", title); select.dataset.key = key; make("option", "", select, title).value = "";
    for (const [value, text] of options) make("option", "", select, text).value = value;
    select.onchange = () => { if (select.value) onpick(select.value); };
  }
  const plain = text => text.replace(/\{(\w)\}/g, (_, type) => ({ A: "do something", G: "something", N: "some", P: "a player", H: "in some way" })[type]);

  function drawPlan(item, i, items, all, dead) {
    const text = get(), row = make("li", "rule", null), key = `${item.group}.${i}`, variables = [...new Set(item.core.match(/\b[A-Z]\w*/g) || [])].filter(name => name !== "P" || item.goal === "answer");
    const update = (changes, focus) => change(replace(text, item, plan({ ...item, ...changes })), focus);
    const grip = make("span", "grip", row, "⠿"); grip.title = "Drag to change the order"; grip.draggable = true; grip.setAttribute("aria-hidden", "true");
    grip.ondragstart = event => { dragged = { group: item.group, from: i }; event.dataTransfer.setData("text/plain", item.core); event.dataTransfer.effectAllowed = "move"; event.dataTransfer.setDragImage(row, 10, 10); row.classList.add("dragged"); };
    grip.ondragend = () => { dragged = null; box.querySelectorAll(".dragged, .over").forEach(node => node.classList.remove("dragged", "over")); };
    row.ondragover = event => { if (dragged?.group === item.group) { event.preventDefault(); row.classList.add("over"); } };
    row.ondragleave = () => row.classList.remove("over");
    row.ondrop = event => { if (dragged?.group !== item.group) return; event.preventDefault(); const { from } = dragged; dragged = null; if (from !== i) change(move(text, items, from, i)); else draw(); };

    const main = make("div", "main-part", row), when = make("div", "line", main);
    if (item.args.some(arg => !/^[A-Z_]\w*$/.test(arg)) || (item.args.length && !GROUPS[item.group])) make("code", "", when, `(${item.args.join(", ")})`);
    make("b", "", when, item.when.length ? "If" : i ? "Otherwise" : "Always");
    item.when.forEach((term, n) => {
      if (n) make("i", "", when, "and");
      chip(when, "when", term, WHEN, variables, `${key}.w${n}`, (put, focus) => update({ when: item.when.map((old, j) => j === n ? put : old) }, focus || `${key}.w${n}.0`), () => update({ when: item.when.filter((_, j) => j !== n) }, `${key}.when`));
    });
    const own = [...new Map(all.filter(x => x.kind === "fact" || x.kind === "rule").map(x => { const head = x.kind === "fact" ? x : literal(split(x.core, ":-")[0]); return head && [`${head.name}/${head.args.length}`, write({ name: head.name, args: head.args.map((_, n) => "GNXYZ"[n] || "_") })]; }).filter(Boolean)).values()];
    menu(when, item.when.length ? "+ and…" : "+ if…", [...Object.values(WHEN).map(([words, value]) => [value, plain(words)]), ...own.map(value => [value, value]), ["1 < 2", "something else, in AgentSpeak"]], `${key}.when`, value => update({ when: [...item.when, value] }, `${key}.when`));
    const body = make("div", "line", main); make("b", "", body, "do");
    if (!item.body.length) make("span", "nothing", body, "nothing");
    item.body.forEach((term, n) => {
      if (n) make("i", "", body, "then");
      chip(body, "do", term, DO, variables, `${key}.d${n}`, put => update({ body: item.body.map((old, j) => j === n ? put : old) }, `${key}.d${n}.0`), () => update({ body: item.body.filter((_, j) => j !== n) }, `${key}.do`));
    });
    const goals = [...new Set(all.filter(isGoal).filter(x => !GROUPS[x.group] && x.group !== item.group).map(x => `!${x.goal}${x.args.length ? `(${x.args.join(", ")})` : ""}`))];
    menu(body, item.body.length ? "+ then…" : "+ do…", [...Object.entries(DO).map(([name, [words, value]]) => [value, name === ".play" ? "do something" : plain(words)]), ...goals.map(goal => [goal, `see “${goal.slice(1)}”`]), [".print(\"hello\")", "something else, in AgentSpeak"]], `${key}.do`, value => update({ body: [...item.body, value] }, `${key}.do`));
    if (dead) make("p", "hint", main, "It is never reached: a rule above always applies.");
    const tools = make("div", "tools", row), tool = (label, name, off, onclick) => { const button = make("button", "", tools, label); button.type = "button"; button.title = name; button.setAttribute("aria-label", name); button.disabled = off; button.dataset.key = `${key}.${label}`; button.onclick = onclick; };
    tool("↑", "Move up", i === 0, () => change(move(text, items, i, i - 1), `${item.group}.${i - 1}.↑`)); tool("↓", "Move down", i === items.length - 1, () => change(move(text, items, i, i + 1), `${item.group}.${i + 1}.↓`));
    tool("⧉", "Copy", false, () => change(splice(text, item.end, item.end, `\n${item.core}`), `${item.group}.${i + 1}.⧉`)); tool("×", "Delete this rule", false, () => change(remove(text, item)));
    return row;
  }
  function drawOther(item, all) {
    const row = make("li", "rule", null), main = make("div", "main-part", row), text = get(), key = `line${item.start}`;
    if (item.kind === "fact") {
      const line = make("div", "line", main); make("b", "", line, item.name);
      item.args.forEach((arg, n) => pick(line, arg, arg in THINGS ? "G" : arg in ACTIONS ? "A" : "", [], `${item.name}, value ${n + 1}`, `${key}.${n}`, value => change(replace(text, item, `${write({ ...item, args: item.args.map((old, j) => j === n ? value : old) })}.`), `${key}.${n}`)));
    } else { make("pre", "", main, item.core); if (item.kind === "broken") make("p", "hint", main, "This does not end: is there a period missing?"); }
    const edit = make("button", "", make("div", "tools", row), "Code"); edit.type = "button"; edit.onclick = () => code(item.line);
    return row;
  }
  function draw() {
    const all = parse(get()), top = box.scrollTop, groups = new Map(); box.replaceChildren();
    for (const item of all) { const name = item.kind === "plan" ? item.group : item.kind; groups.set(name, [...(groups.get(name) || []), item]); }
    for (const name in GROUPS) if (!groups.has(name)) groups.set(name, []);
    const order = name => name in GROUPS ? Object.keys(GROUPS).indexOf(name) : name.startsWith("+") || name.startsWith("-") ? 2 : 3;
    for (const [name, items] of [...groups].sort((a, b) => order(a[0]) - order(b[0]))) {
      const isPlan = !["fact", "rule", "other", "broken"].includes(name), goal = name.split("/")[0], section = make("section", "group", box);
      make("h3", "", section, GROUPS[name]?.[0] || { fact: "What I know", rule: "What I work out", other: "More code", broken: "Not finished" }[name] || (goal.startsWith("+!") ? `“${goal.slice(2)}”` : goal.startsWith("+") ? `When I start to believe “${goal.slice(1)}”` : `When “${goal.replace(/^-!?/, "")}” ${goal.startsWith("-!") ? "fails" : "is no longer true"}`));
      if (isPlan && items.length > 1) make("p", "soft", section, "The first rule that applies is used.");
      const list = make("ol", "", section); let closed = false;
      items.forEach((item, i) => {
        if (item.note && isPlan) make("li", "note", list, item.note);
        const row = isPlan ? drawPlan(item, i, items, all, closed) : drawOther(item, all); list.append(row);
        if (isPlan) closed ||= always(item);
        const wrong = problems.filter(p => p.line >= item.line && p.line <= item.last); row.dataset.line = item.line; row.dataset.last = item.last;
        for (const p of wrong) { row.classList.add("wrong"); make("p", "bad", row.querySelector(".main-part"), p.message); }
      });
      if (!isPlan) continue;
      const head = items[0]?.head || GROUPS[name][1], standard = GROUPS[name] || [0, 0, `${head} : can(build_road) <- .play(build_road).`, `${head} <- .play(end_turn).`];
      const actions = make("div", "line", section), button = (label, core) => { const node = make("button", "", actions, label); node.type = "button"; node.dataset.key = `${name}.${label}`; node.onclick = () => change(add(get(), items, core), `${name}.${label}`); };
      button("Add a rule", standard[2]);
      if (goal.startsWith("+!") && !closed) { button("Add an “otherwise”", standard[3]); make("span", "hint", actions, items.length ? "If no rule applies, this fails." : "Without rules, this always fails."); }
    }
    const form = make("form", "line goal", box), name = make("input", "", form); name.placeholder = "name_of_the_goal"; name.setAttribute("aria-label", "Name of the new goal"); name.dataset.key = "goal"; make("button", "", form, "Add a goal of my own");
    form.onsubmit = event => { event.preventDefault(); const goal = name.value.trim(); if (!/^[a-z]\w*$/.test(goal) || all.some(x => x.goal === goal)) return tell(all.some(x => x.goal === goal) ? "There is already a goal with that name." : "A name begins with a small letter, and has letters, digits and _."); change(add(get(), [], `+!${goal} <- .play(end_turn).`), `+!${goal}/0.Add a rule`); };
    box.scrollTop = top;
  }
  return { draw, problems(list) { problems = list.filter(p => p.line); draw(); }, reveal(line) { [...box.querySelectorAll(".rule")].find(row => row.dataset.line <= line && row.dataset.last >= line)?.scrollIntoView({ block: "center" }); } };
}

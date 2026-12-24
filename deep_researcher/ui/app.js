// One page. The server sends items (a question, a source, a quote, a sentence); each one is kept by kind and id.
const app = document.getElementById("app"), toastBox = document.getElementById("toast");
const FILE = window.REPORT;            // set when this page is a saved report
const known = new Map();               // runs already opened: they show at once the next time
let home = null, model = null, view = null;

/* ---------- small helpers ---------- */
function h(tag, props, ...kids) {
  const [name, ...cls] = tag.split("."), el = document.createElement(name || "div");
  if (cls.length) el.className = cls.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(3).filter(k => k != null && k !== false && k !== ""));
  return el;
}
const NS = "http://www.w3.org/2000/svg";
function s(tag, props, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(props)) if (v != null) el.setAttribute(k, v);
  el.append(...kids.flat());
  return el;
}
const count = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const day = t => /^\d{4}-\d\d$/.test(t) ? new Date(t + "-15").toLocaleDateString("en-GB", { month: "long", year: "numeric" }) : new Date(typeof t === "number" ? t * 1000 : t + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const cross = () => s("svg", { viewBox: "0 0 12 12", "aria-hidden": "true" }, s("path", { d: "M1 1l10 10M11 1L1 11", stroke: "currentColor", "stroke-width": 2 }));

async function call(path, body, raw) {
  let r;
  try {
    r = await fetch("/api/" + path, body === undefined ? {} : { method: "POST", headers: { "X-Deep-Researcher": "1" }, body: raw ? body : JSON.stringify(body) });
  } catch { throw new Error("The program is not running. Start it again in the terminal. Nothing is lost."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.reason || "This did not work.");
  return data;
}
let toastTimer;
function toast(text, label, act) {
  clearTimeout(toastTimer);
  toastBox.replaceChildren(h("span", {}, text), label ? h("button", { onclick: () => { toastBox.replaceChildren(); act(); } }, label) : "");
  toastTimer = setTimeout(() => toastBox.replaceChildren(), label ? 15000 : 6000);
}
const attempt = async work => { try { return await work(); } catch (e) { toast(e.message); } };

/* ---------- the sign: a sentence stands on one leg for each source ---------- */
const WORDS = {
  backed: "on two or more sources", one: "on one source", disputed: "where sources disagree", weak: "weak", none: "on nothing", fallen: "fallen", checking: "being checked",
};
const DOUBT = new Set(["weak", "none", "disputed", "fallen"]);
const held = x => x.tried?.result === "holds";
function mark(state, legs, firm) {
  const g = s("svg", { class: "mark" + (DOUBT.has(state) ? " d" : ""), viewBox: "0 0 24 16", "aria-hidden": "true" });
  if (state === "fallen") { g.append(s("path", { d: "M2 6l20 7.5", stroke: "currentColor", "stroke-width": 3 })); return g; }
  if (firm) g.append(s("path", { d: "M2 15h20", stroke: "currentColor", "stroke-width": 2 }));
  g.append(s("path", { d: "M1 2.5h22", stroke: "currentColor", "stroke-width": 3, "stroke-dasharray": state === "none" ? "4 5" : null, opacity: state === "checking" ? .4 : null }));
  const leg = (x, y = 15) => s("path", { d: `M${x} 3V${y}`, stroke: "currentColor", "stroke-width": 3 });
  if (state === "disputed") g.append(s("path", { d: "M6.5 3l11 12M17.5 3l-11 12", stroke: "currentColor", "stroke-width": 2.6, fill: "none" }));
  else if (state === "weak") g.append(leg(12, 7), s("path", { d: "M12 11v4", stroke: "currentColor", "stroke-width": 3 }));
  else if (state === "one") g.append(leg(12));
  else if (state === "backed") g.append(...(legs > 2 ? [4, 12, 20] : [6, 18]).map(x => leg(x)));
  return g;
}
// The whole report as one deck. Places are in percent, so it fits any width, and a place never moves while the report grows.
function deck(parts, { height = 48, chosen, slots = 1, label } = {}) {
  const svg = s("svg", { class: "deck", height, "aria-hidden": "true" });
  const n = Math.max(parts.length, slots), gap = 1.2, room = (100 - gap * (n - 1)) / n, bar = height > 40 ? 8 : 6;
  for (let p = 0; p < n; p++) {
    const list = parts[p] || [], x0 = p * (room + gap), wide = room / Math.max(6, list.length);
    if (!list.length) svg.append(s("rect", { class: "plan-seg", x: x0 + "%", y: 0, width: room + "%", height: bar }));
    list.forEach((it, i) => {
      const [state, legs, id, firm] = it, x = x0 + i * wide, w = wide * .86, on = id && id === chosen, end = on ? height : height * .68;
      const g = s("g", { "data-id": id, class: on ? "on" : null });
      g.append(s("rect", { x: x + "%", y: 0, width: wide + "%", height, fill: "transparent" }));
      const leg = (at, a = bar, b = end) => s("rect", { class: "leg", x: x + w * at + "%", y: a - .5, height: b - a });
      if (state === "fallen") { g.append(s("line", { class: "cross", x1: x + "%", x2: x + w + "%", y1: height * .42, y2: end - bar / 2, "stroke-width": bar })); svg.append(g); return; }
      if (firm) g.append(s("rect", { class: "seg", x: x + "%", y: end - 3, width: w + "%", height: 3 }));
      if (state === "none") g.append(s("line", { class: "doubtful", x1: x + "%", x2: x + w + "%", y1: bar / 2, y2: bar / 2, "stroke-width": bar, "stroke-dasharray": "5 4" }));
      else g.append(s("rect", { class: "seg", x: x + "%", y: 0, width: w + "%", height: bar, opacity: state === "checking" ? .45 : null }));
      if (state === "disputed") g.append(...[[.25, .75], [.75, .25]].map(([a, b]) => s("line", { class: "cross", x1: x + w * a + "%", x2: x + w * b + "%", y1: bar, y2: end, "stroke-width": height > 40 ? 4.5 : 3 })));
      else if (state === "weak") g.append(leg(.5, bar, bar + (end - bar) * .3), leg(.5, bar + (end - bar) * .6, end));
      else if (state === "one") g.append(leg(.5));
      else if (state === "backed") g.append(...(legs > 2 ? [.14, .5, .86] : [.25, .75]).map(a => leg(a)));
      svg.append(g);
    });
  }
  return svg;
}
const logo = () => s("svg", { viewBox: "0 0 26 20", "aria-hidden": "true" }, s("path", { d: "M0 3h26M6 3v17M20 3v17", stroke: "currentColor", "stroke-width": 5, fill: "none" }));
const brand = () => h("a.brand", { href: "/", onclick: go, title: "Ask a new question" }, logo(), "Deep Researcher");

/* ---------- going from one view to another ---------- */
function go(e) {
  if (e.metaKey || e.ctrlKey || e.shiftKey) return;
  e.preventDefault();
  open(e.currentTarget.getAttribute("href"));
}
function open(path, replace) {
  if (path !== location.pathname) history[replace ? "replaceState" : "pushState"]({}, "", path);
  show();
}
function show() {
  view?.close?.();
  const run = location.pathname.match(/^\/r\/(\w+)/)?.[1];
  view = run ? new Run(run) : new Home();
}
addEventListener("popstate", show);

/* ---------- home ---------- */
class Home {
  constructor() {
    document.title = "Deep Researcher";
    app.className = "home";
    this.text = h("textarea", { id: "q", rows: 1, placeholder: "Ask a hard question", oninput: () => this.size(), maxlength: 2000,
      onkeydown: e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.start(); } } });
    try { this.text.value = sessionStorage.draft || ""; } catch { }
    this.web = h("button.switch", { role: "switch", "aria-checked": "false", onclick: () => { home.web = !home.web; this.problem.textContent = ""; this.fill(); } }, h("i"), "Search the web");
    this.file = h("input", { type: "file", multiple: true, hidden: true, onchange: () => { addFiles([...this.file.files]); this.file.value = ""; } });
    this.shelf = h("ul.shelf"); this.leaves = h("p.leaves"); this.setup = h("section.setup", { "aria-label": "Connect a model", hidden: true }); this.problem = h("p.problem", { role: "alert" });
    this.ground = h("section.ground", { "aria-label": "Your reports" });
    app.replaceChildren(
      h("header.top", {}, brand(), h("nav", {}, h("button", { onclick: settings }, "Settings"))),
      h("main.above", {}, h("form.composer", { onsubmit: e => { e.preventDefault(); this.start(); } },
        h("h1", {}, h("label", { for: "q" }, "Every sentence of the answer can be checked.")), this.text,
        h("div.with", {}, h("button.link", { type: "button", onclick: () => this.file.click() }, "Add files to read"), this.file, this.web, h("button.solid", {}, "Start the research")),
        this.shelf, this.problem, this.leaves, this.setup)),
      this.ground);
    this.web.type = "button";
    if (home) this.fill();
    this.size();
    if (matchMedia("(hover: hover)").matches) this.text.focus();
    this.load();
  }
  async load() {
    await attempt(async () => {
      const keep = home?.web, fresh = await call("state");
      home = fresh; if (keep !== undefined) home.web = keep;
      if (view === this) this.fill();
      if (!home.runs.length && !home.seen) { home.seen = true; await call("example", {}); home = { ...home, runs: (await call("state")).runs }; if (view === this) this.fill(); }
      await this.look();
    });
  }
  async look() { // a model that is started later is found by itself
    model = await call("model").catch(() => model);
    if (this.closed) return;
    this.fill();
    if (!model?.ready) this.again = setTimeout(() => this.look(), 3000);
  }
  once(value, work) { const v = JSON.stringify([value, !!this.arrives.firstChild]); if (this.told !== v) { work(); this.told = JSON.stringify([value, true]); } }
  close() { this.closed = true; clearTimeout(this.again); this.peek?.close(); }
  size() {
    this.text.classList.toggle("long", this.text.value.length > 60);
    this.text.style.height = "auto"; this.text.style.height = this.text.scrollHeight + "px";
    try { sessionStorage.draft = this.text.value; } catch { }
  }
  fill() {
    this.web.setAttribute("aria-checked", home.web);
    this.shelf.replaceChildren(...home.shelf.map(f => h("li", {}, h("span", { title: f.name }, f.name),
      h("button.x", { type: "button", "aria-label": "Remove " + f.name, onclick: () => removeFile(f) }, cross()))));
    this.leaves.replaceChildren(...leaving());
    const lack = model && !model.ready;
    if (this.setup.hidden = !lack) this.setup.replaceChildren();
    else if (this.setup.dataset.for !== model.command + model.address || !this.setup.firstChild) {
      this.setup.dataset.for = model.command + model.address;
      this.setup.replaceChildren(h("p", {}, h("b", {}, model.address ? model.reason + " " : "One thing is missing: a model. "), `Copy this line into the Terminal app. It downloads a free model once (${model.gb} GB, about ${Math.round(model.gb * 160 / 60)} minutes on a 50 megabit line) and needs about 5 GB of free memory. This page connects by itself.`),
        h("div.command", {}, h("code", { tabindex: 0 }, model.command), h("button.solid", { type: "button", onclick: e => this.copy(e.currentTarget) }, "Copy")),
        h("p", {}, "Already have Ollama, LM Studio or another server? Start it, or ", h("button.link", { type: "button", onclick: settings }, "give its address"), "."), this.arrives = h("p.arrives", { role: "status" }));
    }
    if (lack) {
      const a = model.arriving, part = a && Math.min(1, a.gb / model.gb);
      this.once(a, () => this.arrives.replaceChildren(...(a ? [h("b", {}, a.moving ? `The model is arriving: ${a.gb.toFixed(1)} of ${model.gb} GB.` : `The download stands still at ${a.gb.toFixed(1)} of ${model.gb} GB. Look at the terminal.`), h("progress", { max: 1, value: part, "aria-label": "Download" })]
        : ["Looking for a model every 3 seconds. After you start the line, the size that has arrived is shown here."])));
    }
    const [last, ...runs] = home.runs;
    if (this.peek?.id !== last?.id) { this.peek?.close(); this.peek = last && new Peek(last, () => this.remove(last)); }
    this.ground.replaceChildren(last ? this.peek.el : "", runs.length ? h("h2.earlier", {}, "Earlier reports") : "", last ? h("ul.past", {}, runs.map(r => h("li", {},
      h("a", { href: "/r/" + r.id, onclick: go, onpointerenter: () => fetchRun(r.id) }, deck(r.deck, { height: 36, slots: r.state === "done" ? 1 : 5 }), h("h2", {}, r.question),
        h("p", {}, [r.example ? "Example" : day(r.created), r.state === "working" ? "Working now" : r.state === "stopped" ? "Stopped" : tellDeck(r.deck)].filter(Boolean).join(". "))),
      h("button.x", { "aria-label": "Delete this report", onclick: () => this.remove(r) }, cross()))),
      home.runs.some(r => r.example) ? "" : h("li", {}, h("button.link", { onclick: example }, "Watch the example")))
      : h("div.past.solo", {}, deck(SAMPLE, { height: 80 }), h("div", {}, h("h2", {}, "See one work first"), h("p", {}, "A complete run with an invented town. It takes 15 seconds and needs no model and no internet."),
        h("button.on-earth", { onclick: example }, "Watch the example"))));
  }
  async copy(button) {
    try { await navigator.clipboard.writeText(model.command); button.textContent = "Copied"; }
    catch { getSelection().selectAllChildren(button.previousSibling); button.textContent = "Selected"; }
    setTimeout(() => button.textContent = "Copy", 4000);
  }
  async start() {
    this.problem.textContent = "";
    if (model && !model.ready) model = await call("model").catch(() => model);
    if (model && !model.ready) { this.problem.textContent = "The research needs a model. The line below starts one."; return this.fill(); }
    try {
      const { id } = await call("runs", { question: this.text.value, web: !!home?.web });
      this.text.value = ""; this.size();
      open("/r/" + id);
    } catch (e) { this.problem.textContent = e.message; this.text.focus(); }
  }
  async remove(r) {
    home.runs = home.runs.filter(x => x !== r); this.fill();
    await attempt(() => call(`runs/${r.id}/delete`, {}));
    toast("Report deleted.", "Undo", async () => { await attempt(() => call(`runs/${r.id}/restore`, {})); if (view instanceof Home) view.load(); });
  }
}
/* The newest report, small and alive on the first page: press a post to see its sentence and the words under it. */
class Peek {
  constructor(run, remove) {
    this.id = run.id; this.data = new Data();
    this.head = h("p.quiet-earth", { role: "status" }); this.deckBox = h("div", { onclick: e => { const id = e.target.closest("g")?.dataset.id; if (id) { this.chosen = id; this.draw(); } } });
    this.says = h("div.says"); this.under = h("div.stood");
    this.el = h("article.peek", { "aria-label": "Newest report" }, this.deckBox,
      h("div.peek-body", {}, h("div", {}, h("h2", {}, h("a", { href: "/r/" + run.id, onclick: go }, run.question)), this.head, h("div.acts", {}, h("a.on-earth", { href: "/r/" + run.id, onclick: go }, "Open the report"),
        h("button.link", { onclick: remove }, "Delete"))), this.says, this.under));
    this.deckBox.replaceChildren(deck(run.deck, { height: 56, slots: 5 }));
    Promise.resolve(fetchRun(run.id)).then(d => { if (this.closed) return; this.data = d; this.draw(); if (d.info.state === "working") this.listen(); }, () => { });
  }
  listen() {
    this.live = new EventSource(`/api/runs/${this.id}/live?after=${this.data.seq}`);
    this.live.onmessage = e => { this.data.take(JSON.parse(e.data)); this.draw(); if (this.data.info.state !== "working") this.live.close(); };
  }
  close() { this.closed = true; this.live?.close(); }
  draw() {
    const D = this.data, i = D.info, all = D.all, ready = all.filter(x => x.state !== "checking" && x.evidence.length);
    const one = all.find(x => x.id === this.chosen) || (i.state === "working" ? ready.at(-1) : ready.find(x => x.state === "disputed") || ready[0]);
    this.head.textContent = [i.example ? "An example with an invented town" : day(i.created), i.state === "working" ? `working now, ${count(all.length, "sentence")} so far` : i.state === "stopped" ? "stopped" : tellDeck(D.parts.map(p => D.part(p).map(x => [x.state])))].filter(Boolean).join(", ");
    this.deckBox.replaceChildren(deck(D.parts.map(p => D.part(p).map(x => [x.state, x.legs, x.id, held(x)])), { height: 56, slots: i.state === "working" ? 6 : 1, chosen: one?.id }));
    if (!one) return;
    this.says.replaceChildren(h("p", {}, one.text, " ", mark(one.state, one.legs, held(one))), h("small", {}, one.state === "fallen" ? "Fallen: more sources speak against it" : one.state === "none" ? "Stands on nothing" : one.state === "disputed" ? "Sources disagree" : one.state === "weak" ? one.why[0] || "Weak" : one.state === "checking" ? "Being checked" : "Stands " + WORDS[one.state]));
    const ev = one.evidence.map(e => D.evidence.get(e)).filter(Boolean);
    this.under.replaceChildren(...bySource(ev).slice(0, 2).map(q => h("div", {}, h("blockquote", {}, q.slice(0, 2).map(e => [h("mark", {}, e.quote), " "])), h("small", {}, D.source.get(q[0].source)?.title))));
  }
}
const SAMPLE = [[["backed", 2], ["disputed", 2], ["one", 1]], [["one", 1], ["backed", 3], ["weak", 1], ["one", 1], ["none", 0]], [["backed", 2], ["one", 1], ["backed", 2], ["one", 1]]];
const tellDeck = d => { const all = d.flat(), bad = all.filter(x => DOUBT.has(x[0])).length; return all.length ? `${count(all.length, "sentence")}, ${bad} to look at` : ""; };
function leaving() {
  const out = [], m = model?.ready ? model : null, far = m && m.where !== "here";
  if (far) out.push(h("b", {}, m.where === "network" ? "Your question and the text that is read go to the model in your network. " : `Your question and the text that is read leave this computer, to ${new URL(m.address).hostname}. `));
  if (home.web) out.push(h("b", {}, "Search words and page requests leave this computer. "), home.shelf.length && !far ? "Your files do not." : "");
  else if (!far) out.push(h("b", {}, "Nothing leaves this computer."));
  return out;
}
const example = () => attempt(async () => open("/r/" + (await call("example", {})).id));
async function addFiles(files) {
  const bad = [];
  for (const f of files) {
    toast(`Reading ${f.name}`);
    try { home.shelf = await call("files?name=" + encodeURIComponent(f.name), f, true); if (view instanceof Home) view.fill(); }
    catch (e) { bad.push(`${f.name}: ${e.message}`); }
  }
  if (bad.length) toast(bad.join(" ")); else toast(files.length === 1 ? "The file is ready to read." : `${files.length} files are ready to read.`);
}
async function removeFile(f) {
  home.shelf = await attempt(() => call(`shelf/${f.id}/remove`, {})) || home.shelf; view.fill?.();
  toast(`${f.name} removed. Old reports keep their copy.`, "Undo", async () => { home.shelf = await attempt(() => call(`shelf/${f.id}/restore`, {})) || home.shelf; view.fill?.(); });
}
if (!FILE) {
  let inside = 0;
  addEventListener("dragenter", e => { if (view instanceof Home && e.dataTransfer?.types.includes("Files")) { inside++; document.body.classList.add("drop-here"); } });
  addEventListener("dragleave", () => { if (inside && !--inside) document.body.classList.remove("drop-here"); });
  addEventListener("dragover", e => e.preventDefault());
  addEventListener("drop", e => { e.preventDefault(); inside = 0; document.body.classList.remove("drop-here"); if (view instanceof Home && e.dataTransfer.files.length) addFiles([...e.dataTransfer.files]); });
}

/* ---------- panels ---------- */
function panel(cls, title, ...kids) {
  const d = h("dialog." + cls, { onclose: () => d.remove(), onclick: e => { if (e.target === d) d.close(); } },
    h("header", {}, h("h2", {}, title), h("button.link", { onclick: () => d.close() }, "Close")), ...kids);
  document.body.append(d); d.showModal();
  return d;
}
function settings() {
  const m = model || { names: [], address: "" }, state = h("p", { role: "status" });
  const address = h("input", { value: m.address || "", placeholder: "http://localhost:11434", inputmode: "url", autocomplete: "off", spellcheck: "false", onchange: () => save({ address: address.value }) });
  const pick = h("select", { onchange: () => save({ model: pick.value }) });
  const engine = h("input", { value: home?.engine || "", placeholder: "DuckDuckGo", inputmode: "url", autocomplete: "off", spellcheck: "false", onchange: () => { home.engine = engine.value; save({ engine: engine.value }); } });
  const tell = () => {
    state.textContent = !model ? "Looking for a model" : model.ready ? { here: "Connected. The model runs on this computer.", network: "Connected. The model runs in your own network.", outside: "Connected. This model is outside your network: your question and the text that is read are sent to it." }[model.where] : model.reason;
    pick.replaceChildren(...(model?.names || []).map(n => h("option", { value: n, selected: n === model.name }, n.startsWith("/") ? n.split("/").pop() : n)));
    pick.parentNode.hidden = !model?.names?.length;
    if (model?.address && document.activeElement !== address) address.value = model.address;
    if (view instanceof Home && home) view.fill();
  };
  const save = data => attempt(async () => { state.textContent = "Connecting"; model = await call("settings", data); tell(); });
  panel("panel", "Settings", h("h3", {}, "Model"), h("p", {}, "Any server that speaks the OpenAI style: Ollama, LM Studio, llama.cpp, vLLM, NVIDIA NIM. Leave the address empty to look for one on this computer."),
    h("label", {}, "Address", address), h("label", {}, "Model", pick), state,
    h("h3", {}, "Web search"), h("p", {}, "Used only when the web is turned on. DuckDuckGo needs no account. You can give the address of your own SearXNG server."), h("label", {}, "Search server", engine),
    h("h3", {}, "Your data"), h("p", {}, "Everything is in one file: ", h("b", {}, home?.file || ""), ". Copy it to make a backup."),
    h("h3", {}, "Keys"), keys());
  tell();
}
const keys = () => h("dl", {}, [["J  K", "Next and previous sentence"], ["N", "Next sentence to look at: weak, disputed or with no source"], ["O", "Open the whole page behind the sentence"], ["/", "Ask one more thing"], ["Esc", "Close"]]
  .map(([k, t]) => [h("dt", {}, h("kbd", {}, k)), h("dd", {}, t)]));

/* ---------- a run ---------- */
function fetchRun(id) {
  if (!known.has(id)) known.set(id, call("runs/" + id).then(items => { const d = new Data(); d.take(items); known.set(id, d); return d; }, e => { known.delete(id); throw e; }));
  return known.get(id);
}
class Data {
  constructor() { this.seq = 0; for (const k of ["run", "question", "source", "evidence", "conflict", "sentence", "sent"]) this[k] = new Map(); }
  take(items) { for (const i of items) { this[i.kind]?.set(i.id, { ...i.data, id: i.id }); this.seq = Math.max(this.seq, i.seq); } }
  get info() { return this.run.get("run"); }
  get questions() { return [...this.question.values()].filter(q => !q.dropped).sort((a, b) => a.order - b.order); }
  only(id) { return [...this.sentence.values()].filter(x => x.part === id && !x.removed).sort((a, b) => a.order - b.order); }
  part(id) { const list = this.only(id); return id === "answer" && !list.length ? this.only("first") : list; } // the first answer stays until the final one is complete
  get parts() { return ["answer", ...this.questions.map(q => q.id), ...(this.only("clash").length ? ["clash"] : [])]; }
  get used() { const n = {}; for (const e of new Set(this.all.flatMap(x => x.evidence))) { const at = this.evidence.get(e)?.source; n[at] = (n[at] || 0) + 1; } return n; }
  get all() { return this.parts.flatMap(p => this.part(p)); }
}
class Run {
  constructor(id) {
    this.id = id; this.chosen = null; this.nodes = new Map();
    app.className = "run";
    const ready = FILE ? null : fetchRun(id);
    if (FILE) { this.data = new Data(); this.data.take(FILE); this.build(); }
    else if (ready instanceof Data) { this.data = ready; this.build(); this.listen(); }
    else {
      app.replaceChildren(h("header.top", {}, brand()), h("main.above"), h("section.ground"));
      ready.then(d => { if (view === this) { this.data = d; this.build(); this.listen(); } },
        e => { if (view === this) app.replaceChildren(h("header.top", {}, brand()), h("main.above", {}, h("div", {}, h("h2", {}, e.message), h("p", {}, h("a.link", { href: "/", onclick: go }, "Ask a new question"))))); });
    }
  }
  listen() {
    this.live = new EventSource(`/api/runs/${this.id}/live?after=${this.data.seq}`);
    this.live.onmessage = e => { this.data.take(JSON.parse(e.data)); this.offline.hidden = true; this.later(); };
    this.live.onopen = () => { this.offline.hidden = true; };
    this.live.onerror = () => { this.offline.hidden = false; };
  }
  close() { this.live?.close(); this.closed = true; removeEventListener("keydown", this.onkey); }
  later() { if (!this.waiting) { this.waiting = true; setTimeout(() => { this.waiting = false; if (!this.closed) this.draw(); }, 16); } }

  build() {
    const info = this.data.info, q = info.question;
    this.plan = h("ol.plan"); this.status = h("div.status", { role: "status" });
    this.report = h("article.report", { "aria-label": "Report", onclick: e => { const el = e.target.closest(".s"); if (el && getSelection().isCollapsed) this.choose(el.dataset.id === this.chosen ? null : el.dataset.id); } });
    this.deckBox = h("div.whole", { onclick: e => { const id = e.target.closest("g")?.dataset.id; if (id) this.choose(id, true); } });
    this.tally = h("div.tally"); this.under = h("div.under", { tabindex: -1 });
    this.ground = h("section.ground", { "aria-label": "What it stands on" }, this.deckBox, this.tally, this.under);
    if (info.state === "working" && !FILE) this.ground.classList.add("high");
    this.offline = h("p.notice", { hidden: true }, "The program is not running. Start it again in the terminal: the run goes on where it stopped.");
    this.input = h("input", { "aria-label": "Ask one more thing", placeholder: "Ask one more thing", maxlength: 500 });
    this.sentButton = h("button", { onclick: () => this.showSent() });
    this.notice = h("div"); this.sections = new Map();
    app.replaceChildren(
      FILE ? h("header.top", {}, h("span.brand", {}, logo(), "Deep Researcher"), h("span.wide.quiet", {}, "Press a sentence to see the words behind it"))
        : h("header.top", {}, brand(), h("nav", {}, this.sentButton, this.saves())),
      this.above = h("main.above", {},
        h("aside.side", {}, h("h1" + (q.length > 110 ? ".long" : ""), {}, q), this.plan,
          !FILE && h("form.more", { onsubmit: e => { e.preventDefault(); this.askMore(); } }, this.input, h("button", {}, "Ask")),
          this.status, info.old && h("p.example-note", {}, "This report comes from the old version. It did not keep the words of its sources, so no sentence can be checked here."),
          info.example && h("p.example-note", {}, "This is an example. The town, the pages and the model's answers are invented. The checks are real.")),
        this.main = h("div", {}, this.offline, this.notice, this.report,
          info.old_sources?.length && h("section.old-sources", {}, h("h2", {}, "Sources that the old version named"), h("ul", {}, info.old_sources.map(x => h("li", {}, x)))))),
      this.ground);
    this.onkey = e => this.key(e); addEventListener("keydown", this.onkey);
    this.draw();
  }
  saves() {
    const d = h("details.saves", {}, h("summary", {}, "Save"), h("div", {},
      h("a", { href: `/api/runs/${this.id}/report.html`, download: "" }, "Page that can be checked", h("small", {}, "One file. The source words are inside.")),
      h("a", { href: `/api/runs/${this.id}/report.md`, download: "" }, "Markdown", h("small", {}, "The source words are in the notes."))));
    d.addEventListener("click", e => { if (e.target.closest("a")) d.open = false; });
    d.addEventListener("focusout", e => { if (!d.contains(e.relatedTarget)) setTimeout(() => d.open = false, 150); });
    this.saveMenu = d;
    return d;
  }

  /* drawing: only what changed is touched */
  draw() {
    const D = this.data, info = D.info;
    if (this.chosen && D.sentence.get(this.chosen)?.removed) { this.chosen = null; this.lowerAfter(); }
    app.classList.toggle("done", info.state !== "working");
    document.title = (info.state === "working" ? "Working: " : "") + info.question;
    this.drawPlan(); this.drawStatus(); this.drawReport(); this.drawDeck(); this.drawTally(); this.drawUnder();
    if (!FILE) { this.saveMenu.hidden = !D.all.length; this.sentButton.textContent = info.example ? "Nothing left this computer" : D.sent.size ? `${count(D.sent.size, "request")} left this computer` : "Nothing left this computer"; }
  }
  once(key, value, work) { const v = JSON.stringify(value); if ((this.seen ??= {})[key] !== v) { this.seen[key] = v; work(); } }
  drawPlan() {
    const D = this.data;
    const rows = D.questions.map(q => {
      const list = D.part(q.id), n = list.length, from = new Set(list.flatMap(x => x.evidence.map(e => D.evidence.get(e)?.source))).size;
      const words = q.state === "done" ? (n ? `${count(n, "sentence")} from ${count(from, "source")}` : "Nothing was found") : q.state === "failed" ? q.reason
        : D.info.state !== "working" ? "Not finished" : q.state === "looking" ? "Looking for pages" : q.state === "reading" ? "Reading" : q.state === "writing" ? "Writing" : "Waiting";
      return [q.id, q.title, words, q.state];
    });
    this.once("plan", rows, () => this.plan.replaceChildren(...rows.map(([id, title, words, state]) => h("li", {},
      h("a", { href: "#" + id, onclick: e => { e.preventDefault(); this.sections.get(id)?.box.scrollIntoView({ block: "start" }); } }, title, h("small", {}, words)),
      !FILE && h("button.x", { "aria-label": `Take out "${title}"`, title: "Take out of the report", onclick: () => this.drop(id, title) }, cross())))));
  }
  drawStatus() {
    const D = this.data, i = D.info;
    this.once("status", [i.state, i.reason, i.trouble, D.question.size > 0, D.all.length > 0, D.source.size], () => {
      if (FILE) return this.status.replaceChildren(h("span.quiet", {}, "Saved report, " + day(i.created)));
      const shut = [...D.source.values()].filter(x => x.state === "failed");
      const unread = (i.files?.length || 0) - [...D.source.values()].filter(x => x.origin === "file").length;
      const go = h("button.link", { onclick: () => attempt(() => call(`runs/${this.id}/go`, {})) }, "Go on");
      this.status.replaceChildren(...(i.state === "working"
        ? [h("span", {}, D.question.size ? "Working" : "Making a plan"), h("button.link", { onclick: () => attempt(() => call(`runs/${this.id}/stop`, {})) }, "Stop")]
        : i.state === "done" ? [h("span.quiet", {}, "Finished", unread > 0 ? `. ${count(unread, "file")} ${unread === 1 ? "was" : "were"} not opened, because others fit the question better.` : "")] : [h("span", {}, "Stopped"), !i.reason && go]).filter(Boolean));
      const notes = [];
      if (i.state === "stopped" && i.reason) notes.push(h("p.notice", {}, `${i.reason} Finished steps are saved. `, h("button.link", { onclick: () => attempt(() => call(`runs/${this.id}/go`, {})) }, "Go on"), "  ", h("button.link", { onclick: settings }, "Settings")));
      if (i.trouble) notes.push(h("p.notice", {}, "The web search did not work: " + i.trouble));
      if (i.state === "done" && !D.all.length) notes.push(h("p.notice", {}, "No source answered this question, so there is no report. Try other words, add files or turn on the web."));
      if (i.state === "done" && D.all.length && shut.length) notes.push(h("p.notice.small", {}, `${count(shut.length, "page")} could not be read, so what ${shut.length === 1 ? "it says" : "they say"} is missing here. `,
        h("button.link", { onclick: () => { this.choose(null); this.raise(true); this.under.querySelector(".shut")?.scrollIntoView({ block: "start" }); } }, [...new Set(shut.map(x => x.site))].join(", "))));
      this.notice.replaceChildren(...notes);
    });
  }
  drawReport() {
    const D = this.data, working = D.info.state === "working", parts = D.parts;
    this.once("parts", [parts, D.questions.map(q => q.title), D.question.size, !!D.all.length], () => {
      if (!D.question.size && !D.all.length) return this.report.replaceChildren(h("p.wait", {}, "A first answer comes in a few seconds. The parts follow, all at the same time."));
      const boxes = parts.map(id => {
        let x = this.sections.get(id);
        if (!x) { x = { p: h("p"), wait: h("p.wait"), title: h("h2") }; x.box = h("section" + (id === "answer" ? ".answer" : ""), {}, x.title, x.p, x.wait); this.sections.set(id, x); }
        x.title.textContent = id === "answer" ? "Short answer" : id === "clash" ? "Where the sources disagree" : D.question.get(id).title;
        return x.box;
      });
      this.report.replaceChildren(...boxes);
    });
    if (!D.question.size && !D.all.length) return;
    for (const id of parts) {
      const x = this.sections.get(id), list = D.part(id);
      const wait = id === "answer" && working && list[0]?.part === "first" ? "A first answer, from the lines that fit best. The final one takes its place when all parts are written."
        : list.length ? "" : id === "answer" ? (working ? "On its way." : "") : working && D.question.get(id).state !== "done" ? "The evidence for this part is arriving below." : D.info.state === "working" || D.info.state === "done" ? "No source answered this." : "";
      if (x.wait.textContent !== wait) x.wait.textContent = wait;
      x.box.hidden = !list.length && !wait;
      const want = list.map(one => {
        const key = JSON.stringify([one.text, one.state, one.legs, held(one)]), old = this.nodes.get(one.id);
        if (old?.key === key) return old.el;
        const el = h("span.s." + one.state + (old ? "" : ".new"), { role: "button", tabindex: -1, "data-id": one.id, "aria-pressed": String(one.id === this.chosen) },
          h("span.t", {}, one.text), "\u2060", mark(one.state, one.legs, held(one)), h("span", { hidden: true }, WORDS[one.state]));
        el.setAttribute("aria-label", `${one.text} (${one.state === "weak" ? "weak" : one.state === "fallen" ? "fallen" : one.state === "checking" ? "being checked" : one.state === "disputed" ? "sources disagree" : "stands " + WORDS[one.state]}${held(one) ? ", nothing found against it" : ""})`);
        if (old && document.activeElement === old.el) setTimeout(() => el.focus({ preventScroll: true }));
        this.nodes.set(one.id, { key, el });
        return el;
      });
      if (want.length !== x.p.children.length || want.some((el, i) => x.p.children[i] !== el)) x.p.replaceChildren(...want.flatMap(el => [el, " "]));
    }
    const all = D.all; // one stop for the Tab key: the chosen sentence, or the first
    const stop = this.nodes.get(this.chosen || all[0]?.id)?.el;
    if (stop && stop !== this.stop) { if (this.stop) this.stop.tabIndex = -1; stop.tabIndex = 0; this.stop = stop; }
  }
  drawDeck() {
    const D = this.data, shape = D.parts.map(p => D.part(p).map(x => [x.state, x.legs, x.id, held(x)]));
    this.once("deck", [shape, this.chosen], () => {
      const at = this.deckBox.scrollLeft, svg = deck(shape, { chosen: this.chosen, slots: D.question.size ? 1 : 5 });
      svg.style.minWidth = `${Math.max(...shape.map(x => x.length), 0) * shape.length * 9}px`; // a long report scrolls sideways on a phone
      this.deckBox.replaceChildren(svg); this.deckBox.scrollLeft = at;
      const on = svg.querySelector(".on")?.getBoundingClientRect();
      if (on && (on.left < 0 || on.right > innerWidth)) this.deckBox.scrollLeft += on.left - innerWidth / 2;
    });
  }
  drawTally() {
    const D = this.data, n = {};
    for (const x of D.all) (n[x.state] ||= []).push(x.id);
    const high = this.ground.classList.contains("high");
    this.once("tally", [Object.entries(n).map(([k, v]) => [k, v.length]), high, D.source.size, D.evidence.size, !!this.chosen], () => this.tally.replaceChildren(
      ...["backed", "one", "disputed", "weak", "none", "fallen"].filter(k => n[k]).map(k => h("button", { title: "Go to the next one", onclick: () => this.next(x => x.state === k) }, mark(k, 2), `${n[k].length} ${WORDS[k]}`)),
      D.all.length ? "" : h("span", {}, D.source.size ? `${count(D.source.size, "source")} so far` : "Sources will arrive here"),
      h("button.raise", { "aria-expanded": String(high), onclick: () => { if (this.chosen) this.choose(null); else this.raise(!high); } }, this.chosen ? "All sources" : high ? "Hide sources" : count(D.source.size, "source"))));
  }
  raise(high) { this.ground.classList.toggle("high", high); this.drawTally(); }
  drawUnder() {
    const D = this.data, fell = D.all.find(x => x.state === "fallen" && this.trying?.has(x.id)), one = D.sentence.get(this.chosen);
    this.trying = new Set(D.all.filter(x => x.trying).map(x => x.id));
    if (fell && !one) return this.choose(fell.id, true); // it never falls without its reason on the screen
    if (one) return this.once("under", [one, D.info.state, one.evidence.map(e => D.source.get(D.evidence.get(e)?.source)?.title)], () => { this.under.replaceChildren(...this.ground4(one)); });
    const list = [...D.source.values()].filter(x => x.state !== "same").sort((a, b) => a.n - b.n), quotes = D.used;
    this.once("under", ["all", list, quotes, D.info.state], () => {
      const had = this.shown ||= new Set();
      this.under.replaceChildren(h("ul.sources", {}, list.map(x => {
        const n = quotes[x.id], fresh = !had.has(x.id); had.add(x.id);
        const words = x.state === "failed" ? x.reason : x.state === "opening" ? "Opening" : n ? `${count(n, "quote")} in the report` : D.info.state === "working" ? "Read" : "Read, but not used in the report";
        const kids = [h("strong", {}, x.title), h("small", {}, x.origin === "file" ? "Your file" : x.site), h("small", {}, words), x.orders && h("em", {}, "Tried to give orders to the model. Removed.")];
        const cls = (x.state === "failed" || (!n && x.state === "open" && D.info.state !== "working") ? ".off" : "") + (x.state === "failed" ? ".shut" : "") + (fresh ? ".new" : "");
        return h("li" + cls, {}, x.state === "open" && !FILE ? h("button", { onclick: () => this.openPage(x.id) }, kids) : h("div", {}, kids));
      })));
    });
  }
  /* what one sentence stands on */
  ground4(one) {
    const D = this.data, ev = one.evidence.map(e => D.evidence.get(e)).filter(Boolean), clash = D.conflict.get(one.conflict);
    const title = { backed: `Stands on ${one.legs} separate sources`, one: "Stands on one source", none: "Stands on nothing", checking: "Being checked now", weak: "Weak: the source does not fully say this",
      fallen: "Fallen: more sources speak against it than for it", disputed: clash?.about ? `Sources disagree: ${clash.about}` : "Sources disagree" }[one.state];
    const proof = one.proof === "nothing" ? "Looked for more proof. Nothing new says the same." : one.proof === "found" ? "More proof was found." : one.proof === "failed" ? one.reason : "";
    const can = !FILE && (D.info.web || D.info.files?.length) && one.state !== "checking" && one.state !== "backed" && !["nothing", "found"].includes(one.proof);
    const t = one.tried, tried = !t ? "" : t.result === "failed" ? t.reason : t.result === "holds"
      ? `On ${day(t.when)} the program looked for sources against it: ${count(t.lines, "line")} from ${count(t.sources, "source")}. None speaks against it.${DOUBT.has(one.state) ? " That does not make it stronger." : " That is a good sign, not a proof."}`
      : `On ${day(t.when)} the program looked for sources against it. ${count(t.against, "source")} against it, ${t.for ? `${t.for} for it` : "none left that fully says it"}.${t.back ? " It fell, and you put it back." : ""}`;
    const free = !FILE && (D.info.web || D.info.files?.length) && one.state !== "checking" && one.part !== "clash" && (!t || t.result === "failed"), web = D.info.web && !D.info.files?.length;
    const first = ["one", "backed"].includes(one.state), look = (main, busy, wait, label, act) => h("button." + (main ? "on-earth" : "link"), { disabled: !!busy, onclick: act }, busy ? wait : label);
    const wrong = free && look(first, one.trying, "Looking for sources against it", "Try to prove this wrong", () => this.attack(one)), more = can && look(one.state !== "fallen" && (!first || !free), one.proving, "Looking for proof", "Look for more proof", () => this.prove(one));
    const fell = one.state === "fallen", back = !FILE && (fell || t?.back) && look(fell, false, "", fell ? "Put it back" : "Let it fall again", () => this.putBack(one, fell));
    const out = [h("div.stands", {}, h("div", {}, h("h2", {}, title), [...one.why, proof, tried].filter(Boolean).map(w => h("p", {}, w))),
      (wrong || more || back) && h("div.tests", {}, fell ? [back, more] : first ? [wrong, more] : [more, wrong, back], wrong && h("small", {}, `${this.takes(web)}${web && !D.info.example ? ` Sends this sentence to ${D.info.engine || "the search engine"}.` : ""}`)))];
    let groups = [["", ev]];
    if (clash) {
      const a = new Set(clash.a), b = new Set(clash.b), side = x => ev.some(e => x.has(e.id));
      const get = x => [...x].map(e => D.evidence.get(e)).filter(Boolean), rest = ev.filter(e => !a.has(e.id) && !b.has(e.id)),
        date = list => list.map(e => D.source.get(e.source)?.published || "").sort().pop() || "", [da, db] = [date(get(a)), date(get(b))];
      const label = (one, i, mine, other) => [one, clash.says?.[i] && `: ${clash.says[i]}`, mine && other && mine !== other && (mine > other ? ". This is newer" : ". This is older"), !fell && !side([a, b][i]) && ". The sentence leaves this out"].filter(Boolean).join("") + (clash.says?.[i] || !side([a, b][i]) ? "." : "");
      groups = [[label(fell ? "For it" : "One side", 0, da, db), get(a)], [label(fell ? "This made it fall" : "The other side", 1, db, da), get(b)], ["Also behind this sentence", rest]];
      if (fell) groups.unshift(...groups.splice(1, 1)); // the words that made it fall come first
    }
    out.push(h("div.words", {}, groups.flatMap(([label, list]) => bySource(list).map(quotes => {
      const e = quotes[0], src = D.source.get(e.source), leaves = [...new Set(quotes.map(x => x.leaf).filter(Boolean))];
      const info = [src.origin === "file" ? `Your file ${e.site}` : e.site, src.published && day(src.published), leaves.length && `page ${leaves.join(", ")}`].filter(Boolean).join(", ");
      return h("article", {}, label && h("p.side-label", {}, label), h("h3", {}, src.title), h("p.from", {}, info),
        h("blockquote", {}, inPlace(quotes)),
        h("div.acts", {}, !FILE && h("button.link", { onclick: () => this.openPage(e.source, e) }, "Whole page"),
          src.origin === "web" && !D.info.example && h("a.link", { href: safe(src.url), target: "_blank", rel: "noopener noreferrer" }, "Go to the site")));
    }))));
    return out;
  }
  choose(id, scroll) {
    const old = this.nodes.get(this.chosen)?.el; old?.setAttribute("aria-pressed", "false");
    this.chosen = id;
    if (id) {
      const was = this.ground.classList.contains("high"), el = this.nodes.get(id).el;
      el.setAttribute("aria-pressed", "true"); this.ground.classList.add("high");
      this.draw(); this.under.scrollTop = 0;
      const a = this.above.getBoundingClientRect(), r = el.getBoundingClientRect();
      if (scroll || r.bottom > a.bottom - 12 || r.top < a.top) this.above.scrollTop += r.top - a.top - Math.max(16, (a.height - r.height) / (scroll ? 3 : 2));
      el.focus({ preventScroll: true });
    } else { this.lowerAfter(); this.draw(); }
  }
  lowerAfter() { if (this.data.info.state !== "working") this.ground.classList.remove("high"); }
  next(want, step = 1) {
    const all = this.data.all, at = all.findIndex(x => x.id === this.chosen);
    for (let i = 1; i <= all.length; i++) { const x = all[(at + step * i + all.length * 2 + (at < 0 && step < 0 ? 1 : 0)) % all.length]; if (want(x)) return this.choose(x.id, true); }
  }
  key(e) {
    if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector("dialog[open]")) return;
    if (/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) { if (e.key === "Escape") e.target.blur(); return; }
    const inText = e.target.classList?.contains("s"), k = e.key;
    if (k === "j" || (inText && (k === "ArrowRight" || k === "ArrowDown"))) this.next(() => true);
    else if (k === "k" || (inText && (k === "ArrowLeft" || k === "ArrowUp"))) this.next(() => true, -1);
    else if (k === "n") this.next(x => DOUBT.has(x.state));
    else if (inText && (k === "Enter" || k === " ")) this.choose(e.target.dataset.id === this.chosen ? null : e.target.dataset.id);
    else if (k === "Escape" && this.chosen) this.choose(null);
    else if (k === "/" && !FILE) this.input.focus();
    else if (k === "o" && this.chosen && !FILE) { const ev = this.data.evidence.get(this.data.sentence.get(this.chosen).evidence[0]); if (!ev) return; this.openPage(ev.source, ev); }
    else return;
    e.preventDefault();
  }
  takes(web) { // twelve short questions, four at a time, and the pages
    const sec = this.data.info.pace ? this.data.info.pace * 4 + (web ? 8 : 1) : 0;
    return !sec ? "Takes about a minute." : sec > 90 ? `Takes about ${Math.round(sec / 60)} minutes.` : `Takes about ${Math.max(5, Math.round(sec / 5) * 5)} seconds.`;
  }
  attack(one) { attempt(() => call(`runs/${this.id}/sentences/${one.id}/attack`, {})); }
  putBack(one, back) { attempt(() => call(`runs/${this.id}/sentences/${one.id}/${back ? "back" : "fall"}`, {})); }
  prove(one) { attempt(() => call(`runs/${this.id}/sentences/${one.id}/prove`, {})); }
  async askMore() {
    const text = this.input.value.trim(); if (!text) return this.input.focus();
    await attempt(async () => { await call(`runs/${this.id}/ask`, { text }); this.input.value = ""; });
  }
  async drop(id, title) {
    await attempt(() => call(`runs/${this.id}/questions/${id}/drop`, {}));
    toast(`"${title}" is out of the report.`, "Undo", () => attempt(() => call(`runs/${this.id}/questions/${id}/restore`, {})));
  }
  async openPage(id, at) {
    const page = await attempt(() => call("pages/" + id)); if (!page) return;
    const spots = [...this.data.evidence.values()].filter(e => e.source === id).map(e => [e.start, e.end, "mark"]).concat(page.orders.map(([a, b]) => [a, b, "del"])).sort((a, b) => a[0] - b[0]);
    const box = h("div.text"); let i = 0, target;
    for (const [a, b, tag] of spots) {
      if (a < i) continue;
      const el = h(tag, {}, page.text.slice(a, b)); if (at ? a <= at.start && b > at.start : !target && tag === "mark") target = el;
      box.append(page.text.slice(i, a), el); i = b;
    }
    box.append(page.text.slice(i));
    const bad = page.orders.length || page.hidden_orders;
    const d = panel("page", page.title, h("p.from", {}, [page.origin === "file" ? "Your file" : page.site, page.published && "published " + day(page.published), "saved " + day(page.saved)].filter(Boolean).join(", "), ". ",
      bad ? "Crossed-out or hidden text gave orders to the model. The model never saw it. " : "", "Marked words are used as evidence."), box);
    target?.scrollIntoView({ block: "center" });
    d.querySelector("button").focus({ preventScroll: true });
  }
  showSent() {
    const D = this.data, list = [...D.sent.values()], name = { search: "Search", page: "Page", model: "Model" };
    panel("panel", D.info.example ? "Nothing left this computer" : list.length ? "What left this computer" : "Nothing left this computer",
      h("p", {}, D.info.example ? "The example runs inside the program. In a real run with the web turned on, this list would be:" : list.length ? "Every search and every page request of this run, in order. Text from your files is never used as search words." : "This run read only your files, with a model on this computer."),
      h("ol", {}, list.map(x => h("li", {}, h("b", {}, `${name[x.what]}, ${x.to}: `), x.text))));
  }
}
// A few words before the quote, so the quote itself is seen at once.
function ending(text) { const t = text.split(/\n\n|\f/).pop().replace(/\s+/g, " "); return t.length < 130 ? t : "… " + t.slice(t.indexOf(" ", t.length - 125) + 1); }
function bySource(list) {
  const by = new Map();
  for (const e of list) by.set(e.source, [...(by.get(e.source) || []), e]);
  return [...by.values()].map(q => q.sort((a, b) => a.start - b.start));
}
// All quotes from one page in one piece of text, with the words between them when they are close.
function inPlace(quotes) {
  const out = [ending(quotes[0].before)];
  quotes.forEach((e, i) => {
    out.push(h("mark", {}, e.quote));
    const next = quotes[i + 1], gap = next && next.start - e.end;
    if (!next) out.push(" ", e.after.trim() && e.after.trim() + " …");
    else out.push(gap <= e.after.length ? e.after.slice(0, gap) : " … ");
  });
  return out;
}
const safe = u => /^https?:\/\//i.test(u) ? u : "#";

if (FILE) view = new Run("file");
else {
  const boot = JSON.parse(document.getElementById("boot").textContent), run = location.pathname.match(/^\/r\/(\w+)/)?.[1];
  if (run && boot) { const d = new Data(); d.take(boot); known.set(run, d); } else if (!run) home = boot;
  show();
}

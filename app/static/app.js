/* GP scheduler app: pages and routing.
 *
 * One page per hash route (#/configure, #/runs, ...).  Everything comes from
 * the JSON API of app/server.py; the browser never builds a command line, it
 * sends values and the server builds the command with menu.py.
 */
(function () {
  "use strict";

  // ═══════════════════════════════════════════════════════════════════════
  // Helpers
  // ═══════════════════════════════════════════════════════════════════════
  var fmt = function (v, d) { return window.Charts.fmt(v, d); };

  function h(tag, props) {
    var e = document.createElement(tag);
    props = props || {};
    for (var k in props) {
      var v = props[k];
      if (v == null || v === false) continue;
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k === "html") e.innerHTML = v;
      else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), v);
      else if (k === "style") e.setAttribute("style", v);
      else if (k in e && typeof v !== "string") e[k] = v;
      else e.setAttribute(k, v === true ? "" : v);
    }
    for (var i = 2; i < arguments.length; i++) append(e, arguments[i]);
    return e;
  }
  function append(parent) {
    for (var i = 1; i < arguments.length; i++) {
      var child = arguments[i];
      if (child == null || child === false) continue;
      if (Array.isArray(child)) { child.forEach(function (c) { append(parent, c); }); continue; }
      parent.appendChild(typeof child === "string" || typeof child === "number" ? document.createTextNode(String(child)) : child);
    }
  }
  function clear(e) { while (e.firstChild) e.removeChild(e.firstChild); return e; }

  // An icon of the sprite in index.html: icon("play"), icon("check", "sm").
  var SVG_NS = "http://www.w3.org/2000/svg";
  function icon(name, cls) {
    var svg = document.createElementNS(SVG_NS, "svg"), use = document.createElementNS(SVG_NS, "use");
    svg.setAttribute("class", "ico" + (cls ? " " + cls : ""));
    svg.setAttribute("aria-hidden", "true");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  // The top of every page: what the page is, in one line, and its main actions.
  function pageHead(eyebrow, title, lede, actions) {
    return h("div", { "class": "page-head" },
      h("div", null, eyebrow ? h("div", { "class": "eyebrow", text: eyebrow }) : null, h("h1", { text: title }),
        lede ? h("p", { "class": "lede" }, lede) : null),
      actions ? h("div", { "class": "page-actions" }, actions) : null);
  }

  // A command line with a button that copies it.
  function withCopy(cmd) {
    var btn = h("button", { "class": "cmd-copy", type: "button", title: "Copy the command", "aria-label": "Copy the command" }, icon("copy", "sm"));
    btn.addEventListener("click", function () {
      var text = cmd.textContent.replace(/^\$ /, "").split("\n\n")[0];     // the command, not a warning shown under it
      var done = function () {
        btn.classList.add("done"); clear(btn).appendChild(icon("check", "sm"));
        setTimeout(function () { btn.classList.remove("done"); clear(btn).appendChild(icon("copy", "sm")); }, 1400);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { toast("Could not copy: select the text instead", true); });
      else toast("Could not copy: select the text instead", true);
    });
    return h("div", { "class": "cmd-wrap" }, cmd, btn);
  }

  var api = {
    get: function (path) {
      return fetch("/api/" + path, { cache: "no-store" }).then(function (r) {
        return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || r.statusText); return d; });
      });
    },
    post: function (path, body) {
      return fetch("/api/" + path, { method: "POST", headers: { "Content-Type": "application/json", "X-GA-App": "1" },
        body: JSON.stringify(body || {}) }).then(function (r) {
        return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || r.statusText); return d; });
      });
    }
  };

  var toastTimer = null;
  function toast(msg, isErr) {
    var t = document.getElementById("toast");
    t.textContent = msg; t.className = "toast" + (isErr ? " err" : ""); t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, isErr ? 7000 : 3500);
  }

  function when(ts) {
    if (!ts) return "–";
    var d = new Date(ts * 1000);
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" }) + " " +
      d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  }
  function duration(sec) {
    if (sec == null || !isFinite(sec)) return "–";
    sec = Math.round(sec);
    if (sec < 60) return sec + " s";
    if (sec < 3600) return Math.floor(sec / 60) + " min " + (sec % 60) + " s";
    return Math.floor(sec / 3600) + " h " + Math.floor(sec % 3600 / 60) + " min";
  }
  function pct(v) { return v == null ? "–" : fmt(v * 100, 1) + "%"; }

  var STATUS = {
    running: ["run", "running"], finished: ["ok", "finished"], failed: ["bad", "failed"],
    stopped: ["muted", "stopped"], interrupted: ["muted", "interrupted"]
  };
  function statusPill(s) { var p = STATUS[s] || ["muted", s]; return h("span", { "class": "pill " + p[0], text: p[1] }); }

  var DATA_LABEL = { original: "Original log", realistic: "Generated (realistic)", simulated: "Simulator runs", demo: "Demo (toy)", unknown: "Unknown" };
  // Worlds folder of each data source with a fixed one (menu.SOURCE_WORLDS).
  var SOURCE_WORLDS = { original: "data/worlds", realistic: "data/realistic/worlds", simulated: "data/simulated/worlds" };
  var SIMULATED_NOTE = "Runs of the simulator in SIMULATOR/: report these numbers as results on simulator runs, never mixed with results on the original log or on realistic data. All its runs replay one saved topology.";
  function dataLabel(d) { return DATA_LABEL[d] || (d && d.indexOf("folder:") === 0 ? d.slice(7) : String(d)); }

  // The raw metrics of a training run (metrics_tracker.GenerationMetrics).
  var METRICS = [
    { key: "best_completion_ratio", short: "C", label: "Completion ratio", unit: "share of jobs", better: "higher", hint: "share of the jobs that get scheduled", about: "The share of the world's jobs the formula schedules.", f: pct },
    { key: "best_mean_response", short: "R", label: "Mean response time", unit: "minutes", better: "lower", hint: "over the jobs scheduled: read it with C", about: "From arrival to completion, averaged over the jobs scheduled: read it with the completion ratio.", f: function (v) { return fmt(v, 2); } },
    { key: "best_energy", short: "E", label: "Energy", unit: "Wmin", better: "lower", hint: "over the jobs scheduled: read it with C", about: "Spent on the jobs scheduled: read it with the completion ratio.", f: function (v) { return fmt(v, 1); } }
  ];

  function callout(kind, title, body) {
    return h("div", { "class": "callout " + (kind || "") }, title ? h("span", { "class": "callout-title", text: title }) : null, body);
  }

  // A page registers its timers here; they are cleared on navigation.
  var timers = [];
  function every(ms, fn) { timers.push(setInterval(fn, ms)); }
  function stopTimers() { timers.forEach(clearInterval); timers = []; }

  var S = null;              // last /api/state
  function loadState(refresh) {
    return api.get("state" + (refresh ? "?refresh=1" : "")).then(function (s) { S = s; renderStatus(); return s; });
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Sidebar: status, running jobs, theme
  // ═══════════════════════════════════════════════════════════════════════
  function renderStatus() {
    if (!S) return;
    var box = clear(document.getElementById("app-status"));
    var m = S.module;
    var real = S.data.filter(function (d) { return d.id === "realistic"; })[0];
    var orig = S.data.filter(function (d) { return d.id === "original"; })[0];
    var sim = S.data.filter(function (d) { return d.id === "simulated"; })[0];
    var hasOrig = orig && !orig.reason, hasReal = real && real.worlds, hasSim = sim && sim.worlds;
    function line(tone, label, value) {
      return h("div", { "class": "stat-row" }, h("span", { "class": "dot " + tone }), h("span", { text: label }), h("b", { text: value }));
    }
    append(box,
      line(m.built ? (m.optimized ? "ok" : "warn") : "bad", "C++ module", m.built ? (m.optimized ? "built" : "DEBUG (slow)") : "not built"),
      line(hasOrig ? "ok" : "", "Original data", hasOrig ? orig.worlds + " worlds" : "missing"),
      line(hasReal ? "ok" : "", "Generated data", hasReal ? real.worlds + " worlds" : "none"),
      line(hasSim ? "ok" : "", "Simulator runs", hasSim ? sim.worlds + " worlds" : "none"));
  }
  function pollJobs() {
    api.get("jobs").then(function (jobs) {
      var n = jobs.filter(function (j) { return j.status === "running"; }).length;
      var b = document.getElementById("nav-running");
      b.hidden = !n; b.textContent = n;
    }).catch(function () { /* the server may be restarting */ });
  }

  function isDark() {
    var t = document.documentElement.getAttribute("data-theme");
    if (t) return t === "dark";
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    var f = document.querySelector(".guide-frame");
    try { if (f && f.contentDocument) f.contentDocument.documentElement.setAttribute("data-theme", t); } catch (e) { /* ignore */ }
    themeLabel();
  }
  // The button names the theme it switches to, with the matching icon.
  function themeLabel() {
    var dark = isDark();
    append(clear(document.getElementById("theme-toggle")), icon(dark ? "sun" : "moon"), h("span", { text: dark ? "Light theme" : "Dark theme" }));
  }
  function initTheme() {
    var stored = null;
    try { stored = localStorage.getItem("onboarding-theme"); } catch (e) { /* ignore */ }
    if (stored) applyTheme(stored); else themeLabel();
    document.getElementById("theme-toggle").addEventListener("click", function () {
      var next = isDark() ? "light" : "dark";
      applyTheme(next);
      try { localStorage.setItem("onboarding-theme", next); } catch (e) { /* ignore */ }
      route();                          // charts pick up the new colours on re-render
    });
    if (window.matchMedia) {                // the system theme changed and no theme was chosen here
      var mq = window.matchMedia("(prefers-color-scheme: dark)");
      if (mq.addEventListener) mq.addEventListener("change", function () { themeLabel(); });
    }
    document.getElementById("menu-toggle").addEventListener("click", function () {
      var side = document.getElementById("sidebar");
      var open = side.classList.toggle("open");
      this.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Router
  // ═══════════════════════════════════════════════════════════════════════
  var view = function () { return document.getElementById("view"); };
  function parseHash() {
    var raw = location.hash.replace(/^#\/?/, "") || "home";
    var q = raw.indexOf("?"), path = q < 0 ? raw : raw.slice(0, q), params = {};
    if (q >= 0) raw.slice(q + 1).split("&").forEach(function (kv) {
      var i = kv.indexOf("="); if (i > 0) params[decodeURIComponent(kv.slice(0, i))] = decodeURIComponent(kv.slice(i + 1));
    });
    var parts = path.split("/");
    return { page: parts[0], rest: parts.slice(1).join("/"), params: params };
  }
  function go(hash) { location.hash = hash; }

  var PAGES = {};
  function route() {
    stopTimers();
    var r = parseHash(), v = view();
    v.className = "content app-content";
    // The Q&A is a guide page (docs/onboarding/qa.html) with its own sidebar
    // entry, so that the answers exist once and also open from the folder.
    var isQa = r.page === "guide" && /^qa\.html/.test(r.rest);
    Array.prototype.forEach.call(document.querySelectorAll(".nav-list a"), function (a) {
      var on = a.getAttribute("data-route") === (isQa ? "qa" : r.page) ||
        (r.page === "job" && a.getAttribute("data-route") === "jobs") ||
        ((r.page === "run" || r.page === "ftest") && a.getAttribute("data-route") === "runs") ||
        (r.page === "experiment" && a.getAttribute("data-route") === "experiments");
      if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    document.getElementById("sidebar").classList.remove("open");
    var page = PAGES[r.page] || PAGES.home;
    clear(v);
    if (window.Charts) window.Charts.resetViews();         // a zoom belongs to the page it was made on
    try { page(v, r); } catch (e) { append(v, callout("warn", "This page failed", e.message)); }
    if (r.page !== "guide") window.scrollTo(0, 0);
  }
  function failed(v) {
    return function (e) { append(v, callout("warn", "Could not load", e.message)); };
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Overview
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.home = function (v) {
    append(v, pageHead("GP scheduler", "Overview",
      "Train a scheduling formula, watch it evolve live, and analyse every result on this machine. Every button runs an ordinary command of the project, and the app always shows which one.",
      [h("a", { "class": "btn", href: "#/guide/index.html" }, icon("book"), "Read the guide"),
        h("a", { "class": "btn btn-primary", href: "#/configure" }, icon("play"), "New training run")]));
    var alerts = h("div"), flow = h("div", { "class": "flow" }), status = h("div"), recent = h("div");
    append(v, alerts, flow,
      h("h2", { text: "This machine" }), status,
      h("div", { "class": "section-head" }, h("h2", { text: "Latest runs" }), h("a", { href: "#/runs", text: "All training runs" })), recent,
      h("h2", { text: "Go further" }),
      h("div", { "class": "cards" },
        h("a", { "class": "card", href: "#/compare" }, h("div", { "class": "step", text: "Analyse" }), h("h3", { text: "Compare runs" }), h("p", { text: "Two to eight runs side by side, world by world." })),
        h("a", { "class": "card", href: "#/experiments" }, h("div", { "class": "step", text: "Statistics" }), h("h3", { text: "Experiments" }), h("p", { text: "Several seeds, Mann-Whitney U and A12 against a reference." })),
        h("a", { "class": "card", href: "#/snapshots" }, h("div", { "class": "step", text: "Inspect" }), h("h3", { text: "World snapshots" }), h("p", { text: "One world as a timeline: satellites and their jobs." })),
        h("a", { "class": "card", href: "#/guide/index.html" }, h("div", { "class": "step", text: "Learn" }), h("h3", { text: "Onboarding guide" }), h("p", { text: "What the project does and how, from zero." }))));

    // The four steps of the work, each with its state on this machine.
    var seen = { s: null, runs: null };
    function step(n, ico, title, text, href, state, tone) {
      return h("a", { "class": "flow-step" + (tone ? " " + tone : ""), href: href },
        h("div", { "class": "flow-top" }, h("span", { "class": "flow-num" }, tone === "done" ? icon("check") : String(n)), icon(ico)),
        h("h3", { text: title }), h("p", { text: text }),
        h("div", { "class": "flow-state" }, h("span", { text: state }), icon("arrow")));
    }
    function drawFlow() {
      var s = seen.s, runs = seen.runs;
      var prep = ["Checking…", ""], running = s ? s.running.length : 0;
      if (s) {
        var usable = s.data.filter(function (d) { return !d.reason && d.id !== "demo"; });
        prep = !s.module.built ? ["Build the module first", "warn"] : !s.module.optimized ? ["Debug build: rebuild it", "warn"]
          : !usable.length ? ["No real data yet", "warn"] : ["Ready", "done"];
      }
      append(clear(flow),
        step(1, "database", "Prepare", "Build the C++ module and get the worlds to train on.", "#/data", prep[0], prep[1]),
        step(2, "sliders", "Configure a run", "Pick the data and the settings, each one explained, then start.", "#/configure",
          s ? s.configs.length + " saved configuration" + (s.configs.length === 1 ? "" : "s") : "Start here"),
        step(3, "activity", "Watch it live", "Follow the output, the best formula and the curves as it evolves.", "#/jobs",
          running ? running + " running now" : "No job running"),
        step(4, "chart", "Analyse", "Read the curves world by world, compare runs, test over several seeds.", "#/runs",
          runs == null ? "Training runs" : runs.length ? runs.length + " run" + (runs.length === 1 ? "" : "s") + " on this machine" : "No runs yet"));
    }
    drawFlow();

    loadState().then(function (s) {
      seen.s = s; drawFlow();
      var m = s.module;
      if (!m.built) append(alerts, callout("warn", "The C++ module is not built", h("p", null, "Nothing can be trained until it is. Build it on ", h("a", { href: "#/data", text: "Data, build & tests" }), ". Detail: ", h("code", { text: m.error || "?" }))));
      else if (!m.optimized) append(alerts, callout("warn", "Debug build loaded", "The module is unoptimised and many times slower. Rebuild it (optimised) before any experiment."));
      var usable = s.data.filter(function (d) { return !d.reason && d.id !== "demo"; });
      if (!usable.length) append(alerts, callout("warn", "No real data", h("p", null, "Neither the original log nor generated or simulator worlds are here. Generate realistic data or run the simulator on ", h("a", { href: "#/data", text: "Data, build & tests" }), ", or train on demo data to try the program.")));
      append(status, h("div", { "class": "kpis" },
        kpi("C++ module", m.built ? (m.optimized ? "Ready" : "Debug") : "Not built", m.built ? (m.build_type + " build") : "", m.built ? (m.optimized ? "ok" : "warn") : "bad"),
        s.data.filter(function (d) { return d.id !== "demo"; }).map(function (d) { return kpi(d.label, d.worlds ? d.worlds + " worlds" : "–", d.hint, d.worlds ? "ok" : ""); }),
        kpi("Configurations", String(s.configs.length), s.configs.map(function (c) { return c.name; }).join(", ")),
        kpi("Jobs running", String(s.running.length), s.running.map(function (j) { return j.title; }).join("; "))));
    }).catch(failed(status));
    api.get("runs").then(function (runs) {
      seen.runs = runs; drawFlow();
      if (!runs.length) { append(recent, h("div", { "class": "empty" }, "No training runs yet. ", h("a", { href: "#/configure", text: "Configure a run" }), " to start one.")); return; }
      append(recent, runsTable(runs.slice(0, 6), null));
    }).catch(failed(recent));
  };

  // A tile: a label, one value, a note.  tone ("ok", "warn", "bad", "") adds a state dot.
  function kpi(label, value, note, tone) {
    return h("div", { "class": "kpi" }, h("div", { "class": "label" }, tone != null ? h("span", { "class": "dot " + tone }) : null, label),
      h("div", { "class": "value", text: value }), note ? h("div", { "class": "note", text: note }) : null);
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Configure a run
  // ═══════════════════════════════════════════════════════════════════════
  // Slider ranges for comfort only; the number field accepts anything the
  // setting allows (min/max come from menu.SETTINGS on the server).
  var SLIDERS = {
    generations: [10, 1000, 10], population_size: [10, 500, 10], max_depth: [1, 12, 1],
    convergence_threshold: [1, 50, 1], worlds_per_eval: [1, 10, 1], tournament_size: [1, 15, 1],
    hoist_rate: [0, 1, 0.01], internal_crossover_bias: [0, 1, 0.05], clone_retries: [0, 10, 1],
    initial_max_depth: [-1, 12, 1], print_every: [0, 200, 10]
  };
  var LOCKED = { collect_metrics: "always on in the app: the live charts read the CSV",
    metrics_prefix: "the app names the files after the job, so no earlier run is overwritten" };
  var draft = null;            // the configurator keeps its state while you look at other pages

  PAGES.configure = function (v, r) {
    append(v, pageHead("Train a scheduling formula", "Configure a run",
      "Three steps: pick a starting configuration, choose the data, change the settings you want. Each setting says what it does, and the exact command is always shown beside the Start button."));
    var body = h("div");
    append(v, body);
    loadState().then(function (s) {
      var base = r.params.base != null ? r.params.base : (draft ? draft.base : "");
      var p = (draft && draft.base === base && r.params.base == null) ? Promise.resolve(null) : api.get("config" + (base ? "?name=" + encodeURIComponent(base) : ""));
      return p.then(function (cfg) {
        if (cfg) {
          var values = cfg.values;
          if (!base || !cfg.file || (!("demo" in cfg.file) && !("worlds_dir" in cfg.file))) {
            var keep = draft ? { demo: draft.values.demo, worlds_dir: draft.values.worlds_dir } : null;
            if (keep) { values.demo = keep.demo; values.worlds_dir = keep.worlds_dir; }
            else applyData(values, s.best_data, "");
          }
          draft = { base: base, baseValues: JSON.parse(JSON.stringify(cfg.values)), values: values };
        }
        buildConfigurator(body, s);
      });
    }).catch(failed(body));
  };

  function applyData(values, ident, folder) {
    values.demo = ident === "demo";
    values.worlds_dir = ident === "demo" ? "data/worlds" : SOURCE_WORLDS[ident] || folder || "data/worlds";
  }
  function dataOf(values) {
    if (values.demo) return "demo";
    for (var k in SOURCE_WORLDS) if (SOURCE_WORLDS[k] === values.worlds_dir) return k;
    return "folder";
  }

  function buildConfigurator(root, s) {
    clear(root);
    var values = draft.values, baseValues = draft.baseValues;
    var layout = h("div", { "class": "config-layout" }), main = h("div"), side = h("div", { "class": "config-side" });
    append(root, layout); append(layout, main, side);

    // ── 1. starting configuration ─────────────────────────────────────────
    var baseSel = h("select", { onchange: function () { go("#/configure?base=" + encodeURIComponent(this.value)); } },
      h("option", { value: "", text: "Built-in defaults" }),
      s.configs.map(function (c) { return h("option", { value: c.name, text: c.name + "  (" + c.describe + ")", selected: c.name === draft.base }); }));
    append(main, h("div", { "class": "panel" },
      stepHead(1, "Starting configuration", "A file in runConfigurations/. Whatever you change below is added on top of it and marked as changed."),
      baseSel));

    // ── 2. data ────────────────────────────────────────────────────────────
    var dataPanel = h("div", { "class": "panel" },
      stepHead(2, "Data", "Which worlds the formulas are trained on. A world is one batch of about 100 jobs with the satellites that can run them. Results on different data must never be mixed."));
    var cards = h("div", { "class": "choice-cards" });
    var current = dataOf(values);
    s.data.forEach(function (d) {
      var off = !!d.reason && d.id !== "demo";
      var input = h("input", { type: "radio", name: "data", value: d.id, checked: current === d.id, disabled: off,
        onchange: function () { applyData(values, d.id, ""); buildConfigurator(root, s); } });
      append(cards, h("label", { "class": "choice" + (current === d.id ? " on" : "") + (off ? " off" : ""), title: d.reason || "" },
        input, h("b", { text: d.label }), h("span", { "class": "hint", text: d.reason || d.hint })));
    });
    var folderInput = h("input", { type: "text", "class": "mono", value: current === "folder" ? values.worlds_dir : "", placeholder: "another folder with world_*.csv",
      onchange: function () { if (this.value.trim()) { applyData(values, "folder", this.value.trim()); buildConfigurator(root, s); } } });
    append(cards, h("label", { "class": "choice free" + (current === "folder" ? " on" : "") }, h("b", { text: "Another folder" }), h("span", { "class": "hint" }, folderInput)));
    append(dataPanel, cards);
    if (values.demo) append(dataPanel, callout("warn", "Demo data", "Toy data written to data/demo: the pipeline is real, the numbers mean nothing. Never report them."));
    if (current === "realistic") append(dataPanel, h("p", { "class": "small muted", text: "Generated data from real Starlink orbits: label every result as generated and keep it apart from results on the original log." }));
    if (current === "simulated") append(dataPanel, h("p", { "class": "small muted", text: SIMULATED_NOTE }));
    append(main, dataPanel);

    // ── 3. settings ────────────────────────────────────────────────────────
    var GROUP_TEXT = { Search: ["Search", "how long and how wide"], Operators: ["Operators", "how new formulas are made"],
      Fitness: ["Decoder & fitness", "how formulas are scored"], Output: ["Output", "what the run writes"] };
    var filter = h("input", { type: "text", placeholder: "Find a setting…", "aria-label": "Find a setting", oninput: function () { applyFilter(); } });
    var onlyChanged = h("input", { type: "checkbox", onchange: function () { applyFilter(); } });
    var shownGroup = "";                         // "" = every group
    var tabs = h("div", { "class": "seg", role: "group", "aria-label": "Group of settings" });
    append(main, stepHead(3, "Settings", "Everything main.py accepts. Rows you changed are marked; the others keep the value of the starting configuration.", "bare"),
      h("div", { "class": "toolbar" }, h("div", { "class": "search" }, icon("search"), filter), tabs, h("span", { "class": "grow" }),
        h("label", { "class": "check" }, onlyChanged, "Only changed"),
        h("button", { "class": "btn btn-small", type: "button", onclick: function () {
          var keep = { demo: values.demo, worlds_dir: values.worlds_dir };
          draft.values = JSON.parse(JSON.stringify(baseValues)); draft.values.demo = keep.demo; draft.values.worlds_dir = keep.worlds_dir;
          buildConfigurator(root, s);
        } }, icon("reset"), "Reset all")));
    var rows = [], sections = [];
    var noMatch = h("div", { "class": "empty", text: "No setting matches.", hidden: true });
    s.groups.forEach(function (group) {
      var text = GROUP_TEXT[group] || [group, ""];
      var body = h("div", { "class": "group-body" });
      var section = h("section", { "class": "group" },
        h("div", { "class": "group-head" }, h("h4", { text: text[0] }), text[1] ? h("span", { text: text[1] }) : null), body);
      s.settings.filter(function (st) { return st.group === group; }).forEach(function (st) {
        var row = settingRow(st, values, baseValues, function () { refreshSide(); drawTabs(); });
        rows.push({ el: row, st: st, group: group });
        append(body, row);
      });
      sections.push({ el: section, group: group });
      append(main, section);
    });
    append(main, noMatch);
    // In a narrow window the summary panel is below all the settings, so a
    // bar with the Start button stays at the bottom of the screen.
    var barText = h("span", { "class": "start-bar-text" });
    var startBtn2 = h("button", { "class": "btn btn-primary", type: "button", onclick: function () { start(); } }, icon("play"), "Start the run");
    append(main, h("div", { "class": "start-bar" }, barText,
      h("button", { "class": "btn btn-ghost btn-small", type: "button", text: "Command and warnings", onclick: function () { side.scrollIntoView({ behavior: "smooth" }); } }), startBtn2));
    function setStart(off) { startBtn.disabled = off; startBtn2.disabled = off; }
    function isChanged(st) { return values[st.key] !== baseValues[st.key] && !LOCKED[st.key]; }
    // One button per group, with the number of settings changed in it.
    function drawTabs() {
      clear(tabs);
      [""].concat(s.groups).forEach(function (group) {
        var n = rows.filter(function (r) { return (!group || r.group === group) && isChanged(r.st); }).length;
        append(tabs, h("button", { type: "button", "aria-pressed": shownGroup === group ? "true" : "false",
          onclick: function () { shownGroup = group; drawTabs(); applyFilter(); } },
          group ? (GROUP_TEXT[group] || [group])[0] : "All", n ? h("span", { "class": "count", title: n + " changed", text: n }) : null));
      });
    }
    function applyFilter() {
      var q = filter.value.trim().toLowerCase(), any = false;
      rows.forEach(function (r) {
        var text = (r.st.label + " " + r.st.flag + " " + r.st.help).toLowerCase();
        var show = (!shownGroup || r.group === shownGroup) && (!q || text.indexOf(q) >= 0) && (!onlyChanged.checked || values[r.st.key] !== baseValues[r.st.key]);
        r.el.hidden = !show; r.shown = show;
        any = any || show;
      });
      sections.forEach(function (sec) { sec.el.hidden = !rows.some(function (r) { return r.group === sec.group && r.shown; }); });
      noMatch.hidden = any;
    }
    drawTabs();

    // ── side panel: summary, warnings, command, actions ─────────────────────
    var summary = h("div"), warnings = h("div", { "class": "warnings" }), cmd = h("div", { "class": "cmd", text: "…" });
    var startBtn = h("button", { "class": "btn btn-primary btn-lg btn-block", type: "button", onclick: start }, icon("play"), "Start the run");
    var saveName = h("input", { type: "text", placeholder: "name, e.g. my-run", "aria-label": "Name of the configuration" });
    var replace = h("input", { type: "checkbox" });
    append(side, h("div", { "class": "panel" }, h("h4", { text: "Your run" }), summary, warnings,
      h("div", { "class": "field-label", text: "Command the app will run" }), withCopy(cmd),
      startBtn, h("p", { "class": "small muted", style: "margin:10px 0 0;text-align:center" }, "It opens the live view. Earlier runs are under ", h("a", { href: "#/jobs", text: "Jobs" }), ".")),
      h("div", { "class": "panel" }, h("h4", { text: "Save as a configuration" }),
        h("p", { "class": "small muted", style: "margin-top:0", text: "Writes runConfigurations/NAME.json, so the same run starts again with ./run NAME or from the list in step 1." }),
        saveName, h("div", { "class": "row space", style: "margin-top:10px" }, h("label", { "class": "check" }, replace, "Replace if it exists"),
          h("button", { "class": "btn", type: "button", onclick: save }, icon("save"), "Save"))));

    var previewTimer = null, lastRate = null;
    api.get("jobs").then(function (jobs) {
      // speed of the last finished training on this machine, for a time estimate
      var done = jobs.filter(function (j) { return j.kind === "train" && j.status === "finished" && j.ended && j.info && j.info.values; })[0];
      if (done) {
        var vv = done.info.values, evals = vv.generations * vv.population_size * vv.worlds_per_eval;
        lastRate = evals / Math.max(1, done.ended - done.started);
      }
      refreshSide();
    });
    function refreshSide() {
      var changed = s.settings.filter(function (st) { return values[st.key] !== baseValues[st.key]; });
      var evals = values.generations * values.population_size * values.worlds_per_eval;
      clear(summary);
      barText.textContent = (changed.length ? changed.length + " setting" + (changed.length === 1 ? "" : "s") + " changed" : "No setting changed") + " · " + evals.toLocaleString() + " formula evaluations";
      append(summary, h("div", { "class": "kpis compact" },
        kpi("Changed settings", String(changed.length), changed.map(function (c) { return c.label; }).join(", ") || "none"),
        kpi("Formula evaluations", evals.toLocaleString(), lastRate ? "≈ " + duration(evals / lastRate) + " at the speed of your last run" : "generations × population × worlds")));
      clear(warnings);
      if (!s.module.built) append(warnings, callout("warn", null, "The C++ module is not built: build it first (Data, build & tests)."));
      else if (!s.module.optimized) append(warnings, callout("warn", null, "Debug module: many times slower than the optimised build."));
      if (values.seed < 0) append(warnings, callout("", null, "Seed -1: the run cannot be repeated exactly. Use a seed of 0 or more for anything you report."));
      if (values.hop_count_input) append(warnings, callout("warn", null, "Hop count input is on: it is only known after a job has run, so a real scheduler could not use it."));
      if (values.max_depth > 8) append(warnings, callout("", null, "Depth above 8: trees grow large and slow (bloat). The thesis uses 4."));
      clearTimeout(previewTimer);
      previewTimer = setTimeout(function () {
        api.post("preview", { kind: "train", base: draft.base || null, values: values }).then(function (p) {
          cmd.textContent = p.command.replace("'<job id>'", "<job id>");
          setStart(!s.module.built);
        }).catch(function (e) { cmd.textContent = e.message; setStart(true); });
      }, 200);
    }
    function start() {
      setStart(true);
      api.post("jobs", { kind: "train", base: draft.base || null, values: values }).then(function (job) {
        toast("Started " + job.id);
        go("#/job/" + job.id);
      }).catch(function (e) { toast(e.message, true); setStart(false); });
    }
    function save() {
      var name = saveName.value.trim();
      if (!name) { toast("Type a name first", true); return; }
      api.post("configs", { name: name, base: draft.base || null, values: values, overwrite: replace.checked }).then(function (res) {
        toast("Saved " + res.saved + ". Run it with ./run " + res.name);
        go("#/configure?base=" + encodeURIComponent(res.name));
      }).catch(function (e) { toast(e.message, true); });
    }
    refreshSide();
  }

  // The numbered title of one step of the configurator.
  function stepHead(n, title, text, extra) {
    return h("div", { "class": "step-head" + (extra ? " " + extra : "") }, h("span", { "class": "step-num", text: String(n) }),
      h("div", null, h("h3", { text: title }), text ? h("p", { text: text }) : null));
  }

  function settingRow(st, values, baseValues, onChange) {
    var row = h("div", { "class": "setting" }), err = h("div", { "class": "err" });
    var tag = h("span", { "class": "changed-tag" });
    var locked = LOCKED[st.key];
    function mark() {
      var changed = values[st.key] !== baseValues[st.key];
      row.classList.toggle("changed", changed && !locked);
      tag.textContent = changed && !locked ? "changed (was " + show(baseValues[st.key]) + ")" : "";
    }
    function show(v) { return typeof v === "boolean" ? (v ? "on" : "off") : (v === "" ? "empty" : String(v)); }
    var control = h("div", { "class": "control" });
    if (st.kind === "bool") {
      var box = h("input", { type: "checkbox", checked: !!values[st.key], disabled: !!locked,
        onchange: function () { values[st.key] = this.checked; mark(); onChange(); } });
      append(control, h("label", { "class": "switch" }, box, h("span", { text: values[st.key] ? "on" : "off" })));
      box.addEventListener("change", function () { box.nextSibling.textContent = box.checked ? "on" : "off"; });
    } else if (st.kind === "str") {
      append(control, h("input", { type: "text", value: values[st.key], disabled: !!locked, placeholder: st.key === "snapshots_prefix" ? "(the job id)" : "",
        oninput: function () { values[st.key] = this.value; mark(); onChange(); } }));
    } else {
      var isInt = st.kind === "int", range = SLIDERS[st.key];
      var num = h("input", { type: "number", value: values[st.key], step: isInt ? 1 : (range ? range[2] : "any"),
        min: st.min != null ? st.min : null, max: st.max != null ? st.max : null });
      var slider = range ? h("input", { type: "range", min: range[0], max: range[1], step: range[2], value: values[st.key] }) : null;
      var set = function (text, from) {
        var n = Number(text);
        var problem = text === "" || !isFinite(n) ? "a number is needed" : isInt && Math.floor(n) !== n ? "a whole number is needed"
          : st.min != null && n < st.min ? "at least " + st.min : st.max != null && n > st.max ? "at most " + st.max : "";
        err.textContent = problem;
        if (problem) return;
        values[st.key] = n;
        if (from !== num) num.value = n;
        if (slider && from !== slider) slider.value = n;
        mark(); onChange();
      };
      num.addEventListener("input", function () { set(num.value, num); });
      if (slider) slider.addEventListener("input", function () { set(slider.value, slider); });
      append(control, num, slider);
    }
    append(control, err);
    var limits = [];
    if (st.min != null) limits.push("min " + st.min);
    if (st.max != null) limits.push("max " + st.max);
    append(row, h("div", { "class": "name" }, st.label, h("code", { text: st.flag })),
      control,
      h("div", { "class": "help" }, st.help, limits.length ? " (" + limits.join(", ") + ")" : "",
        locked ? h("div", { "class": "small", text: "Fixed: " + locked + "." }) : null, h("div", null, tag)));
    if (locked) row.classList.add("locked");
    mark();
    return row;
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Jobs
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.jobs = function (v) {
    append(v, pageHead("Work", "Jobs", "Every command the app started, now and in earlier sessions. Click one for its output and live charts. The output is kept in metrics/app/.",
      h("a", { "class": "btn btn-primary", href: "#/configure" }, icon("play"), "New training run")));
    var box = h("div");
    append(v, box);
    function load() {
      api.get("jobs").then(function (jobs) {
        clear(box);
        if (!jobs.length) { append(box, h("div", { "class": "empty" }, "No jobs yet. ", h("a", { href: "#/configure", text: "Configure a run" }), " to start the first one.")); return; }
        var tbody = h("tbody");
        jobs.forEach(function (j) {
          append(tbody, h("tr", { onclick: function () { go("#/job/" + j.id); } },
            h("td", null, when(j.started)), h("td", null, j.title, h("span", { "class": "sub mono", text: j.id })),
            h("td", null, statusPill(j.status)), h("td", { "class": "num", text: duration((j.ended || Date.now() / 1000) - j.started) })));
        });
        append(box, h("div", { "class": "table-wrap" }, h("table", { "class": "clickable" },
          h("thead", null, h("tr", null, h("th", { text: "Started" }), h("th", { text: "Job" }), h("th", { text: "Status" }), h("th", { "class": "num", text: "Duration" }))), tbody)));
      }).catch(failed(box));
    }
    load();
    every(3000, load);
  };

  PAGES.job = function (v, r) {
    var id = r.rest, head = h("div"), live = h("div"), logBox = h("div", { "class": "log", tabindex: "0" });
    var follow = h("input", { type: "checkbox", checked: true });
    append(v, head, live, h("div", { "class": "section-head" }, h("h2", { text: "Output" }),
      h("label", { "class": "check" }, follow, "Follow the end")), logBox);
    var offset = -1, job = null, lastCsvMtime = null, charts = null;

    function renderHead() {
      clear(head);
      var running = job.status === "running";
      var stop = h("button", { "class": "btn btn-danger", type: "button", disabled: !running, onclick: function () {
        if (!confirm("Stop this job? A training run keeps its CSV up to the last generation.")) return;
        api.post("jobs/" + id + "/stop").then(function () { toast("Stopping…"); });
      } }, icon("stop"), "Stop");
      var links = [];
      if (job.kind === "train" && job.info.metrics_csv) links.push(h("a", { "class": "btn", href: "#/run?name=" + encodeURIComponent(job.info.metrics_csv) }, icon("chart"), "Open the analysis"));
      if (job.kind === "train") links.push(h("a", { "class": "btn", href: "#/configure", text: "New run like this", onclick: function (e) {
        e.preventDefault();
        api.get("config" + (job.info.base ? "?name=" + encodeURIComponent(job.info.base) : "")).then(function (c) {
          var values = JSON.parse(JSON.stringify(job.info.values));
          values.metrics_prefix = c.values.metrics_prefix;        // the app sets these per job
          if (values.snapshots_prefix === job.id) values.snapshots_prefix = c.values.snapshots_prefix;
          draft = { base: job.info.base || "", baseValues: c.values, values: values };
          go("#/configure");
        });
      } }));
      if (job.kind === "formula_test") {
        if (job.status === "finished") links.push(h("a", { "class": "btn btn-primary", href: "#/ftest?path=" + encodeURIComponent(job.info.out) }, icon("chart"), "Open the results"));
        // exit status 1: the self-check failed, the results are written and marked invalid
        else if (job.status === "failed") links.push(h("a", { "class": "btn", href: "#/ftest?path=" + encodeURIComponent(job.info.out) }, icon("chart"), "Open the results, if written (self-check failed?)"));
        links.push(h("a", { "class": "btn", href: "#/run?name=" + encodeURIComponent(job.info.run), text: "The run" }));
      }
      if (job.kind === "experiment" && job.info.out) links.push(h("a", { "class": "btn", href: "#/experiments", text: "Open the results" }));
      var top = pageHead("Job · " + job.kind, job.title, null, [links, running ? stop : null]);
      append(top.firstChild, h("div", { "class": "page-meta" }, statusPill(job.status),
        h("span", { "class": "muted small", text: "started " + when(job.started) + " · " + duration((job.ended || Date.now() / 1000) - job.started) + (job.returncode != null ? " · exit code " + job.returncode : "") })));
      append(head, top, withCopy(h("div", { "class": "cmd", text: "$ " + job.display })));
      if (job.status === "stopped" && job.kind === "train") append(head, callout("", null, "Stopped: the metrics CSV holds every generation up to the stop; the summary line and the NumPy/PNG files were not written."));
      if (job.status === "interrupted") append(head, callout("", null, "The app was closed while this job ran, so its end is unknown."));
    }

    function pollLog() {
      api.get("jobs/" + id + "/log?offset=" + offset).then(function (d) {
        if (offset === -1 && d.offset > 0 && d.text.length >= 256 * 1024) logBox.textContent = "… (earlier output cut)\n";
        offset = d.offset;
        if (d.text) {
          var frag = document.createDocumentFragment();
          d.text.split(/(?<=\n)/).forEach(function (line) {
            var cls = /Best tree:|New best/.test(line) ? "hl" : /\[app\] finished|Jobs scheduled/.test(line) ? "ok" : /Error|Traceback|failed|\[app\] (failed|stopped)/.test(line) ? "bad" : null;
            if (cls) frag.appendChild(h("span", { "class": cls, text: line })); else frag.appendChild(document.createTextNode(line));
          });
          logBox.appendChild(frag);
          if (follow.checked) logBox.scrollTop = logBox.scrollHeight;
        }
        if (job && d.status !== job.status) loadJob();
      }).catch(function () { /* retry next tick */ });
    }

    function pollMetrics() {
      if (!job || job.kind !== "train") return;
      api.get("runs/one?name=" + encodeURIComponent(job.info.metrics_csv)).then(function (run) {
        var g = run.columns.generation || [];
        var key = g.length + ":" + job.status;
        if (key === lastCsvMtime) return;
        lastCsvMtime = key;
        if (!charts) { charts = h("div"); append(clear(live), charts); }
        renderLive(charts, run, job);
      }).catch(function () {
        if (!charts) { clear(live); append(live, h("p", { "class": "muted", text: job.status === "running" ? "Waiting for the first generation…" : "No metrics were written." })); }
      });
    }

    function loadJob() {
      return api.get("jobs/" + id).then(function (j) { job = j; renderHead(); pollMetrics(); });
    }
    loadJob().then(function () {
      pollLog();
      every(1500, function () { pollLog(); if (job.status === "running") { pollMetrics(); renderHead(); } });
    }).catch(failed(v));
  }

  function renderLive(box, run, job) {
    clear(box);
    var c = run.columns, n = (c.generation || []).length, total = job.info.values.generations;
    var last = n - 1, worlds = run.worlds || [];
    var bf = run.best_formula;
    append(box, h("div", { "class": "kpis" },
      kpi("Generation", n + " / " + total, Math.round(100 * n / Math.max(1, total)) + "% done" + (job.status === "running" ? "" : " · " + job.status)),
      kpi("World", String(worlds.length), "the run moves on after " + job.info.values.convergence_threshold + " generations without a better formula"),
      METRICS.map(function (m) { return kpi(m.label + " (best formula)", last >= 0 ? m.f(c[m.key][last]) : "–", m.better + " is better · on the current world"); })));
    var prog = h("progress", { "class": "bar", max: total, value: n, "aria-label": "Generations done" });
    append(box, prog);
    if (bf) append(box, h("div", { "class": "panel" }, h("h4", { text: "Best formula at generation " + bf.generation }), h("div", { "class": "formula", text: bf.tree })));
    append(box, runCharts(run, job.info.values));
    append(box, h("h2", { text: "Formulas and world changes" }), formulaSection(run));
  }

  // The worlds of a run as spans of generations, for the charts: a stripe per
  // world with its number, and "World k" in the tooltip.
  function worldSpans(run) {
    return (run.worlds || []).map(function (w) {
      return { from: w.first, to: w.last, tag: w.world, label: "World " + w.world + " · generations " + w.first + " to " + w.last };
    });
  }

  // How to read the charts of a run, in two or three sentences.
  function chartsHelp(run) {
    var n = (run.worlds || []).length;
    return h("p", { "class": "small muted chart-help" },
      "Each chart follows the best formula, generation by generation. ",
      n > 1 ? "The run trained on " + n + " worlds, one after the other, and a value is measured on the world of its generation: the line jumps when the world changes, and a jump says the new world is easier or harder, not that the formula got better or worse. " : "",
      h("b", { text: "Drag across a chart to zoom in" }), " on a stretch of generations (every chart follows); double-click to zoom out. Zoomed in, each world is a stripe with its number on top.");
  }

  // The four charts of one run: fitness, then the three raw metrics.
  function runCharts(run, values) {
    var c = run.columns, g = c.generation || [];
    var spans = worldSpans(run);
    var grid = h("div", { "class": "grid-2" });
    var fit = h("div"), cs = METRICS.map(function () { return h("div"); });
    append(grid, fit, cs);
    setTimeout(function () {
      window.Charts.line(fit, { title: "Fitness", better: "higher", subtitle: "The score the GP optimises. It is relative to the population of its world: compare it within one world only.",
        xLabel: "generation", xName: "Generation", sync: "generation", spans: spans, spanName: "world", series: [
          { name: "Best formula", slot: 1, points: g.map(function (x, i) { return [x, c.best_fitness[i]]; }) },
          { name: "Population mean ± sd", slot: 2, points: g.map(function (x, i) { return [x, c.mean_fitness[i]]; }),
            band: g.map(function (x, i) { return [x, c.mean_fitness[i] - c.fitness_std[i], c.mean_fitness[i] + c.fitness_std[i]]; }) }] });
      METRICS.forEach(function (m, k) {
        window.Charts.line(cs[k], { title: m.label + " of the best formula", better: m.better, subtitle: m.about,
          yLabel: m.unit, xLabel: "generation", xName: "Generation", sync: "generation", spans: spans, spanName: "world", yFmt: m.f, yMin: m.short === "C" ? 0 : null,
          series: [{ name: m.label, slot: 1, points: g.map(function (x, i) { return [x, c[m.key][i]]; }) }] });
      });
    }, 0);
    return h("div", null, chartsHelp(run), grid);
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Formulas and world changes (the formula log main.py writes next to the
  // metrics CSV, read by app/analysis.py formula_history)
  // ═══════════════════════════════════════════════════════════════════════
  function shortText(t, n) { return t.length > n ? t.slice(0, n - 1) + "…" : t; }

  function formulaSection(run) {
    var F = run.formulas, box = h("div");
    if (!F) {
      append(box, h("p", { "class": "small muted", text: "No formula log for this run, so the formulas over the generations are not known. Runs record them since main.py writes <prefix>_formulas.jsonl next to the metrics CSV (metrics on): train again to see them here." }));
      return box;
    }
    if (!F.changes.length) { append(box, h("p", { "class": "small muted", text: "No generation recorded yet." })); return box; }
    var c = run.columns, g = c.generation || [];
    var spans = worldSpans(run);
    var textOf = {}, sinceOf = {}, changed = [], prev = null, worldAt = {};
    F.changes.forEach(function (ch) {
      textOf[ch.id] = ch.text;
      if (ch.id !== prev) { changed.push(ch.generation); sinceOf[ch.generation] = ch.generation; }
      prev = ch.id;
    });
    var per = F.per_generation, since = null, idAt = {}, sizeAt = {};
    per.forEach(function (p, i) {
      if (i === 0 || p.id !== per[i - 1].id) since = p.generation;
      idAt[p.generation] = p.id; sizeAt[p.generation] = p.size; sinceOf[p.generation] = since;
    });
    F.world_changes.forEach(function (w) { worldAt[w.generation] = w; });

    append(box, h("p", { "class": "small muted" },
      F.distinct + " different formulas were the best at some generation. Each gets an id F1, F2, … in order of first appearance; a formula that comes back keeps its id. ",
      "The size is the number of nodes of the tree. Hover a chart for the formula; the crosshair follows on every chart of this page."),
      (F.settings && F.settings.worlds_per_eval > 1) ? h("p", { "class": "small muted", text: "This run evaluated " + F.settings.worlds_per_eval + " worlds per generation: the C, R, E below are measured on the first of them." }) : null,
      F.complete === false ? callout("", null, "The log has no end line: the run is still going, or it stopped early. It shows the generations written so far.") : null);
    var grid = h("div", { "class": "grid-2" }), sizeBox = h("div"), wcBox = h("div"), wcTools = h("div", { "class": "toolbar" });
    var metricSel = h("select", { "aria-label": "Metric of the world-change chart" }, METRICS.map(function (m, i) { return h("option", { value: i, text: m.label }); }));
    append(wcTools, h("label", { "class": "field-label", text: "World changes, metric" }), metricSel);
    append(grid, sizeBox, h("div", null, wcTools, wcBox));
    append(box, grid);

    function noteAt(x) {
      var id = idAt[x];
      if (!id) return null;
      var lines = [id + " · size " + sizeAt[x] + " · best since generation " + sinceOf[x]];
      if (worldAt[x]) lines[0] += " · held when world " + worldAt[x].world + " ended";
      lines.push(shortText(textOf[id], 220));
      return lines;
    }
    setTimeout(function () {
      window.Charts.line(sizeBox, { title: "Best formula over the generations", sync: "generation",
        subtitle: "Size of the best formula, in nodes of its tree. A dot where a new formula takes over, when there are few enough to tell apart.",
        xLabel: "generation", xName: "Generation", yLabel: "nodes", yMin: 0, yFmt: function (v) { return fmt(v, 0); }, spans: spans, spanName: "world",
        note: noteAt, series: [{ name: "Size of the best formula", slot: 1, dots: changed,                    // the chart leaves them out when there are too many in view
          points: per.filter(function (p) { return p.size != null; }).map(function (p) { return [p.generation, p.size]; }) }] });
      drawChanges();
    }, 0);

    function drawChanges() {
      var m = METRICS[+metricSel.value], W = F.world_changes;
      clear(wcBox);
      if (!W.length) { append(wcBox, h("div", { "class": "chart-empty", text: "No world change yet: the run is still on its first world." })); return; }
      var el = h("div"); append(wcBox, el);
      window.Charts.line(el, { title: m.label + " of the formula held at each world change", sync: "generation", better: m.better, pointName: "world change",
        subtitle: "One pair of dots per world change: the formula on the world it leaves, and on the next one before the population adapts.",
        xLabel: "generation", xName: "Generation", yLabel: m.unit, yFmt: m.f, yMin: m.short === "C" ? 0 : null,
        xMin: g.length ? g[0] : null, xMax: g.length ? g[g.length - 1] : null,
        note: function (x) { var w = worldAt[x]; return w ? [w.id + " · world " + w.world + " → " + (w.world + 1), shortText(w.text, 220)] : null; },
        series: [
          { name: "On the world it was trained on", slot: 1, line: false, points: W.map(function (w) { return [w.generation, w.before[m.short]]; }) },
          { name: "On the next world", slot: 2, line: false, points: W.map(function (w) { return [w.generation, w.after[m.short]]; }) }] });
    }
    metricSel.addEventListener("change", drawChanges);

    if (F.world_changes.length) {
      var tbody = h("tbody"), shown = F.world_changes.slice(-200);
      shown.forEach(function (w) {
        append(tbody, h("tr", null, h("td", { "class": "num", text: w.world + " → " + (w.world + 1) }), h("td", { "class": "num", text: w.generation }),
          h("td", { "class": "mono", text: w.id }), h("td", { "class": "num", text: w.size }),
          METRICS.map(function (m) { return h("td", { "class": "num", text: m.f(w.before[m.short]) + " → " + m.f(w.after[m.short]) }); }),
          h("td", { "class": "mono small formula-cell", title: w.text, text: shortText(w.text, 90) })));
      });
      append(box, h("details", { "class": "panel" }, h("summary", { text: "The formula at each world change (" + F.world_changes.length + ")" }),
        h("p", { "class": "small muted", text: "Before → after: on the world it leaves, then on the next world, before the population adapts. A gap mixes two effects. The formula was picked as the best on the world it leaves, by the fitness, so on another world it is expected to do worse on that fitness (selection bias, the winner's curse: our reasoning, not a measured effect); C, R and E need not each move that way. And the next world may simply be easier or harder. R and E are over the jobs scheduled, so read them with C. One run, one seed: a description, not a conclusion." + (F.world_changes.length > 200 ? " The last 200 are shown." : "") }),
        h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", { "class": "num", text: "World" }), h("th", { "class": "num", text: "Generation" }),
          h("th", { text: "Formula" }), h("th", { "class": "num", text: "Size" }), METRICS.map(function (m) { return h("th", { "class": "num", text: m.short }); }), h("th", { text: "Text" }))), tbody))));
    }
    return box;
  }

  // How a scored world relates to the training (formula_test.py world_plan).
  function relationLabel(r) {
    return { trained: "trained on", same_run: "same run, not trained on", other_run: "held-out run", other_source: "another data source" }[r] || r;
  }

  // The form that starts formula_test.py for one run, and its earlier results.
  function formulaTestPanel(run) {
    var box = h("div", { "class": "panel" });
    append(box, h("h4", { text: "Test formulas on worlds" }),
      h("p", { "class": "small muted", text: "Runs the decoder with each formula on other worlds and reports C, R and E, with the decoder settings of this run. Unseen worlds are world files the run never trained on, taken from simulation runs it never touched when the data has some (generated data), otherwise neighbouring windows of the same simulation (correlated with training). Visited worlds are rebuilt with the very seeds of the run. Test a run once it has finished." }));
    if (!run.formulas) { append(box, h("p", { "class": "small muted", text: "Needs the formula log of the run (see above)." })); return box; }
    var which = h("select", null, [["champions", "the formula at each world change, and the last one"], ["all", "every formula that was the best"], ["last", "the last best formula"], ["none", "none of the run's formulas"]].map(function (o) { return h("option", { value: o[0], text: o[1] }); }));
    var worlds = h("select", null, [["unseen", "unseen worlds"], ["visited", "the worlds the run trained on"], ["chosen", "world files by index"]].map(function (o) { return h("option", { value: o[0], text: o[1] }); }));
    var indices = h("input", { type: "text", "class": "mono", placeholder: "e.g. 20-39 or 3,5,8", hidden: true, "aria-label": "World file indices" });
    var count = h("input", { type: "number", min: 1, value: 20, style: "width:6em", "aria-label": "How many unseen worlds" });
    var baselines = h("input", { type: "checkbox" });
    // Another data source (formula_test.py --target-worlds-dir): only the fixed
    // sources other than the run's own.
    var target = h("select", { "aria-label": "Data source of the worlds" }, [["", "the run's own data (" + dataLabel(run.data) + ")"]].concat(
      Object.keys(SOURCE_WORLDS).filter(function (k) { return k !== run.data; }).map(function (k) { return [k, "another source: " + dataLabel(k)]; })
    ).map(function (o) { return h("option", { value: o[0], text: o[1] }); }));
    var typed = h("textarea", { rows: 3, "class": "mono", placeholder: "Own formulas, one per line, e.g.  (-job.arrivalTime)  or  MAX(sat.remainingEnergy, 0.5) /? job.executionTime", style: "width:100%" });
    var cmd = h("div", { "class": "cmd", text: "…" }), msg = h("div");
    var start = h("button", { "class": "btn btn-primary", type: "button" }, icon("play"), "Start the test");
    function body() {
      return { kind: "formula_test", run: run.name, which: which.value, baselines: baselines.checked || !!target.value,
        worlds: worlds.value === "chosen" ? indices.value.trim() : worlds.value, count: +count.value || 20,
        target: target.value || null,
        formulas: typed.value.split("\n").map(function (s) { return s.trim(); }).filter(Boolean) };
    }
    function preview() {
      // On another source "visited" means nothing and the hand-written rules are the reference.
      var visited = worlds.querySelector('option[value="visited"]');
      visited.disabled = !!target.value;
      if (target.value && worlds.value === "visited") worlds.value = "unseen";
      baselines.disabled = !!target.value; if (target.value) baselines.checked = true;
      indices.hidden = worlds.value !== "chosen"; count.disabled = worlds.value !== "unseen";
      api.post("preview", body()).then(function (p) { cmd.textContent = "$ " + p.command; clear(msg); start.disabled = false; })
        .catch(function (e) { cmd.textContent = "…"; clear(msg); append(msg, callout("warn", null, e.message)); start.disabled = true; });
    }
    [which, target, worlds, indices, count, baselines, typed].forEach(function (e) { e.addEventListener("input", preview); e.addEventListener("change", preview); });
    start.addEventListener("click", function () {
      api.post("jobs", body()).then(function (j) { go("#/job/" + j.id); }).catch(function (e) { toast(e.message, true); });
    });
    append(box, h("div", { "class": "form-rows" },
      h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Formulas of the run" }), which),
      h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Data" }), target,
        h("span", { "class": "small muted", text: "another source keeps every setting of the run and scores the hand-written rules on the same worlds as the reference" })),
      h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Worlds" }), worlds, indices, h("span", { "class": "small muted", text: "how many" }), count),
      h("div", { "class": "row" }, h("label", { "class": "check" }, baselines, "Also the hand-written rules (FCFS, shortest job first, …)")),
      h("div", { "class": "row" }, typed)), msg, withCopy(cmd), h("div", { "class": "toolbar" }, start));
    preview();
    var tests = run.formula_tests || [];
    if (tests.length) {
      var tbody = h("tbody");
      tests.forEach(function (t) {
        append(tbody, h("tr", { onclick: function () { go("#/ftest?path=" + encodeURIComponent(t.path)); } },
          h("td", null, when(t.modified)), h("td", { "class": "num", text: t.formulas }), h("td", { "class": "num", text: t.worlds }),
          h("td", null, (t.target ? dataLabel(t.target) + ": " : "") + t.mode + (t.relations && t.relations.length ? " (" + t.relations.map(relationLabel).join(", ") + ")" : t.in_sample ? " (in-sample)" : ""))));
      });
      append(box, h("h4", { text: "Earlier tests of this run" }), h("div", { "class": "table-wrap" }, h("table", { "class": "clickable" },
        h("thead", null, h("tr", null, h("th", { text: "When" }), h("th", { "class": "num", text: "Formulas" }), h("th", { "class": "num", text: "Worlds" }), h("th", { text: "Which worlds" }))), tbody)));
    }
    return box;
  }

  // Results of one formula_test.py job.
  PAGES.ftest = function (v, r) {
    api.get("formula_tests/one?path=" + encodeURIComponent(r.params.path || "")).then(function (d) {
      var W = d.worlds, units = d.units || { R: "min", E: "Wmin" };
      var MS = [
        { short: "C", label: "Completion ratio", unit: "share of jobs", better: "higher", hint: "share of the jobs that get scheduled", f: pct },
        { short: "R", label: "Mean response time", unit: units.R, better: "lower", hint: "over the jobs scheduled: read it with C", f: function (x) { return fmt(x, 2); } },
        { short: "E", label: "Energy", unit: units.E, better: "lower", hint: "over the jobs scheduled: read it with C", f: function (x) { return fmt(x, 1); } }];
      var rel = W.relation || W.in_sample.map(function (x) { return x ? "trained" : "same_run"; });
      var relCount = function (r) { return rel.filter(function (x) { return x === r; }).length; };
      var prefix = d.run ? d.run.split("/").pop().replace(/_metrics\.csv$/, "") : "";
      append(v, pageHead("Analyse · formula test", "Formulas on " + W.indices.length + " " + W.mode + " world(s)",
        "Each formula drives the decoder on each world; the numbers are its raw metrics there. Worlds: " + W.indices.slice(0, 20).join(", ") + (W.indices.length > 20 ? ", …" : "") + ".",
        [d.run ? h("a", { "class": "btn", href: "#/run?name=" + encodeURIComponent(d.run) }, icon("chart"), "Run " + prefix) : null,
          h("a", { "class": "btn", href: "/" + d.path, download: "" }, icon("download"), "JSON")]));
      var srcKey = function (dir) { var x = String(dir || "").replace(/\\/g, "/").replace(/^\.\//, "").replace(/\/+$/, ""); for (var k in SOURCE_WORLDS) if (SOURCE_WORLDS[k] === x) return k; return x ? "folder:" + x : "unknown"; };
      if (d.cross_source) append(v, callout("warn", "Another data source",
        h("p", null, "Trained on " + (d.settings.demo ? "demo data" : dataLabel(srcKey(d.settings.worlds_dir))) + ", scored on " + dataLabel(srcKey(d.settings.target_worlds_dir)) +
          " (" + d.settings.target_worlds_dir + ") with every other setting of the run. Report these numbers apart from results on either source and never pool them. The sources differ in load (jobs per world, share rejected), so a C here mixes the formula with the source; the table against the hand-written rules on the same worlds removes what makes a world hard for every rule, not the source itself (the rules' own performance moves with the source too). Two inputs every rule may read are built from logged outcomes on both generated sources: job.executionTime (slightly marked) and sat.remainingEnergy (a marker of the satellites the logged run only failed at, and also the decoder's energy budget for every rule). Comparisons with rules that read them, and every comparison through the energy budget, are conditional on these marks. They were audited on data/realistic and on data/simulated as generated on 2026-12-12; other folders, the original log included, were not. Why this test, and what it cannot show: ",
          h("a", { href: "/docs/onboarding/app.html#cross-source", text: "the guide" }), ".")));
      if (d.same_generator) append(v, callout("warn", "Same generator", "The worlds come from the same generator as the run's data: another data set of that source, not another source."));
      // On another source the note of the TARGET source applies to these worlds.
      var noteDir = d.cross_source ? srcKey(d.settings.target_worlds_dir) : (d.settings.demo ? "demo" : srcKey(d.settings.worlds_dir));
      if (noteDir === "demo") append(v, callout("warn", "Demo data", "These numbers show that the pipeline works, nothing more."));
      else if (noteDir === "realistic") append(v, callout("", null, "Generated data: report these numbers as results on generated worlds, never mixed with results on the original log."));
      else if (noteDir === "simulated") append(v, callout("", null, SIMULATED_NOTE + " A held-out run there is new traffic over the same satellites and orbits."));
      if (relCount("trained")) append(v, callout("warn", "In-sample", relCount("trained") + " of " + rel.length + " of these worlds were used in training: on them the run's formulas were selected, so they say nothing about other worlds."));
      if (relCount("same_run")) append(v, callout("warn", "Same simulation run", relCount("same_run") + " of " + rel.length + " world(s) were not trained on but come from the simulation run the training used: neighbouring time windows, correlated with the training worlds. A weak test of how the formulas do elsewhere."));
      if (relCount("other_run")) append(v, callout("", "Held-out simulation runs", relCount("other_run") + " of " + rel.length + " world(s) come from simulation runs the training never touched (run " + W.runs.filter(function (r, i) { return rel[i] === "other_run"; }).filter(function (r, i, a) { return a.indexOf(r) === i; }).join(", ") + "). On generated data these are other runs of the same generated scenario (one generator seed), not independent data."));
      var ck = d.check;
      var ckTail = ck ? (ck.not_comparable ? "; " + ck.not_comparable + " not comparable (a logged value was not finite)" : "") + (ck.skipped ? "; " + ck.skipped + " skipped (world not in the log)" : "") : "";
      if (!ck) append(v, callout("warn", "No self-check", "This result was written before formula_test.py checked itself against the log. Run the test again to have it."));
      else if (ck.ran === false) append(v, callout("warn", "Self-check not run", "It needs the run's own worlds: " + ck.reason + ". Nothing confirms that this decoder is the one of training; the scores on these worlds are computed all the same."));
      else if (ck.checked && ck.valid !== false && ck.same === ck.checked) append(v, callout("", "Self-check against the run",
        ck.same + " of " + ck.checked + " logged measurement(s) recomputed within " + ck.tolerance + " (relative, absolute below 1) on their rebuilt world (slot 0)" + ckTail + ": the rebuilt training worlds and the decoder are those of the run. Worlds the run never saw cannot be checked this way."));
      else if (ck.checked) append(v, callout("warn", "Self-check failed: results invalid",
        ck.same + " of " + ck.checked + " logged measurement(s) agree" + ckTail + ". The worlds or the decoder differ from training, so these numbers do not describe this run's formulas."));
      else append(v, callout("warn", "Self-check compared nothing", "No logged measurement could be recomputed" + ckTail + ", so nothing confirms these worlds and this decoder are the ones of training."));
      if (d.log_complete === false) append(v, callout("warn", "Incomplete log", "The run's log has no end line: the run was still going or stopped early when this test ran."));
      (d.warnings || []).forEach(function (w) { if (w.indexOf("no end line") < 0) append(v, callout("", null, w)); });
      append(v, callout("why", "Do not pick a formula here", "Choosing the formula to report by its score on these worlds turns them into a validation set, and its score here is then optimistic. Choose it from training (for example the last champion), and keep a separate test untouched."));
      if (d.formulas.some(function (f) { return f.excluded_inputs && f.excluded_inputs.length; }))
        append(v, callout("warn", "Inputs the GP could not use", "Formulas marked ⚠ use an input the run's GP could not draw (" + (d.excluded_terminals || []).join(", ") + "): leakage inputs (outcomes of the run that produced the log), an input for a decoder option the run had off, or pruned constants. They see more than the evolved formulas did, so comparing them is not fair. \"Shortest execution first\" uses only inputs the GP could also draw, but that does not make it leakage-free: job.executionTime is itself a logged outcome (it includes queueing on the server the original run chose)."));
      append(v, callout("why", "What this can and cannot say", h("p", null, "The formulas are scored on the same worlds, so their values are paired per world. But they come from one training run and one seed: a difference here is a description, not evidence that one setting is better. For that, train several seeds and use ",
        h("a", { href: "#/experiments", text: "Experiments & statistics" }), ".")));

      var tbody = h("tbody");
      d.formulas.forEach(function (f) {
        append(tbody, h("tr", null, h("td", { "class": "mono", text: f.id }), h("td", null, f.label + (f.excluded_inputs && f.excluded_inputs.length ? " ⚠ uses " + f.excluded_inputs.join(", ") : "")), h("td", { "class": "num", text: f.size }),
          MS.map(function (m) { var s = f.summary[m.short]; return h("td", { "class": "num", title: m.short !== "C" && f.summary.none_scheduled ? "over " + s.n + " world(s); " + f.summary.none_scheduled + " with no job scheduled left out" : null, text: (s.n ? m.f(s.mean) + (s.sd != null ? " ± " + m.f(s.sd) : "") : "–") + (m.short !== "C" && f.summary.none_scheduled ? " °" : "") }); }),
          h("td", { "class": "mono small formula-cell", title: f.text, text: shortText(f.text, 90) })));
      });
      append(v, h("h2", { text: "Summary" }), h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null,
        h("th", { text: "Id" }), h("th", { text: "Which" }), h("th", { "class": "num", text: "Size" }),
        MS.map(function (m) { return h("th", { "class": "num", text: m.short + (m.short === "C" ? "" : " (" + m.unit + ")") }); }), h("th", { text: "Formula" }))), tbody)),
        h("div", { "class": "table-note", text: "Mean ± standard deviation over the worlds; for R and E, over the worlds where the formula scheduled at least one job (a ° marks a formula that scheduled nothing on some world). R and E are over the jobs each formula scheduled, so a low R with a low C is not a good result. F: a formula of the run (same id as on the run page), T: typed by hand, B: a hand-written rule." }));

      // Each formula minus each hand-written rule, world by world (formula_test.py compare_with_baselines).
      var comps = (d.comparisons || []).filter(function (c) { return c.C && c.C.n; });
      if (comps.length) {
        var cbody = h("tbody");
        var signed = function (x, f) { return x == null ? "–" : (x > 0 ? "+" : x < 0 ? "−" : "") + f(Math.abs(x)); };
        comps.forEach(function (c) {
          var b = d.formulas.filter(function (f) { return f.id === c.baseline; })[0] || {};
          append(cbody, h("tr", null, h("td", { "class": "mono", text: c.formula }), h("td", null, c.baseline + " · " + c.baseline_label + (b.excluded_inputs && b.excluded_inputs.length ? " ⚠" : "")),
            MS.map(function (m) { var s = c[m.short]; return h("td", { "class": "num", title: s.n ? "median " + signed(s.median, m.f) + " over " + s.n + " world(s)" : null,
              text: s.n ? signed(s.mean, m.f) + "  (" + s.better + "/" + s.worse + "/" + s.ties + ")" : "–" }); })));
        });
        append(v, h("h2", { text: d.cross_source ? "Against the hand-written rules, on the same worlds" : "Against the hand-written rules" }),
          h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", { text: "Formula" }), h("th", { text: "minus rule" }),
            MS.map(function (m) { return h("th", { "class": "num", text: m.short + " difference" }); }))), cbody)),
          h("div", { "class": "table-note", text: "Mean over the worlds of (formula − rule) on the same world, then the worlds where the formula did better / worse / the same (higher C, lower R and E; hover for the median, which is often 0 when a world has few jobs: with 19 jobs C moves in steps of about 0.05). R and E only over the worlds where both scheduled a job, and in each world's own time and energy units (the loader rescales per world), so their means mix units. Descriptive: the worlds are not independent (neighbouring windows of one simulation), and the formulas come from one training run. ⚠: the rule uses an input the run's GP could not draw." + (relCount("trained") ? " Some of these worlds were used in training: there the run's formulas were selected, so their differences are in-sample." : "") }));
      }

      var metricSel = h("select", { "aria-label": "Metric" }, MS.map(function (m, i) { return h("option", { value: i, text: m.label }); }));
      var stripBox = h("div");
      append(v, h("h2", { text: "World by world" }), h("div", { "class": "toolbar" }, h("label", { "class": "field-label", text: "Metric" }), metricSel), stripBox);
      function drawStrip() {
        var m = MS[+metricSel.value];
        clear(stripBox); var el = h("div"); append(stripBox, el);
        var kinds = [["run", "Formula of the run", 1], ["typed", "Typed by hand", 2], ["baseline", "Hand-written rule", 3]].filter(function (k) {
          return d.formulas.some(function (f) { return (f.origin === "baseline" || f.origin === "typed" ? f.origin : "run") === k[0]; });
        });
        window.Charts.strip(el, { title: m.label + " per formula", better: m.better, subtitle: "One dot per world; " + m.hint + ". Box: the middle half of the worlds, line: the median.",
          yLabel: m.unit, yFmt: m.f, rotate: d.formulas.length > 6, xLabel: "formula",
          legend: kinds.map(function (k) { return { name: k[1], slot: k[2] }; }),
          groups: d.formulas.map(function (f) {
            var vals = f.per_world.filter(function (w) { return w[m.short] != null; }).map(function (w) { return { y: w[m.short], note: "world " + w.world_index + (w.relation ? " · " + relationLabel(w.relation) : "") }; });
            var ys = vals.map(function (x) { return x.y; }).sort(function (a, b) { return a - b; });
            var q = function (p) { if (!ys.length) return null; var i = (ys.length - 1) * p, lo = Math.floor(i); return ys[lo] + (ys[Math.ceil(i)] - ys[lo]) * (i - lo); };
            var s = f.summary[m.short];
            return { name: f.id, slot: f.origin === "baseline" ? 3 : f.origin === "typed" ? 2 : 1, values: vals,
              stats: { n: s.n, mean: s.mean, sd: s.sd || 0, median: q(0.5), q1: q(0.25), q3: q(0.75), min: ys[0], max: ys[ys.length - 1] } };
          }) });
      }
      metricSel.addEventListener("change", drawStrip);
      drawStrip();

      if (d.schedules && d.schedules.length) {
        var fSel = h("select", { "aria-label": "Formula" }), wSel = h("select", { "aria-label": "World" }), gBox = h("div");
        var ids = []; d.schedules.forEach(function (s) { if (ids.indexOf(s.formula) < 0) ids.push(s.formula); });
        ids.forEach(function (id) { append(fSel, h("option", { value: id, text: id })); });
        var worldsWith = []; d.schedules.forEach(function (s) { if (worldsWith.indexOf(s.world_index) < 0) worldsWith.push(s.world_index); });
        worldsWith.forEach(function (w) { append(wSel, h("option", { value: w, text: "world " + w })); });
        append(v, h("h2", { text: "The schedule a formula builds" }),
          h("p", { "class": "small muted", text: "Jobs per satellite as the decoder placed them with this formula (first " + worldsWith.length + " world(s) only). A job not shown was rejected." }),
          h("div", { "class": "toolbar" }, h("label", { "class": "field-label", text: "Formula" }), fSel, h("label", { "class": "field-label", text: "World" }), wSel), gBox);
        var drawGantt = function () {
          var s = d.schedules.filter(function (x) { return x.formula === fSel.value && String(x.world_index) === wSel.value; })[0];
          clear(gBox);
          if (!s) return;
          var el = h("div"); append(gBox, el);
          window.Charts.gantt(el, { title: s.formula + " on world " + s.world_index + ": " + s.bars.length + " of " + s.jobs + " jobs scheduled", lanes: s.lanes, bars: s.bars, xLabel: "time (" + units.R + ")" });
        };
        fSel.addEventListener("change", drawGantt); wSel.addEventListener("change", drawGantt);
        drawGantt();
      }
      var prov = d.provenance || {};
      append(v, h("h2", { text: "Settings" }), h("p", { "class": "small muted mono", text: Object.keys(d.settings).map(function (k) { return k + " = " + d.settings[k]; }).join(" · ") }),
        d.provenance ? h("p", { "class": "small muted mono", text: "module build = " + prov.build_type + (prov.optimized === false ? " (unoptimised)" : "") + " · code = " + (prov.commit || "unknown") }) : null);
    }).catch(failed(v));
  };

  // ═══════════════════════════════════════════════════════════════════════
  // Training runs
  // ═══════════════════════════════════════════════════════════════════════
  var compareSel = [];
  PAGES.runs = function (v) {
    append(v, pageHead("Analyse", "Training runs", "Every metrics CSV in metrics/, from the app or from the command line. Click a run to open it; tick two or more to compare them."));
    var tools = h("div", { "class": "toolbar" }), box = h("div");
    append(v, tools, box);
    api.get("runs").then(function (runs) {
      var sources = []; runs.forEach(function (r) { if (sources.indexOf(r.data) < 0) sources.push(r.data); });
      var src = h("select", { onchange: draw }, h("option", { value: "", text: "All data" }), sources.map(function (d) { return h("option", { value: d, text: dataLabel(d) }); }));
      var q = h("input", { type: "text", placeholder: "Filter by name…", "aria-label": "Filter by name", oninput: draw });
      var cmpBtn = h("button", { "class": "btn btn-primary", type: "button", onclick: function () {
        go("#/compare?runs=" + compareSel.map(encodeURIComponent).join("|"));
      } });
      append(tools, h("div", { "class": "search" }, icon("search"), q), src, h("span", { "class": "grow" }), cmpBtn);
      function draw() {
        compareSel = compareSel.filter(function (n) { return runs.some(function (r) { return r.name === n; }); });
        cmpBtn.textContent = "Compare " + compareSel.length + " selected";
        cmpBtn.disabled = compareSel.length < 2;
        var list = runs.filter(function (r) { return (!src.value || r.data === src.value) && (!q.value || r.name.toLowerCase().indexOf(q.value.toLowerCase()) >= 0); });
        clear(box);
        if (!list.length) { append(box, runs.length ? h("div", { "class": "empty", text: "No run matches." }) : h("div", { "class": "empty" }, "No training runs yet. ", h("a", { href: "#/configure", text: "Configure a run" }), " to start one.")); return; }
        append(box, runsTable(list, function (name, on) {
          var i = compareSel.indexOf(name);
          if (on && i < 0) { if (compareSel.length >= 8) { toast("At most 8 runs at once", true); return false; } compareSel.push(name); }
          if (!on && i >= 0) compareSel.splice(i, 1);
          cmpBtn.textContent = "Compare " + compareSel.length + " selected"; cmpBtn.disabled = compareSel.length < 2;
          return true;
        }));
      }
      draw();
    }).catch(failed(box));
  };

  function runsTable(runs, onSelect) {
    var tbody = h("tbody");
    runs.forEach(function (r) {
      var s = r.summary || {};
      var check = onSelect ? h("input", { type: "checkbox", checked: compareSel.indexOf(r.name) >= 0, onclick: function (e) { e.stopPropagation(); if (onSelect(r.name, this.checked) === false) this.checked = false; } }) : null;
      append(tbody, h("tr", { onclick: function () { go("#/run?name=" + encodeURIComponent(r.name)); } },
        onSelect ? h("td", { onclick: function (e) { e.stopPropagation(); } }, check) : null,
        h("td", null, r.prefix, h("span", { "class": "sub", text: when(r.modified) + (r.seed != null ? " · seed " + r.seed : "") })),
        h("td", null, dataLabel(r.data)), h("td", null, statusPill(r.status)),
        h("td", { "class": "num", text: s.generations || 0 }), h("td", { "class": "num", text: s.worlds || "–" }),
        h("td", { "class": "num", text: pct(s.final_C) }), h("td", { "class": "num", text: fmt(s.final_R, 2) }), h("td", { "class": "num", text: fmt(s.final_E, 1) })));
    });
    return h("div", { "class": "table-wrap" }, h("table", { "class": "clickable" },
      h("thead", null, h("tr", null, onSelect ? h("th", { text: "" }) : null, h("th", { text: "Run" }), h("th", { text: "Data" }), h("th", { text: "Status" }),
        h("th", { "class": "num", text: "Generations" }), h("th", { "class": "num", text: "Worlds" }),
        h("th", { "class": "num", text: "C, last" }), h("th", { "class": "num", text: "R, last (min)" }), h("th", { "class": "num", text: "E, last (Wmin)" }))), tbody),
      h("div", { "class": "table-note", text: "C, R, E: completion ratio, mean response time and energy of the best formula at the last generation, on the world the run ended on." }));
  }

  PAGES.run = function (v, r) {
    var name = r.params.name;
    api.get("runs/one?name=" + encodeURIComponent(name)).then(function (run) {
      var s = run.summary, job = run.job, values = job ? job.info.values : null;
      var top = pageHead("Training run · " + dataLabel(run.data), run.prefix, null, [
        job ? h("a", { "class": "btn", href: "#/job/" + job.id }, icon("activity"), "Output and command") : null,
        h("a", { "class": "btn", href: "/" + run.name, download: "" }, icon("download"), "Download CSV"),
        run.png ? h("a", { "class": "btn", href: "/" + run.png, target: "_blank", text: "matplotlib PNG" }) : null]);
      append(top.firstChild, h("div", { "class": "page-meta" }, job ? statusPill(job.status) : null,
        h("span", { "class": "muted small", text: (job ? "started " + when(job.started) + " · " + duration((job.ended || Date.now() / 1000) - job.started) : "started outside the app") })));
      append(v, top);
      if (run.data === "demo") append(v, callout("warn", "Demo data", "These numbers show that the pipeline works, nothing more."));
      if (run.data === "unknown") append(v, callout("", null, "This run was started outside the app, so its settings and data are not known here. Its name may tell you."));
      append(v, h("div", { "class": "kpis" },
        kpi("Generations", String(s.generations), s.worlds + " world(s) visited"),
        METRICS.map(function (m) { return kpi(m.label, m.f(s["final_" + m.short]), "last generation · best seen " + m.f(s["best_" + m.short])); })));
      if (run.best_formula) append(v, h("div", { "class": "panel" }, h("h4", { text: "Best formula (generation " + run.best_formula.generation + ", fitness " + fmt(run.best_formula.fitness, 2) + ")" }),
        h("div", { "class": "formula", text: run.best_formula.tree }),
        h("p", { "class": "small muted", text: "Read from the output of main.py. A higher score means \"do this job on this satellite first\"; see the guide page Decoder & fitness." })));
      if (run.final) append(v, h("p", { "class": "small muted", text: "Final evaluation printed by main.py: " + pct(run.final.C) + " of jobs scheduled, mean response " + fmt(run.final.R, 1) + " min, energy " + fmt(run.final.E, 1) + " Wmin." }));
      append(v, h("h2", { text: "Evolution" }), runCharts(run, values));
      append(v, h("h2", { text: "Formulas and world changes" }), formulaSection(run), formulaTestPanel(run));
      append(v, h("h2", { text: "World by world" }),
        h("p", { "class": "small muted", text: "The metrics at the end of each world. World k is the same file for every run on the same data with the same worlds-per-evaluation, so this table is what to compare between runs (see Compare runs)." }),
        worldTable(run.worlds));
      if (values) append(v, h("h2", { text: "Settings" }), settingsTable(values, job.info.base));
    }).catch(failed(v));
  };

  function worldTable(worlds) {
    var tbody = h("tbody");
    worlds.forEach(function (w) {
      append(tbody, h("tr", null, h("td", { "class": "num", text: w.world }), h("td", { "class": "num", text: w.world_file_index }),
        h("td", { "class": "num", text: w.first + "–" + w.last }), h("td", null, w.complete ? "" : h("span", { "class": "pill muted", text: "last, not finished" })),
        METRICS.map(function (m) { return h("td", { "class": "num", text: m.f(w[m.short]) }); })));
    });
    return h("div", { "class": "table-wrap" + (worlds.length > 24 ? " table-scroll" : "") }, h("table", null, h("thead", null, h("tr", null, h("th", { "class": "num", text: "World" }), h("th", { "class": "num", text: "File" }),
      h("th", { "class": "num", text: "Generations" }), h("th", { text: "" }), METRICS.map(function (m) { return h("th", { "class": "num", text: m.short + (m.unit === "share of jobs" ? "" : " (" + m.unit + ")") }); }))), tbody));
  }

  function settingsTable(values, base) {
    var rows = S ? S.settings : [];
    var tbody = h("tbody");
    rows.forEach(function (st) {
      var v = values[st.key], d = S.defaults[st.key];
      append(tbody, h("tr", { "class": v !== d ? "hl" : "" }, h("td", null, st.label, h("span", { "class": "sub mono", text: st.flag })),
        h("td", { "class": "num mono", text: String(v) }), h("td", { "class": "num mono muted", text: String(d) })));
    });
    return h("div", null, h("p", { "class": "small muted", text: "Starting configuration: " + (base || "built-in defaults") + ". Highlighted rows differ from the built-in defaults." }),
      h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", { text: "Setting" }), h("th", { "class": "num", text: "This run" }), h("th", { "class": "num", text: "Default" }))), tbody)));
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Compare runs
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.compare = function (v, r) {
    var names = (r.params.runs || compareSel.join("|")).split("|").filter(Boolean);
    append(v, pageHead("Analyse", "Compare runs", names.length < 2 ? null : names.length + " runs, one metric at a time: over the generations, then world by world."));
    if (names.length < 2) {
      append(v, h("div", { "class": "empty" }, "Nothing to compare yet. Tick two to eight runs on ", h("a", { href: "#/runs", text: "Training runs" }), ", then press Compare."));
      return;
    }
    if (!S) loadState();
    Promise.all(names.map(function (n) { return api.get("runs/one?name=" + encodeURIComponent(n)); })).then(function (runs) {
      var sources = {}, wpes = {};
      runs.forEach(function (run) { sources[run.data] = 1; wpes[run.job ? run.job.info.values.worlds_per_eval : "?"] = 1; });
      if (Object.keys(sources).length > 1) append(v, callout("warn", "Different data", "These runs used different data (" + Object.keys(sources).map(dataLabel).join(", ") + "). Results on different data must never be compared or mixed."));
      if (Object.keys(wpes).length > 1) append(v, callout("warn", "Different worlds per evaluation", "World k is not the same file for these runs, so the world-by-world table compares different worlds."));
      append(v, callout("why", "What this comparison can and cannot say",
        h("p", null, "Each run is one seed. A difference between single runs may be luck: to call a setting better you need several seeds per setting and a test, which ",
          h("a", { href: "#/experiments", text: "Experiments & statistics" }), " does (Mann-Whitney U and A12 on held-out test worlds). The metrics here are measured on training worlds.")));
      var metricSel = h("select", null, METRICS.map(function (m, i) { return h("option", { value: i, text: m.label }); }), h("option", { value: "fit", text: "Fitness (population-relative)" }));
      var chartBox = h("div"), tableBox = h("div");
      append(v, h("div", { "class": "toolbar" }, h("label", { "class": "field-label", text: "Metric" }), metricSel), chartBox,
        h("h2", { text: "World by world" }), h("p", { "class": "small muted", text: "The value at the end of each world both runs reached. Best value per row in bold; the count says how many worlds each run won." }), tableBox,
        h("h2", { text: "Settings that differ" }), diffTable(runs));
      function draw() {
        var sel = metricSel.value, m = sel === "fit" ? null : METRICS[+sel];
        clear(chartBox); clear(tableBox);
        var c = h("div"); append(chartBox, c);
        window.Charts.line(c, { title: m ? m.label + " of the best formula" : "Best fitness", better: m ? m.better : "higher", height: 300,
          subtitle: m ? "Each run on the world it is training on at that generation. Drag across the chart to zoom in; double-click to zoom out." : "Population-relative: not comparable between runs or worlds; shown for the shape only.",
          xLabel: "generation", xName: "Generation", sync: "generation", yFmt: m ? m.f : null, yLabel: m ? m.unit : "",
          series: runs.map(function (run, i) {
            var col = run.columns, key = m ? m.key : "best_fitness";
            return { name: run.prefix, slot: i + 1, points: (col.generation || []).map(function (x, k) { return [x, col[key][k]]; }) };
          }) });
        if (!m) return;
        var maxW = Math.max.apply(null, runs.map(function (run) { return run.worlds.length; }));
        var wins = runs.map(function () { return 0; }), tbody = h("tbody");
        for (var w = 0; w < maxW; w++) {
          var vals = runs.map(function (run) { var x = run.worlds[w]; return x ? x[m.short] : null; });
          var have = vals.filter(function (x) { return x != null; });
          var best = have.length > 1 ? (m.better === "higher" ? Math.max.apply(null, have) : Math.min.apply(null, have)) : null;
          if (best != null && have.length === runs.length) vals.forEach(function (x, i) { if (x === best) wins[i]++; });
          append(tbody, h("tr", null, h("td", { "class": "num", text: w }), vals.map(function (x) {
            return h("td", { "class": "num", style: x === best && have.length === runs.length ? "font-weight:700" : "", text: x == null ? "–" : m.f(x) });
          })));
        }
        append(tableBox, h("div", { "class": "table-wrap" }, h("table", null,
          h("thead", null, h("tr", null, h("th", { "class": "num", text: "World" }), runs.map(function (run, i) {
            return h("th", { "class": "num" }, h("i", { "class": "legend-key", style: "--c:var(--series-" + (i + 1) + ");margin-right:6px" }), run.prefix);
          }))), tbody,
          h("tfoot", null, h("tr", null, h("th", { text: "Worlds won" }), wins.map(function (n) { return h("th", { "class": "num", text: n }); }))))));
      }
      metricSel.addEventListener("change", draw);
      draw();
    }).catch(failed(v));
  };

  function diffTable(runs) {
    if (!S) return h("p");
    var known = runs.filter(function (r) { return r.job; });
    if (known.length < 2) return h("p", { "class": "small muted", text: "Settings are known only for runs started from the app." });
    var tbody = h("tbody"), any = false;
    S.settings.forEach(function (st) {
      if (st.key === "metrics_prefix" || st.key === "snapshots_prefix") return;
      var vals = runs.map(function (r) { return r.job ? String(r.job.info.values[st.key]) : "?"; });
      if (vals.every(function (x) { return x === vals[0]; })) return;
      any = true;
      append(tbody, h("tr", null, h("td", { text: st.label }), vals.map(function (x) { return h("td", { "class": "num mono", text: x }); })));
    });
    if (!any) return h("p", { "class": "small muted", text: "All known settings are the same." });
    return h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", { text: "Setting" }), runs.map(function (r) { return h("th", { "class": "num", text: r.prefix }); }))), tbody));
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Experiments & statistics
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.experiments = function (v) {
    append(v, pageHead("Statistics", "Experiments & statistics", "The thesis experiments train with several seeds on worlds 0 to 19 and measure the formulas on the other worlds. Here you can read every results file and start new experiments."));
    var list = h("div"), launch = h("div");
    append(v, h("h2", { text: "Results on this machine" }), list, h("h2", { text: "Run an experiment" }), launch);
    api.get("experiments").then(function (files) {
      if (!files.length) { append(list, h("div", { "class": "empty", text: "No results yet. Run an experiment below to get the first file." })); return; }
      var tbody = h("tbody");
      files.forEach(function (f) {
        append(tbody, h("tr", { onclick: function () { go("#/experiment?path=" + encodeURIComponent(f.path)); } },
          h("td", null, f.folder, h("span", { "class": "sub mono", text: f.file })),
          h("td", null, f.kind === "study" ? "Full study (run_experiments.py)" : "Ablation (run_ablation.py)"), h("td", null, dataLabel(f.data))));
      });
      append(list, h("div", { "class": "table-wrap" }, h("table", { "class": "clickable" }, h("thead", null, h("tr", null, h("th", { text: "Results" }), h("th", { text: "Kind" }), h("th", { text: "Data" }))), tbody)));
    }).catch(failed(list));
    loadState().then(function (s) { buildLaunch(launch, s); }).catch(failed(launch));
  };

  function buildLaunch(root, s) {
    var worlds = h("select", null, s.data.filter(function (d) { return d.id !== "demo"; }).map(function (d) {
      return h("option", { value: SOURCE_WORLDS[d.id] || "data/worlds", text: d.label + " (" + (d.worlds || 0) + " worlds)", disabled: (d.worlds || 0) <= 20, selected: d.id === s.best_data });
    }));
    var kind = h("select", { onchange: show },
      h("option", { value: "baselines", text: "Hand-written baselines and the energy ceiling (a second)" }),
      h("option", { value: "ablation", text: "Compare GP options: ablation (minutes to hours)", selected: true }),
      h("option", { value: "experiments", text: "Full thesis study (hours)" }),
      h("option", { value: "report", text: "LaTeX tables and plots from a study folder" }));
    var configs = h("div", { "class": "presets" }, s.ablation_configs.map(function (n) {
      return h("label", { "class": "pill" }, h("input", { type: "checkbox", value: n, checked: n === "baseline" || n === "fixed" }), " " + n);
    }));
    var seeds = h("input", { type: "number", value: 10, min: 1, style: "width:90px" }), first = h("input", { type: "number", value: 0, min: 0, style: "width:90px" });
    var out = h("input", { type: "text", "class": "mono", placeholder: "default folder for this data", style: "max-width:380px" });
    var folder = h("input", { type: "text", "class": "mono", value: "thesis/experiments/results", style: "max-width:380px" });
    var cmd = h("div", { "class": "cmd", text: "…" }), go_ = h("button", { "class": "btn btn-primary", type: "button", onclick: startIt }, icon("play"), "Start");
    var parts = {
      worlds: h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Worlds" }), worlds),
      configs: h("div", null, h("div", { "class": "field-label", text: "Options to compare ('baseline' is the default GP: keep it, every p-value is against it)" }), configs),
      seeds: h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Seeds per option" }), seeds, h("label", { "class": "field-label", text: "First seed" }), first,
        h("span", { "class": "small muted", text: "10 or more for a test; a fresh range confirms an earlier result" })),
      out: h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Results folder" }), out),
      folder: h("div", { "class": "row" }, h("label", { "class": "field-label", text: "Study folder" }), folder)
    };
    var panel = h("div", { "class": "panel" }, h("div", { "class": "row" }, h("label", { "class": "field-label", text: "What to run" }), kind),
      h("div", { "class": "form-rows" }, parts.worlds, parts.configs, parts.seeds, parts.out, parts.folder),
      h("div", { "class": "field-label", text: "Command the app will run" }), withCopy(cmd), go_);
    append(root, panel);
    [worlds, seeds, first, out, folder].forEach(function (e) { e.addEventListener("input", preview); e.addEventListener("change", preview); });
    configs.addEventListener("change", preview);
    function body() {
      var k = kind.value, b = { kind: k };
      if (k !== "report") b.worlds_dir = worlds.value;
      if (k === "ablation" || k === "experiments") { b.seeds = +seeds.value; if (out.value.trim()) b.out = out.value.trim(); }
      if (k === "ablation") {
        b.configs = Array.prototype.filter.call(configs.querySelectorAll("input"), function (i) { return i.checked; }).map(function (i) { return i.value; });
        b.seed_start = +first.value;
      }
      if (k === "report") b.folder = folder.value.trim();
      return b;
    }
    var info = null;
    function preview() {
      api.post("preview", body()).then(function (p) {
        info = p; cmd.textContent = p.command;
        if (p.info.replaces && p.info.replaces.length) cmd.textContent += "\n\nThis REPLACES " + p.info.replaces.join(", ") + ". Pick another results folder to keep it.";
        go_.disabled = false;
      }).catch(function (e) { cmd.textContent = e.message; go_.disabled = true; });
    }
    function show() {
      var k = kind.value;
      parts.worlds.hidden = k === "report"; parts.configs.hidden = k !== "ablation";
      parts.seeds.hidden = !(k === "ablation" || k === "experiments"); first.parentNode.hidden = parts.seeds.hidden;
      parts.out.hidden = parts.seeds.hidden; parts.folder.hidden = k !== "report";
      preview();
    }
    function startIt() {
      var b = body();
      var replaces = info && info.info && info.info.replaces && info.info.replaces.length ? info.info.replaces : [];
      if (replaces.length && !confirm("This replaces " + replaces.join(", ") + ", which may hold results the thesis uses. Replace it?")) return;
      if (b.kind === "ablation") {
        var runs = b.configs.length * b.seeds;
        if (!confirm(runs + " training runs, roughly " + Math.max(1, Math.floor(runs / 6)) + " to " + Math.max(2, Math.floor(runs / 3)) + " minutes on a fast machine. Start?")) return;
      }
      if (b.kind === "experiments" && !confirm("The full study runs hundreds of trainings and can take hours. Start?")) return;
      api.post("jobs", b).then(function (job) { go("#/job/" + job.id); }).catch(function (e) { toast(e.message, true); });
    }
    show();
  }

  PAGES.experiment = function (v, r) {
    var path = r.params.path;
    api.get("experiments/summary?path=" + encodeURIComponent(path)).then(function (d) {
      var realistic = path.indexOf("realistic") >= 0, simulated = path.indexOf("simulated") >= 0;
      append(v, pageHead((d.kind === "study" ? "Full study" : "Ablation") + " · " + (realistic ? "generated data" : simulated ? "simulator runs" : "original data"), path.split("/").slice(-2).join("/"), null,
        h("a", { "class": "btn", href: "#/experiments", text: "All results" })));
      if (realistic) append(v, callout("", null, "Generated data: report these numbers as results on generated worlds, never mixed with results on the original log."));
      if (simulated) append(v, callout("", null, SIMULATED_NOTE));
      if (d.kind === "ablation") renderAblation(v, d, path); else renderStudy(v, d);
    }).catch(failed(v));
  };

  function verdictPill(row) {
    if (!row.verdict) return h("span", { "class": "pill muted", text: "reference" });
    var cls = row.verdict === "better" ? "ok" : row.verdict === "worse" ? "bad" : "muted";
    return h("span", { "class": "pill " + cls, text: row.verdict });
  }

  var ABL_METRICS = [
    { key: "C", f: pct, unit: "" }, { key: "R", f: function (x) { return fmt(x, 2); }, unit: "min" },
    { key: "E", f: function (x) { return fmt(x, 1); }, unit: "Wmin" }, { key: "size", f: function (x) { return fmt(x, 1); }, unit: "nodes" },
    { key: "diversity", f: function (x) { return fmt(x, 2); }, unit: "" }
  ];

  function renderAblation(v, d, path) {
    append(v, h("p", { "class": "lede", text: d.runs + " runs: " + d.configs.length + " options × their seeds. Each value is a formula trained on worlds 0 to 19 and measured on the held-out worlds." }),
      callout("why", "How to read the verdicts",
        h("p", null, "Every option is compared with the reference by a two-sided Mann-Whitney U test (no normality assumed) and the Vargha-Delaney effect size A12, the probability that a run of the option beats a run of the reference (0.5 = no difference; |A12 − 0.5| ≥ 0.06 small, 0.14 medium, 0.21 large). \"Better\" means p < 0.05 with at least 5 seeds per side, in the direction that is better for that metric. With many options, some p < 0.05 appear by chance: confirm a result on a fresh range of seeds.")));
    var refSel = h("select", null, d.configs.map(function (c) { return h("option", { value: c, text: c, selected: c === d.reference }); }));
    var metricSel = h("select", null, ABL_METRICS.filter(function (m) { return d.metrics[m.key]; }).map(function (m) { return h("option", { value: m.key, text: d.metrics[m.key].label }); }));
    var box = h("div");
    append(v, h("div", { "class": "toolbar" }, h("label", { "class": "field-label", text: "Reference" }), refSel, h("label", { "class": "field-label", text: "Metric" }), metricSel), box);
    function draw(summary) {
      clear(box);
      var mk = metricSel.value, M = summary.metrics[mk], spec = ABL_METRICS.filter(function (m) { return m.key === mk; })[0];
      var chart = h("div");
      append(box, chart);
      window.Charts.strip(chart, { title: M.label + " per option", better: M.better === "higher" || M.better === "lower" ? M.better : null,
        subtitle: "One dot per seed, on the held-out worlds. Box: the middle half of the seeds, line: the median.", yLabel: spec.unit, yFmt: spec.f, rotate: summary.configs.length > 5, xLabel: "option",
        legend: [{ name: "Reference", slot: 2 }, { name: "Option compared with it", slot: 1 }],
        groups: summary.configs.map(function (c) {
          return { name: c, slot: c === summary.reference ? 2 : 1, highlight: c === summary.reference, stats: M.compare[c].stats,
            values: M.groups[c].map(function (y, i) { return { y: y, note: "seed " + summary.seeds[c][i] }; }) };
        }) });
      var tbody = h("tbody");
      summary.configs.forEach(function (c) {
        var row = M.compare[c], st = row.stats;
        append(tbody, h("tr", { "class": c === summary.reference ? "hl" : "" }, h("td", { text: c }), h("td", { "class": "num", text: st.n }),
          h("td", { "class": "num", text: spec.f(st.mean) + " ± " + spec.f(st.sd) }), h("td", { "class": "num", text: spec.f(st.median) }),
          h("td", { "class": "num", text: row.p != null ? fmt(row.p, 3) : "" }), h("td", { "class": "num", text: row.a12 != null ? fmt(row.a12, 2) : "" }),
          h("td", { text: row.effect || "" }), h("td", null, verdictPill(row))));
      });
      append(box, h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null, h("th", { text: "Option" }), h("th", { "class": "num", text: "Seeds" }),
        h("th", { "class": "num", text: "Mean ± sd" }), h("th", { "class": "num", text: "Median" }), h("th", { "class": "num", text: "p" }), h("th", { "class": "num", text: "A12" }),
        h("th", { text: "Effect" }), h("th", { text: "Verdict" }))), tbody)));
      var trees = h("details", { "class": "more" }, h("summary", { text: "Evolved formulas per option" }));
      summary.configs.forEach(function (c) {
        append(trees, h("h4", { text: c, style: "margin:12px 0 4px" }), summary.trees[c].map(function (t, i) {
          return h("div", { "class": "formula", style: "margin:4px 0" }, h("span", { "class": "muted", text: "seed " + summary.seeds[c][i] + ": " }), t);
        }));
      });
      append(box, trees);
    }
    var cache = { };
    cache[d.reference] = d;
    function load() {
      var ref = refSel.value;
      if (cache[ref]) { draw(cache[ref]); return; }
      // the reference changes the tests: ask the server again
      api.get("experiments/summary?path=" + encodeURIComponent(path) + "&reference=" + encodeURIComponent(ref)).then(function (x) { cache[ref] = x; draw(x); });
    }
    refSel.addEventListener("change", load);
    metricSel.addEventListener("change", load);
    draw(d);
  }

  function renderStudy(v, d) {
    var main = (d.groups.main || [])[0];
    append(v, h("p", { "class": "lede", text: d.runs + " training runs on " + d.n_train + " training worlds, measured on " + d.n_test + " test worlds. Defaults of the sweeps (one setting changed at a time): population " + d.defaults.pop + ", depth " + d.defaults.depth + ", " + d.defaults.gens + " generations." }));
    if (main) {
      var tbody = h("tbody");
      Object.keys(d.baselines).forEach(function (b) {
        var m = d.baselines[b];
        append(tbody, h("tr", null, h("td", { text: b }), h("td", { "class": "num", text: fmt(m[0], 3) }), h("td", { "class": "num", text: fmt(m[1], 2) }), h("td", { "class": "num", text: fmt(m[2], 1) })));
      });
      var cmp = d.main_vs_random || {};
      var randRow = cmp.C ? cmp.C.random.stats : null;
      if (randRow) append(tbody, h("tr", null, h("td", { text: "Random trees (generation 0)" }), ["C", "R", "E"].map(function (k, j) {
        var st = cmp[k].random.stats; return h("td", { "class": "num", text: fmt(st.mean, [3, 2, 1][j]) + " ± " + fmt(st.sd, [3, 2, 1][j]) });
      })));
      append(tbody, h("tr", { "class": "hl" }, h("td", { text: "Evolved GP (" + main.seeds + " seeds)" }), ["C", "R", "E"].map(function (k, j) {
        return h("td", { "class": "num", text: fmt(main[k].mean, [3, 2, 1][j]) + " ± " + fmt(main[k].sd, [3, 2, 1][j]) });
      })));
      append(v, h("h2", { text: "Main comparison (test worlds)" }), h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null,
        h("th", { text: "Method" }), h("th", { "class": "num", text: "Completion C" }), h("th", { "class": "num", text: "Response R (min)" }), h("th", { "class": "num", text: "Energy E" }))), tbody)));
      if (cmp.C) append(v, h("p", { "class": "small" }, "Evolved against random trees, Mann-Whitney U and A12: ", ["C", "R", "E"].map(function (k) {
        var e = cmp[k].evolved; return h("span", null, h("b", { text: k + " " }), "p = " + fmt(e.p, 3) + ", A12 = " + fmt(e.a12, 2) + " ", verdictPill(e), "  ");
      })));
      if (main.curve) {
        append(v, h("h2", { text: "Convergence (mean ± sd over seeds)" }));
        var grid = h("div", { "class": "grid-3" }); append(v, grid);
        METRICS.forEach(function (m) {
          var c = h("div"); append(grid, c);
          window.Charts.line(c, { title: m.label, better: m.better, subtitle: "On the test worlds. Line: mean over the seeds, band: one standard deviation.", yLabel: m.unit, xLabel: "generation", xName: "Generation", sync: "generation", yFmt: m.f, height: 210,
            series: [{ name: "Evolved (mean over seeds)", slot: 1, markers: true, points: main.curve.map(function (p) { return [p.generation, p[m.short]]; }),
              band: main.curve.map(function (p) { return [p.generation, p[m.short] - p[m.short + "_sd"], p[m.short] + p[m.short + "_sd"]]; }) }] });
        });
      }
    }
    var sweeps = d.tags.filter(function (t) { return t.indexOf("sweep:") === 0; });
    if (sweeps.length) {
      append(v, h("h2", { text: "Parameter sweeps" }), h("p", { "class": "small muted", text: "One setting changed at a time, the others at their defaults. Dot: mean over seeds; line: one standard deviation." }));
      var sweepSel = h("select", null, sweeps.map(function (t) { return h("option", { value: t, text: t.slice(6) }); }));
      var mSel = h("select", null, METRICS.map(function (m) { return h("option", { value: m.short, text: m.label }); }));
      var sbox = h("div");
      append(v, h("div", { "class": "toolbar" }, h("label", { "class": "field-label", text: "Setting" }), sweepSel, h("label", { "class": "field-label", text: "Metric" }), mSel), sbox);
      var drawSweep = function () {
        clear(sbox);
        var rows = d.groups[sweepSel.value], m = METRICS.filter(function (x) { return x.short === mSel.value; })[0];
        var c = h("div"); append(sbox, c);
        window.Charts.strip(c, { title: m.label + " against " + sweepSel.value.slice(6), better: m.better, subtitle: "On the test worlds. Dot: mean over the seeds, bar: one standard deviation.", yLabel: m.unit, yFmt: m.f, xLabel: sweepSel.value.slice(6),
          groups: rows.map(function (r) { return { name: String(Array.isArray(r.value) ? "(" + r.value.join(", ") + ")" : (r.value >= 1e9 ? "∞" : r.value)), stats: r[m.short], slot: 1 }; }) });
      };
      sweepSel.addEventListener("change", drawSweep); mSel.addEventListener("change", drawSweep);
      drawSweep();
    }
    if (d.trees && d.trees.length) append(v, h("details", { "class": "more" }, h("summary", { text: "Evolved formulas of the main runs" }),
      d.trees.map(function (t) { return h("div", { "class": "formula", style: "margin:4px 0" }, h("span", { "class": "muted", text: "seed " + t.seed + " (C " + fmt(t.C, 3) + ", " + t.size + " nodes): " }), t.tree); })));
  }

  // ═══════════════════════════════════════════════════════════════════════
  // World snapshots
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.snapshots = function (v, r) {
    append(v, pageHead("Analyse", "World snapshots", "A snapshot is one world as JSON: its satellites and jobs. Train with \"Save worlds as JSON\" on to get them."));
    var box = h("div");
    append(v, box);
    api.get("snapshots").then(function (files) {
      if (!files.length) { append(box, h("div", { "class": "empty" }, "No snapshots in snapshots/ yet. Turn on \"Save worlds as JSON\" in ", h("a", { href: "#/configure", text: "Configure a run" }), " to write them.")); return; }
      var sel = h("select", { onchange: function () { go("#/snapshots?file=" + encodeURIComponent(this.value)); } },
        files.map(function (f) { var n = f.split("/").pop(); return h("option", { value: n, text: n, selected: n === r.params.file }); }));
      var file = r.params.file || files[files.length - 1].split("/").pop();
      sel.value = file;
      var body = h("div");
      append(box, h("div", { "class": "toolbar" }, h("label", { "class": "field-label", text: "Snapshot" }), sel), body);
      api.get("snapshots/" + encodeURIComponent(file)).then(function (snap) { renderSnapshot(body, snap); }).catch(failed(body));
    }).catch(failed(box));
  };

  function renderSnapshot(box, snap) {
    var sats = snap.satellites || [], jobs = snap.jobs || [], now = +snap.current_minute || 0;
    append(box, h("div", { "class": "kpis" }, kpi("Satellites", String(sats.length)), kpi("Jobs", String(jobs.length)), kpi("Snapshot time", fmt(now, 2), "minutes")));
    // the logged assignment of the original simulator (executionServerName),
    // laid out first-come first-served per satellite, like snapshot_timeline_plot.py
    var lanes = sats.map(function (s) { return String(s.name); }), free = {}, bars = [];
    lanes.forEach(function (n) { free[n] = now; });
    jobs.slice().sort(function (a, b) { return (a.arrivalTime - b.arrivalTime) || (a.id - b.id); }).forEach(function (j) {
      var n = String(j.executionServerName || "UNASSIGNED");
      if (lanes.indexOf(n) < 0) { lanes.push(n); free[n] = now; }
      var start = Math.max(+j.arrivalTime || 0, free[n], now), tr = +j.transferTime || 0, ex = +j.executionTime || 0;
      free[n] = start + tr + ex;
      bars.push({ id: j.id, lane: lanes.indexOf(n), arrival: +j.arrivalTime, start: start, transfer: tr, exec: ex, end: start + tr + ex });
    });
    var c = h("div"); append(box, c);
    window.Charts.gantt(c, { title: "Jobs per satellite, as logged by the simulator", lanes: lanes, bars: bars, xLabel: "time (unit of the log)" });
    var tbody = h("tbody");
    sats.forEach(function (s) {
      append(tbody, h("tr", null, h("td", { text: s.name }), h("td", { "class": "num", text: fmt(s.cpuCapacity) }), h("td", { "class": "num", text: fmt(s.bandwidth) }),
        h("td", { "class": "num", text: fmt(s.remainingEnergy, 1) }), h("td", { "class": "num", text: s.completedTasks }), h("td", { "class": "num", text: fmt(s.elevationAngle, 1) })));
    });
    append(box, h("h3", { text: "Satellites" }), h("div", { "class": "table-wrap" }, h("table", null, h("thead", null, h("tr", null,
      h("th", { text: "Name" }), h("th", { "class": "num", text: "CPU" }), h("th", { "class": "num", text: "Bandwidth" }), h("th", { "class": "num", text: "Energy left" }),
      h("th", { "class": "num", text: "Completed" }), h("th", { "class": "num", text: "Elevation (°)" }))), tbody)));
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Data, build & tests
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.data = function (v) {
    append(v, pageHead("Project", "Data, build & tests", "What a run needs before it can start: the compiled C++ module and worlds to train on. Each button starts a job and shows its output."));
    var body = h("div"); append(v, body);
    loadState(true).then(function (s) {
      var m = s.module;
      function run(b, ask) {
        if (ask && !confirm(ask)) return;
        api.post("jobs", b).then(function (job) { go("#/job/" + job.id); }).catch(function (e) { toast(e.message, true); });
      }
      append(body, h("h2", { text: "C++ module" }),
        h("p", null, "Python loads the compiled module ", h("code", { text: "scheduler" }), ". Now: ", h("b", { text: m.built ? m.build_type + " build" + (m.optimized ? "" : " (UNOPTIMISED, slow)") : "not built" }),
          m.error ? h("span", { "class": "muted", text: " (" + m.error + ")" }) : null, ". Rebuild after every change to bindings.cpp or include/scheduler."),
        h("p", { "class": "small muted", text: "Jobs run with " + s.python + "." }),
        h("div", { "class": "row" },
          h("button", { "class": "btn btn-primary", type: "button", text: "Build (optimised)", onclick: function () { run({ kind: "build", variant: "build" }); } }),
          h("button", { "class": "btn", type: "button", text: "Rebuild from scratch", onclick: function () { run({ kind: "build", variant: "rebuild" }, "Delete build/ and build again?"); } }),
          h("button", { "class": "btn", type: "button", text: "Debug build (gdb only)", onclick: function () { run({ kind: "build", variant: "debug" }, "A debug build is far too slow for training. Build it anyway?"); } }),
          h("button", { "class": "btn", type: "button", text: "Which module is loaded?", onclick: function () { run({ kind: "build", variant: "check" }); } })));

      append(body, h("h2", { text: "Tests" }), h("div", { "class": "row" },
        h("button", { "class": "btn btn-primary", type: "button", text: "All tests", onclick: function () { run({ kind: "tests", file: null }); } }),
        s.test_files.map(function (f) { return h("button", { "class": "btn btn-small", type: "button", text: f, onclick: function () { run({ kind: "tests", file: f }); } }); })));

      var dt = h("tbody");
      s.data.forEach(function (d) { append(dt, h("tr", null, h("td", { text: d.label }), h("td", { text: d.hint }), h("td", null, d.reason ? h("span", { "class": "pill bad", text: "missing" }) : h("span", { "class": "pill ok", text: "ready" })))); });
      append(body, h("h2", { text: "Data" }), h("div", { "class": "table-wrap" }, h("table", null, dt)));
      var rep = s.realistic_report;
      if (rep) {
        var mean = rep.mean_over_runs || {};
        append(body, h("p", { "class": "small" }, "Generated data: " + rep.runs + " runs, " + rep.worlds + " worlds, seed " + rep.seed + ", " + ((rep.orbits || {}).satellites || "?") + " satellites. Success rate " + fmt(mean.success_rate, 3) + " (published 0.757), rejections due to energy " + fmt(mean.energy_share_of_rejections, 3) + " (published 0.61)."));
      }
      append(body, h("div", { "class": "row" },
        h("button", { "class": "btn", type: "button", text: "Write the demo data", onclick: function () { run({ kind: "demo_data" }); } }),
        h("button", { "class": "btn", type: "button", text: "Split the original log into worlds", disabled: !s.has_original_log, title: s.has_original_log ? "" : "data/example.csv is not on this machine",
          onclick: function () { run({ kind: "split" }); } })));
      var srep = s.simulator_report;
      if (srep) append(body, h("p", { "class": "small" }, "Simulator runs: " + srep.runs + " runs, " + srep.worlds + " worlds, seeds " + (srep.seeds || ["?"])[0] + "–" + (srep.seeds || ["?"]).slice(-1)[0] + ", mode " + srep.mode + ", topology from " + ((srep.topology || {}).t0_utc || "?") + " (the same in every run). Success rate of the simulated system " + fmt(srep.mean_success_rate, 3) + "."));
      append(body, h("h3", { text: "Generate realistic data" }), generator(s, run));
      append(body, h("h3", { text: "Run the simulator in SIMULATOR/" }), simulator(s, run));
    }).catch(failed(body));
  };

  function generator(s, run) {
    var d = s.generator_defaults;
    var src = h("select", null,
      s.orbit_files.map(function (f) { return h("option", { value: "file:" + f.path, text: f.path + " (" + f.satellites + " satellites)", selected: /starlink\.csv$/.test(f.path) }); }),
      h("option", { value: "download", text: "Download the current Starlink orbits (celestrak.org, about 1.7 MB)" }),
      h("option", { value: "walker", text: "Idealised constellation: offline, NOT Starlink, never report its numbers" }));
    var f = {
      runs: h("input", { type: "number", value: d.runs, min: 1, style: "width:90px" }), seed: h("input", { type: "number", value: d.seed, min: 0, style: "width:110px" }),
      rate: h("input", { type: "number", value: d.rate, min: 0.1, step: 0.5, style: "width:90px" }), energy_budget: h("input", { type: "number", value: d.energy_budget, min: 1, step: 1000, style: "width:120px" }),
      policy: h("select", null, h("option", { value: "OrbitAware", text: "OrbitAware: also finish before the satellite sets" }), h("option", { value: "DTS", text: "DTS: deadline and energy only" })),
      energy_cpu_hz: h("input", { type: "text", "class": "mono", value: d.energy_cpu_hz, style: "width:130px" }), output_dir: h("input", { type: "text", "class": "mono", value: d.output_dir, style: "max-width:260px" })
    };
    var cmd = h("div", { "class": "cmd", text: "…" }), btn = h("button", { "class": "btn btn-primary", type: "button" }, icon("play"), "Generate");
    function body() {
      var sv = src.value, b = { kind: "generate", source: sv.indexOf("file:") === 0 ? "file" : sv, options: {} };
      if (b.source === "file") b.orbit_file = sv.slice(5);
      ["runs", "seed"].forEach(function (k) { b.options[k] = parseInt(f[k].value, 10); });
      ["rate", "energy_budget"].forEach(function (k) { b.options[k] = parseFloat(f[k].value); });
      b.options.policy = f.policy.value; b.options.energy_cpu_hz = f.energy_cpu_hz.value.trim(); b.options.output_dir = f.output_dir.value.trim();
      return b;
    }
    function preview() { api.post("preview", body()).then(function (p) { cmd.textContent = p.command; btn.disabled = false; }).catch(function (e) { cmd.textContent = e.message; btn.disabled = true; }); }
    btn.addEventListener("click", function () {
      var b = body(), replacing = b.options.output_dir === "data/realistic" && s.data.some(function (x) { return x.id === "realistic" && x.worlds; });
      run(b, replacing ? "This replaces the generated data in data/realistic. Continue?" : null);
    });
    var lab = function (t, e, hint) { return h("div", { "class": "row", style: "margin:8px 0" }, h("label", { "class": "field-label", style: "min-width:200px", text: t }), e, hint ? h("span", { "class": "small muted", text: hint }) : null); };
    var panel = h("div", { "class": "panel" },
      h("p", { "class": "small muted", text: "A re-run of the published simulation model on real Starlink orbits, for work without the original log. It is generated data: say so with every result." }),
      lab("Orbits", src), lab("Independent runs", f.runs, "300 simulated seconds and 30 worlds each"), lab("Random seed", f.seed, "same file, settings and seed give the same data"),
      lab("Requests per second", f.rate, "the thesis studies 2 to 10; the original log matches 10"), lab("Battery per satellite (J)", f.energy_budget, "the thesis uses 80000 to 120000"),
      lab("Scheduler of the simulated system", f.policy), lab("Energy CPU frequency", f.energy_cpu_hz, "calibrate, draw, or hertz (e.g. 4.5e9)"), lab("Output folder", f.output_dir),
      s.has_sgp4 ? null : callout("warn", null, "The generator needs the 'sgp4' package: pip install sgp4 (in the Python the app runs with)."),
      h("div", { "class": "field-label", style: "margin-top:14px", text: "Command the app will run" }), withCopy(cmd), btn);
    [src].concat(Object.keys(f).map(function (k) { return f[k]; })).forEach(function (e) { e.addEventListener("input", preview); e.addEventListener("change", preview); });
    preview();
    return panel;
  }

  function simulator(s, run) {
    var d = s.simulator_defaults;
    var num = function (v, min, step, w, ph) { return h("input", { type: "number", value: v == null ? "" : v, min: min, step: step, placeholder: ph || "", style: "width:" + w + "px" }); };
    var f = {
      runs: num(d.runs, 1, 1, 90), seed: num(d.seed, 0, 1, 110),
      duration: num(d.duration, 10, 10, 110, "300"), arrival_mean: num(d.arrival_mean, 0.001, 0.05, 110, "0.5"),
      energy_budget: num(d.energy_budget, 1, 1000, 120, "100000"),
      mode: h("select", null, h("option", { value: "", text: "From SIMULATOR/config.json5 (OrbitAware)" }), s.simulator_modes.map(function (m) { return h("option", { value: m, text: m }); })),
      sets: h("input", { type: "text", "class": "mono", value: (d.sets || []).join(" "), placeholder: "KEY=VALUE KEY=VALUE, e.g. C_sen.max=5e9", style: "max-width:360px" }),
      output_dir: h("input", { type: "text", "class": "mono", value: d.output_dir, style: "max-width:260px" })
    };
    var cmd = h("div", { "class": "cmd", text: "…" }), btn = h("button", { "class": "btn btn-primary", type: "button" }, icon("play"), "Run the simulator");
    function body() {
      var b = { kind: "simulate", options: {} };
      ["runs", "seed"].forEach(function (k) { b.options[k] = parseInt(f[k].value, 10); });
      ["duration", "arrival_mean", "energy_budget"].forEach(function (k) { var t = f[k].value.trim(); b.options[k] = t === "" ? null : parseFloat(t); });
      b.options.mode = f.mode.value || null;
      b.options.sets = f.sets.value.trim() ? f.sets.value.trim().split(/\s+/) : [];
      b.options.output_dir = f.output_dir.value.trim();
      return b;
    }
    var ready = !s.simulator_problem && !(s.simulator_missing_packages || []).length, seq = 0;
    // Only the answer to the latest request is shown: quick edits send several.
    function preview() { var my = ++seq; api.post("preview", body()).then(function (p) { if (my !== seq) return; cmd.textContent = p.command; btn.disabled = false; }).catch(function (e) { if (my !== seq) return; cmd.textContent = e.message; btn.disabled = true; }); }
    btn.addEventListener("click", function () {
      var b = body(), replacing = b.options.output_dir === "data/simulated" && s.data.some(function (x) { return x.id === "simulated" && x.worlds; });
      run(b, replacing ? "This replaces the simulator data in data/simulated. Continue?" : null);
    });
    var lab = function (t, e, hint) { return h("div", { "class": "row", style: "margin:8px 0" }, h("label", { "class": "field-label", style: "min-width:200px", text: t }), e, hint ? h("span", { "class": "small muted", text: hint }) : null); };
    var missing = s.simulator_missing_packages || [];
    var panel = h("div", { "class": "panel" },
      h("p", { "class": "small muted" }, "New runs of the simulator code in SIMULATOR/, with any seed and settings (about 20 s per run). All runs replay one saved topology, so they differ only in what the seed draws. Its provenance is not verified: see ", h("a", { href: "#/guide/simulated-data.html", text: "Simulator data" }), ". A data source of its own: never pool it with other data."),
      lab("Independent runs", f.runs, "run K uses seed + K; 30 worlds per 300 s run"), lab("Random seed", f.seed, "same seed and settings give the same log"),
      lab("Seconds per run", f.duration, "empty: the configuration's (300); a multiple of 10, at most 328"),
      lab("Mean seconds between requests", f.arrival_mean, "empty: the configuration's (0.5 = 2 per second); 0.1 = 10 per second"),
      lab("Battery per satellite (J)", f.energy_budget, "empty: the configuration's (100000)"),
      lab("Scheduler of the simulated system", f.mode), lab("Other settings", f.sets, "any setting of SIMULATOR/config.json5"), lab("Output folder", f.output_dir),
      s.simulator_problem ? callout("warn", null, s.simulator_problem) : null,
      missing.length ? callout("warn", null, "The simulator needs these packages: pip install " + missing.join(" ") + " (in the Python the app runs with).") : null,
      h("div", { "class": "field-label", style: "margin-top:14px", text: "Command the app will run" }), withCopy(cmd), btn);
    Object.keys(f).forEach(function (k) { f[k].addEventListener("input", preview); f[k].addEventListener("change", preview); });
    if (ready) preview(); else { cmd.textContent = s.simulator_problem || "Install the packages first."; btn.disabled = true; }
    return panel;
  }

  // ═══════════════════════════════════════════════════════════════════════
  // Onboarding guide, in a frame so its own navigation keeps working
  // ═══════════════════════════════════════════════════════════════════════
  PAGES.guide = function (v, r) {
    var page = r.rest || "index.html";
    if (!/^[A-Za-z0-9_.\-]+\.html(#[\w\-]+)?$/.test(page)) page = "index.html";
    v.classList.add("guide-mode");
    var frame = h("iframe", { "class": "guide-frame", src: "/docs/onboarding/" + page, title: "Onboarding guide" });
    frame.addEventListener("load", function () {
      try {
        var p = frame.contentWindow.location.pathname.split("/").pop() + (frame.contentWindow.location.hash || "");
        var t = document.documentElement.getAttribute("data-theme");
        if (t) frame.contentDocument.documentElement.setAttribute("data-theme", t);
        if (p && "#/guide/" + p !== location.hash) history.replaceState(null, "", "#/guide/" + p);
      } catch (e) { /* not same-origin: leave it */ }
    });
    append(v, frame);
  };

  // ═══════════════════════════════════════════════════════════════════════
  initTheme();
  window.addEventListener("hashchange", route);
  loadState().catch(function () { /* shown on the pages */ }).then(route);
  pollJobs();
  setInterval(pollJobs, 4000);
})();

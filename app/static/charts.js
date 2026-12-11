/* GP scheduler app: small SVG charts, no library.
 *
 *   Charts.line(el, {series, refs, refStyle, xLabel, yLabel, yFmt, ...})   lines over generations
 *   Charts.strip(el, {groups, yLabel, yFmt, ...})                 one column of dots per group
 *   Charts.gantt(el, {lanes, bars, xLabel})                        satellite timeline
 *
 * Conventions (see the dataviz rules in docs/onboarding/app.html): one y axis
 * per chart, 2px lines, >= 8px markers with a surface ring, hairline grid,
 * dashed reference lines in the secondary text colour, a crosshair tooltip,
 * a legend for two or more series, and a "Table" button under every chart.
 * Series colours are fixed slots (--series-1 ... --series-8) assigned by the
 * caller in a stable order, never by rank.
 */
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";

  function svgEl(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function htmlEl(tag, cls, text, parent) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }

  function fmt(v, digits) {
    if (v == null || !isFinite(v)) return "–";
    var a = Math.abs(v);
    if (digits == null) digits = a >= 1000 ? 0 : a >= 100 ? 1 : a >= 1 ? 2 : 3;
    return v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  }

  // Round tick values: 1, 2, 2.5 or 5 times a power of ten.
  function ticks(lo, hi, count) {
    if (!(hi > lo)) { hi = lo + 1; lo = lo - 1; }
    var raw = (hi - lo) / Math.max(1, count), mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var step = [1, 2, 2.5, 5, 10].map(function (m) { return m * mag; })
      .filter(function (s) { return s >= raw; })[0];
    var out = [], start = Math.ceil(lo / step - 1e-9) * step;
    for (var v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
    return { values: out, step: step };
  }

  function niceDomain(lo, hi, count) {
    if (!(hi > lo)) { var pad = Math.abs(lo) * 0.1 || 1; lo -= pad; hi += pad; }
    var t = ticks(lo, hi, count);
    return [Math.floor(lo / t.step + 1e-9) * t.step, Math.ceil(hi / t.step - 1e-9) * t.step];
  }

  function observe(el, draw) {
    var last = 0;
    function run() {
      var w = el.clientWidth;
      if (w && Math.abs(w - last) > 4) { last = w; draw(w); }
    }
    if (window.ResizeObserver) new ResizeObserver(run).observe(el);
    else window.addEventListener("resize", run);
    run();
    if (!last) setTimeout(function () { last = 0; run(); }, 50);
  }

  function legend(parent, items) {
    if (items.length < 2) return;
    var box = htmlEl("div", "chart-legend", null, parent);
    items.forEach(function (it) {
      var row = htmlEl("span", "legend-item", null, box);
      var key = htmlEl("i", "legend-key" + (it.dashed ? " dashed" : "") + (it.kind === "dot" ? " dot" : ""), null, row);
      key.style.setProperty("--c", "var(--series-" + it.slot + ")");
      htmlEl("span", null, it.name, row);
    });
  }

  function tableToggle(parent, columns, rows) {
    var bar = htmlEl("div", "chart-tools", null, parent);
    var btn = htmlEl("button", "btn btn-small", "Table", bar);
    btn.type = "button";
    var wrap = null;
    btn.addEventListener("click", function () {
      if (wrap) { wrap.remove(); wrap = null; btn.textContent = "Table"; return; }
      wrap = htmlEl("div", "table-wrap chart-table", null, parent);
      var t = htmlEl("table", null, null, wrap), tr = htmlEl("tr", null, null, htmlEl("thead", null, null, t));
      columns.forEach(function (c) { htmlEl("th", c.num ? "num" : "", c.name, tr); });
      var body = htmlEl("tbody", null, null, t);
      rows.forEach(function (r) {
        var row = htmlEl("tr", null, null, body);
        r.forEach(function (v, i) { htmlEl("td", columns[i].num ? "num" : "", v, row); });
      });
      btn.textContent = "Hide table";
    });
    return bar;
  }

  // ── Line chart ────────────────────────────────────────────────────────────
  function line(el, o) {
    el.innerHTML = "";
    el.classList.add("chart");
    if (o.title) htmlEl("div", "chart-title", o.title, el);
    if (o.subtitle) htmlEl("div", "chart-sub", o.subtitle, el);
    legend(el, o.series.map(function (s) { return { name: s.name, slot: s.slot, dashed: s.dashed }; }));
    var host = htmlEl("div", "chart-plot", null, el);
    var tip = htmlEl("div", "chart-tip", null, host);
    tip.hidden = true;
    var yFmt = o.yFmt || function (v) { return fmt(v); };
    var xFmt = o.xFmt || function (v) { return fmt(v, 0); };
    var height = o.height || 220;

    var xs = [], ylo = Infinity, yhi = -Infinity, xlo = Infinity, xhi = -Infinity;
    o.series.forEach(function (s) {
      s.points.forEach(function (p) {
        if (p[1] == null || !isFinite(p[1])) return;
        xlo = Math.min(xlo, p[0]); xhi = Math.max(xhi, p[0]);
        ylo = Math.min(ylo, p[1]); yhi = Math.max(yhi, p[1]);
      });
      (s.band || []).forEach(function (b) {
        if (b[1] == null || b[2] == null) return;
        ylo = Math.min(ylo, b[1]); yhi = Math.max(yhi, b[2]);
      });
    });
    if (!isFinite(xlo)) { htmlEl("div", "chart-empty", o.empty || "No data yet.", host); return; }
    if (o.yMin != null) ylo = Math.min(ylo, o.yMin);
    if (o.yMax != null) yhi = Math.max(yhi, o.yMax);
    var yd = niceDomain(ylo, yhi, 4);
    if (o.yMin != null && o.yClamp) yd[0] = o.yMin;
    if (o.yMax != null && o.yClamp) yd[1] = o.yMax;
    var xd = xhi > xlo ? [xlo, xhi] : [xlo - 1, xhi + 1];
    o.series.forEach(function (s) { s.points.forEach(function (p) { if (xs.indexOf(p[0]) < 0) xs.push(p[0]); }); });
    xs.sort(function (a, b) { return a - b; });

    observe(host, function (width) {
      Array.prototype.slice.call(host.querySelectorAll("svg")).forEach(function (n) { n.remove(); });
      var m = { l: 56, r: 16, t: 10, b: 34 };
      var W = width, H = height, pw = W - m.l - m.r, ph = H - m.t - m.b;
      var X = function (v) { return m.l + (v - xd[0]) / (xd[1] - xd[0]) * pw; };
      var Y = function (v) { return m.t + (1 - (v - yd[0]) / (yd[1] - yd[0])) * ph; };
      var svg = svgEl("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "img",
        "aria-label": (o.title || "chart") + ": " + o.series.map(function (s) { return s.name; }).join(", ") });
      host.insertBefore(svg, tip);

      ticks(yd[0], yd[1], 4).values.forEach(function (v) {
        svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), "class": "grid" }, svg);
        svgEl("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end", "class": "tick" }, svg).textContent = yFmt(v);
      });
      ticks(xd[0], xd[1], Math.max(2, Math.floor(pw / 90))).values.forEach(function (v) {
        if (v < xd[0] || v > xd[1]) return;
        svgEl("text", { x: X(v), y: H - m.b + 18, "text-anchor": "middle", "class": "tick" }, svg).textContent = xFmt(v);
      });
      svgEl("line", { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, "class": "axis" }, svg);
      if (o.xLabel) svgEl("text", { x: W - m.r, y: H - 4, "text-anchor": "end", "class": "axis-label" }, svg).textContent = o.xLabel;

      (o.refs || []).forEach(function (r) {
        // refStyle "ticks": many vertical references would hide the data, so
        // each becomes a short mark on the x axis instead of a full line
        if (r.x != null && o.refStyle === "ticks") svgEl("line", { x1: X(r.x), x2: X(r.x), y1: H - m.b - 7, y2: H - m.b, "class": "ref-tick" }, svg);
        else if (r.x != null) svgEl("line", { x1: X(r.x), x2: X(r.x), y1: m.t, y2: H - m.b, "class": "ref" }, svg);
        if (r.y != null) {
          svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(r.y), y2: Y(r.y), "class": "ref" }, svg);
          svgEl("text", { x: W - m.r, y: Y(r.y) - 4, "text-anchor": "end", "class": "ref-label" }, svg)
            .textContent = r.label + " " + yFmt(r.y);
        }
      });

      o.series.forEach(function (s) {
        var c = "var(--series-" + s.slot + ")";
        if (s.band && s.band.length) {
          var top = s.band.map(function (b) { return X(b[0]) + "," + Y(b[2]); });
          var bot = s.band.slice().reverse().map(function (b) { return X(b[0]) + "," + Y(b[1]); });
          svgEl("polygon", { points: top.concat(bot).join(" "), fill: c, "class": "band" }, svg);
        }
        var d = "", pen = false;
        s.points.forEach(function (p) {
          if (p[1] == null || !isFinite(p[1])) { pen = false; return; }
          d += (pen ? "L" : "M") + X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1);
          pen = true;
        });
        svgEl("path", { d: d, stroke: c, "class": "series" + (s.dashed ? " dashed" : "") }, svg);
        if (s.points.length === 1 || s.markers) s.points.forEach(function (p) {
          svgEl("circle", { cx: X(p[0]), cy: Y(p[1]), r: 4, fill: c, "class": "dot" }, svg);
        });
      });

      // Hover: a crosshair at the nearest generation and every series' value.
      var cross = svgEl("line", { y1: m.t, y2: H - m.b, "class": "crosshair", visibility: "hidden" }, svg);
      var marks = o.series.map(function (s) {
        return svgEl("circle", { r: 4, fill: "var(--series-" + s.slot + ")", "class": "dot", visibility: "hidden" }, svg);
      });
      var hit = svgEl("rect", { x: m.l, y: m.t, width: pw, height: ph, fill: "transparent" }, svg);
      function hide() { cross.setAttribute("visibility", "hidden"); marks.forEach(function (k) { k.setAttribute("visibility", "hidden"); }); tip.hidden = true; }
      hit.addEventListener("mouseleave", hide);
      hit.addEventListener("mousemove", function (ev) {
        var box = svg.getBoundingClientRect(), px = ev.clientX - box.left;
        var gx = xd[0] + (px - m.l) / pw * (xd[1] - xd[0]), best = xs[0];
        xs.forEach(function (x) { if (Math.abs(x - gx) < Math.abs(best - gx)) best = x; });
        cross.setAttribute("x1", X(best)); cross.setAttribute("x2", X(best)); cross.setAttribute("visibility", "visible");
        tip.innerHTML = "";
        htmlEl("div", "tip-head", (o.xName || o.xLabel || "x") + " " + xFmt(best), tip);
        o.series.forEach(function (s, i) {
          var p = s.points.filter(function (q) { return q[0] === best; })[0];
          if (!p || p[1] == null) { marks[i].setAttribute("visibility", "hidden"); return; }
          marks[i].setAttribute("cx", X(p[0])); marks[i].setAttribute("cy", Y(p[1])); marks[i].setAttribute("visibility", "visible");
          var row = htmlEl("div", "tip-row", null, tip);
          htmlEl("i", "legend-key", null, row).style.setProperty("--c", "var(--series-" + s.slot + ")");
          htmlEl("span", null, s.name, row);
          var extra = "";
          if (s.band) { var b = s.band.filter(function (q) { return q[0] === best; })[0]; if (b) extra = "  (" + yFmt(b[1]) + " to " + yFmt(b[2]) + ")"; }
          htmlEl("b", null, yFmt(p[1]) + extra, row);
        });
        (o.refs || []).forEach(function (r) { if (r.x === best && r.label) htmlEl("div", "tip-note", r.label, tip); });
        tip.hidden = false;
        var tx = X(best) + 12, tw = tip.offsetWidth;
        if (tx + tw > W) tx = X(best) - tw - 12;
        tip.style.left = Math.max(0, tx) + "px";
        tip.style.top = m.t + "px";
      });
    });

    if (o.yLabel) host.setAttribute("data-ylabel", o.yLabel);
    if (o.table !== false) {
      var cols = [{ name: o.xName || o.xLabel || "x", num: true }].concat(o.series.map(function (s) { return { name: s.name, num: true }; }));
      var rows = xs.map(function (x) {
        return [xFmt(x)].concat(o.series.map(function (s) {
          var p = s.points.filter(function (q) { return q[0] === x; })[0];
          return p ? yFmt(p[1]) : "";
        }));
      });
      tableToggle(el, cols, rows);
    }
  }

  // ── Strip chart: dots per group, with box (quartiles) and median ──────────
  function strip(el, o) {
    el.innerHTML = "";
    el.classList.add("chart");
    if (o.title) htmlEl("div", "chart-title", o.title, el);
    if (o.subtitle) htmlEl("div", "chart-sub", o.subtitle, el);
    var host = htmlEl("div", "chart-plot", null, el);
    var tip = htmlEl("div", "chart-tip", null, host);
    tip.hidden = true;
    var yFmt = o.yFmt || function (v) { return fmt(v); };
    var lo = Infinity, hi = -Infinity;
    o.groups.forEach(function (g) {
      (g.values || []).forEach(function (v) { lo = Math.min(lo, v.y); hi = Math.max(hi, v.y); });
      if (g.stats && g.stats.n) {
        lo = Math.min(lo, g.stats.mean - (g.stats.sd || 0)); hi = Math.max(hi, g.stats.mean + (g.stats.sd || 0));
      }
    });
    if (!isFinite(lo)) { htmlEl("div", "chart-empty", "No data.", host); return; }
    (o.refs || []).forEach(function (r) { lo = Math.min(lo, r.y); hi = Math.max(hi, r.y); });
    var yd = niceDomain(lo, hi, 4), height = o.height || 240;
    if (o.yLabel) host.setAttribute("data-ylabel", o.yLabel);

    observe(host, function (width) {
      Array.prototype.slice.call(host.querySelectorAll("svg")).forEach(function (n) { n.remove(); });
      var m = { l: 56, r: 12, t: 12, b: o.rotate ? 70 : 40 };
      var W = width, H = height + (o.rotate ? 30 : 0), pw = W - m.l - m.r, ph = H - m.t - m.b;
      var band = pw / o.groups.length;
      var Y = function (v) { return m.t + (1 - (v - yd[0]) / (yd[1] - yd[0])) * ph; };
      var svg = svgEl("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": o.title || "strip chart" });
      host.insertBefore(svg, tip);
      ticks(yd[0], yd[1], 4).values.forEach(function (v) {
        svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), "class": "grid" }, svg);
        svgEl("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end", "class": "tick" }, svg).textContent = yFmt(v);
      });
      svgEl("line", { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, "class": "axis" }, svg);
      (o.refs || []).forEach(function (r) {
        svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(r.y), y2: Y(r.y), "class": "ref" }, svg);
        svgEl("text", { x: W - m.r, y: Y(r.y) - 4, "text-anchor": "end", "class": "ref-label" }, svg).textContent = r.label + " " + yFmt(r.y);
      });
      function show(ev, lines) {
        tip.innerHTML = "";
        lines.forEach(function (l, i) { htmlEl("div", i ? "tip-row" : "tip-head", l, tip); });
        tip.hidden = false;
        var box = host.getBoundingClientRect(), x = ev.clientX - box.left + 12;
        if (x + tip.offsetWidth > W) x -= tip.offsetWidth + 24;
        tip.style.left = Math.max(0, x) + "px"; tip.style.top = Math.max(0, ev.clientY - box.top - 20) + "px";
      }
      o.groups.forEach(function (g, gi) {
        var cx = m.l + band * (gi + 0.5), c = "var(--series-" + (g.slot || 1) + ")";
        var label = svgEl("text", { x: cx, y: H - m.b + 18, "text-anchor": o.rotate ? "end" : "middle", "class": "tick" + (g.highlight ? " strong" : ""),
          transform: o.rotate ? "rotate(-35 " + cx + " " + (H - m.b + 14) + ")" : null }, svg);
        label.textContent = g.name;
        var s = g.stats;
        if (s && s.n && g.values && g.values.length >= 4) {
          var bw = Math.min(28, band * 0.5);
          svgEl("line", { x1: cx, x2: cx, y1: Y(s.min), y2: Y(s.max), "class": "whisker" }, svg);
          svgEl("rect", { x: cx - bw / 2, y: Y(s.q3), width: bw, height: Math.max(1, Y(s.q1) - Y(s.q3)), rx: 3, "class": "box" }, svg);
          svgEl("line", { x1: cx - bw / 2, x2: cx + bw / 2, y1: Y(s.median), y2: Y(s.median), "class": "median" }, svg);
        } else if (s && s.n && !(g.values && g.values.length)) {
          // summary only: mean and one standard deviation
          svgEl("line", { x1: cx, x2: cx, y1: Y(s.mean - s.sd), y2: Y(s.mean + s.sd), "class": "whisker" }, svg);
          var dot = svgEl("circle", { cx: cx, cy: Y(s.mean), r: 5, fill: c, "class": "dot" }, svg);
          var hitS = svgEl("circle", { cx: cx, cy: Y(s.mean), r: 12, fill: "transparent" }, svg);
          hitS.addEventListener("mousemove", function (ev) { show(ev, [g.name, "mean " + yFmt(s.mean) + " ± " + yFmt(s.sd), "n = " + s.n]); });
          hitS.addEventListener("mouseleave", function () { tip.hidden = true; });
          void dot;
        }
        (g.values || []).forEach(function (v, i) {
          // deterministic jitter so the picture does not move between renders
          var j = ((i * 0.61803398875) % 1 - 0.5) * Math.min(band * 0.45, 30);
          var dotV = svgEl("circle", { cx: cx + j, cy: Y(v.y), r: 4, fill: c, "class": "dot" }, svg);
          var hitV = svgEl("circle", { cx: cx + j, cy: Y(v.y), r: 9, fill: "transparent" }, svg);
          hitV.addEventListener("mousemove", function (ev) { show(ev, [g.name, yFmt(v.y)].concat(v.note ? [v.note] : [])); dotV.setAttribute("r", 6); });
          hitV.addEventListener("mouseleave", function () { tip.hidden = true; dotV.setAttribute("r", 4); });
        });
      });
    });
    if (o.table !== false) {
      var cols = [{ name: "Group" }, { name: "n", num: true }, { name: "mean", num: true }, { name: "sd", num: true }, { name: "median", num: true }, { name: "min", num: true }, { name: "max", num: true }];
      tableToggle(el, cols, o.groups.map(function (g) {
        var s = g.stats || {};
        return [g.name, String(s.n || 0), yFmt(s.mean), yFmt(s.sd), yFmt(s.median), yFmt(s.min), yFmt(s.max)];
      }));
    }
  }

  // ── Gantt: one lane per satellite ─────────────────────────────────────────
  function gantt(el, o) {
    el.innerHTML = "";
    el.classList.add("chart");
    if (o.title) htmlEl("div", "chart-title", o.title, el);
    legend(el, [{ name: "Transfer", slot: 2 }, { name: "Execution", slot: 1 }]);
    var host = htmlEl("div", "chart-plot", null, el);
    var tip = htmlEl("div", "chart-tip", null, host);
    tip.hidden = true;
    var lo = Infinity, hi = -Infinity;
    o.bars.forEach(function (b) { lo = Math.min(lo, b.start); hi = Math.max(hi, b.end); });
    if (!isFinite(lo)) { htmlEl("div", "chart-empty", "No jobs in this snapshot.", host); return; }
    var xd = niceDomain(lo, hi, 6), lane = 22, H = o.lanes.length * lane + 44;
    observe(host, function (width) {
      Array.prototype.slice.call(host.querySelectorAll("svg")).forEach(function (n) { n.remove(); });
      var m = { l: 130, r: 16, t: 8, b: 34 }, W = width, pw = W - m.l - m.r;
      var X = function (v) { return m.l + (v - xd[0]) / (xd[1] - xd[0]) * pw; };
      var svg = svgEl("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "timeline" });
      host.insertBefore(svg, tip);
      ticks(xd[0], xd[1], Math.max(2, Math.floor(pw / 90))).values.forEach(function (v) {
        svgEl("line", { x1: X(v), x2: X(v), y1: m.t, y2: H - m.b, "class": "grid" }, svg);
        svgEl("text", { x: X(v), y: H - m.b + 18, "text-anchor": "middle", "class": "tick" }, svg).textContent = fmt(v, 1);
      });
      svgEl("text", { x: W - m.r, y: H - 4, "text-anchor": "end", "class": "axis-label" }, svg).textContent = o.xLabel || "";
      o.lanes.forEach(function (name, i) {
        svgEl("text", { x: m.l - 8, y: m.t + i * lane + 15, "text-anchor": "end", "class": "tick" }, svg).textContent = name.length > 18 ? name.slice(0, 17) + "…" : name;
      });
      o.bars.forEach(function (b) {
        var y = m.t + b.lane * lane + 4, mid = b.start + b.transfer;
        var g = svgEl("g", {}, svg);
        svgEl("rect", { x: X(b.start), y: y, width: Math.max(1, X(mid) - X(b.start) - 1), height: lane - 8, rx: 2, fill: "var(--series-2)" }, g);
        svgEl("rect", { x: X(mid), y: y, width: Math.max(1, X(b.end) - X(mid)), height: lane - 8, rx: 2, fill: "var(--series-1)" }, g);
        g.addEventListener("mousemove", function (ev) {
          tip.innerHTML = "";
          htmlEl("div", "tip-head", "Job " + b.id + " on " + o.lanes[b.lane], tip);
          htmlEl("div", "tip-row", "arrives " + fmt(b.arrival, 2) + ", starts " + fmt(b.start, 2) + ", ends " + fmt(b.end, 2), tip);
          htmlEl("div", "tip-row", "transfer " + fmt(b.transfer, 2) + ", execution " + fmt(b.exec, 2), tip);
          tip.hidden = false;
          var box = host.getBoundingClientRect(), x = ev.clientX - box.left + 12;
          if (x + tip.offsetWidth > W) x -= tip.offsetWidth + 24;
          tip.style.left = Math.max(0, x) + "px"; tip.style.top = (ev.clientY - box.top + 12) + "px";
        });
        g.addEventListener("mouseleave", function () { tip.hidden = true; });
      });
    });
    tableToggle(el, [{ name: "Job", num: true }, { name: "Satellite" }, { name: "Arrival", num: true }, { name: "Start", num: true }, { name: "End", num: true }],
      o.bars.map(function (b) { return [String(b.id), o.lanes[b.lane], fmt(b.arrival, 2), fmt(b.start, 2), fmt(b.end, 2)]; }));
  }

  window.Charts = { line: line, strip: strip, gantt: gantt, fmt: fmt };
})();

/* GP scheduler app: small SVG charts, no library.
 *
 *   Charts.line(el, {series, spans, refs, xLabel, yLabel, yFmt, sync, note, better, ...})   lines over generations
 *   Charts.strip(el, {groups, legend, yLabel, yFmt, xLabel, better, ...})                   one column of dots per group
 *   Charts.gantt(el, {lanes, bars, xLabel})                                                 satellite timeline
 *
 * Conventions (see "Reading the charts" in docs/onboarding/app.html): one y axis
 * per chart, 2px lines, >= 8px markers with a surface ring, hairline grid, a
 * crosshair tooltip, a legend for two or more series, "higher / lower is better"
 * in the same corner of every chart (`better`), and a "Table" button under every
 * chart.  Series colours are fixed slots (--series-1 ... --series-8) assigned by
 * the caller in a stable order, never by rank.
 *
 * A line chart adapts to how much it has to show:
 *
 *   - Crowded: every series is drawn twice, the values themselves as a faint
 *     line and their centred moving average as the bold line.  A chart with
 *     spans is crowded when the spans are too narrow to draw (below), one
 *     without when it has less than 1px per point (6px for markers).  The
 *     window is about 4% of the points in view and at least five spans, cut at
 *     both ends; a note under the legend gives its length, and the tooltip
 *     gives both numbers.
 *   - Zoom: drag across the plot to look at a stretch of x; double-click, or the
 *     "Zoom out" button, goes back.  Charts with the same `sync` key zoom
 *     together.  Zoomed in far enough, the chart is no longer crowded and draws
 *     the values alone.  Charts.resetViews() forgets every zoom (the app calls it
 *     when the page changes).
 *   - `spans` ([{from, to, tag, label}], e.g. the worlds of a run) are drawn as
 *     alternate stripes with their tag on top, when they are wide enough to tell
 *     apart; otherwise they are left out, and the tooltip still names the span.
 *
 * Shared crosshair: line charts given the same `sync` key (e.g. "generation")
 * follow each other.  Moving the mouse over one draws the crosshair, at the same
 * x, on every other chart of the key that is on the page, with its markers when
 * it has a point there; only the chart under the mouse shows its tooltip.
 *
 * Line options beyond the basics: `note(x)` returns text (or a list of lines)
 * added to the tooltip at x; a series with `dots: [x, ...]` gets markers at those
 * x only; `xMin`/`xMax` widen the x range; `line: false` draws a series as markers
 * without a line; `pointName` names one point ("generation" by default, from
 * `xLabel`); `smooth: false` never draws the moving average.
 */
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";
  var UID = 0;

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
  function finite(v) { return v != null && isFinite(v); }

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

  // Centred moving average over w points (w odd).  The window is cut at both
  // ends of the series and skips missing values.
  function movingAverage(values, w) {
    var n = values.length, half = (w - 1) / 2, sum = [0], count = [0], out = [];
    for (var i = 0; i < n; i++) {
      var ok = finite(values[i]);
      sum.push(sum[i] + (ok ? values[i] : 0));
      count.push(count[i] + (ok ? 1 : 0));
    }
    for (var j = 0; j < n; j++) {
      var a = Math.max(0, j - half), b = Math.min(n, j + half + 1), c = count[b] - count[a];
      out.push(c ? (sum[b] - sum[a]) / c : null);
    }
    return out;
  }

  // Index of the value of the sorted list `xs` nearest to x.
  function nearestIndex(xs, x) {
    var lo = 0, hi = xs.length - 1;
    while (hi - lo > 1) { var mid = (lo + hi) >> 1; if (xs[mid] < x) lo = mid; else hi = mid; }
    return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi;
  }

  // Calls draw(width) when the element gets a width or changes it; returns a
  // function that draws again at the current width.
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
    return function () { if (last) draw(last); };
  }

  // ── Shared crosshair and zoom ──────────────────────────────────────────────
  // key -> [{el, peer}], peer = {show(x), hide(), redraw()} of one chart.
  // VIEW: key -> [x0, x1], the stretch of x the charts of the key are zoomed to.
  var SYNC = {}, VIEW = {};
  function syncJoin(key, el, peer) {
    var list = (SYNC[key] || []).filter(function (p) { return p.el !== el && p.el.isConnected; });
    list.push({ el: el, peer: peer });
    SYNC[key] = list;
  }
  function syncEach(key, fn) {
    if (!key || !SYNC[key]) return;
    SYNC[key] = SYNC[key].filter(function (p) { return p.el.isConnected; });
    SYNC[key].forEach(fn);
  }
  function syncSend(key, el, x) {
    syncEach(key, function (p) {
      if (p.el === el) return;
      if (x == null) p.peer.hide(); else p.peer.show(x);
    });
  }
  function resetViews() { VIEW = {}; }

  // ── Pieces every chart has ─────────────────────────────────────────────────
  function header(el, o) {
    if (o.title || o.better) {
      var head = htmlEl("div", "chart-head", null, el);
      htmlEl("div", "chart-title", o.title || "", head);
      if (o.better) htmlEl("span", "chart-better", (o.better === "higher" ? "↑ higher" : "↓ lower") + " is better", head);
    }
    if (o.subtitle) htmlEl("div", "chart-sub", o.subtitle, el);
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

  // The "Table" button under a chart.  `rows` is a list, or a function that
  // returns it: a long table is only built when somebody asks for it.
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
      (typeof rows === "function" ? rows() : rows).forEach(function (r) {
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
    header(el, o);
    legend(el, o.series.map(function (s) { return { name: s.name, slot: s.slot, dashed: s.dashed, kind: s.line === false ? "dot" : null }; }));
    var noteEl = htmlEl("div", "chart-note", null, el);
    noteEl.hidden = true;
    var host = htmlEl("div", "chart-plot", null, el);
    var tip = htmlEl("div", "chart-tip", null, host);
    tip.hidden = true;
    var yFmt = o.yFmt || function (v) { return fmt(v); };
    var xFmt = o.xFmt || function (v) { return fmt(v, 0); };
    var height = o.height || 240;
    var pointName = o.pointName || o.xLabel || "point";

    // Each series once: its x and y as lists, a lookup by x, its band.
    var S = o.series.map(function (s) {
      var d = { s: s, xs: [], ys: [], at: {}, lo: null, hi: null, bandAt: {}, avg: {} };
      s.points.forEach(function (p, i) { d.xs.push(p[0]); d.ys.push(finite(p[1]) ? p[1] : null); d.at[p[0]] = i; });
      if (s.band && s.band.length) {
        var byX = {};
        s.band.forEach(function (b) { byX[b[0]] = b; });
        d.lo = d.xs.map(function (x) { return byX[x] && finite(byX[x][1]) ? byX[x][1] : null; });
        d.hi = d.xs.map(function (x) { return byX[x] && finite(byX[x][2]) ? byX[x][2] : null; });
      }
      return d;
    });
    // the moving averages of a series for one window, computed once per window
    function averages(d, w) {
      if (!d.avg[w]) d.avg[w] = { y: movingAverage(d.ys, w), lo: d.lo && movingAverage(d.lo, w), hi: d.hi && movingAverage(d.hi, w) };
      return d.avg[w];
    }

    var seen = {}, xs = [], whole = true;
    var gylo = Infinity, gyhi = -Infinity, xlo = Infinity, xhi = -Infinity;
    S.forEach(function (d) {
      d.xs.forEach(function (x, i) {
        if (!seen[x]) { seen[x] = 1; xs.push(x); if (x !== Math.round(x)) whole = false; }
        if (d.ys[i] == null) return;
        xlo = Math.min(xlo, x); xhi = Math.max(xhi, x);
        gylo = Math.min(gylo, d.ys[i]); gyhi = Math.max(gyhi, d.ys[i]);
        if (d.lo && d.lo[i] != null && d.hi[i] != null) { gylo = Math.min(gylo, d.lo[i]); gyhi = Math.max(gyhi, d.hi[i]); }
      });
    });
    if (!isFinite(xlo)) { htmlEl("div", "chart-empty", o.empty || "No data yet.", host); return; }
    xs.sort(function (a, b) { return a - b; });
    // xMin/xMax: a common x range, so charts that share a crosshair line up
    if (o.xMin != null) xlo = Math.min(xlo, o.xMin);
    if (o.xMax != null) xhi = Math.max(xhi, o.xMax);
    var full = xhi > xlo ? [xlo, xhi] : [xlo - 1, xhi + 1];

    // The zoom: shared by the charts of the sync key, own otherwise.
    var ownView = null, redraw = function () {};
    function view() { return o.sync ? (VIEW[o.sync] || null) : ownView; }
    function setView(v) {
      if (o.sync) { if (v) VIEW[o.sync] = v; else delete VIEW[o.sync]; syncEach(o.sync, function (p) { p.peer.redraw(); }); }
      else { ownView = v; redraw(); }
    }

    var bar = o.table !== false ? tableToggle(el,
      [{ name: o.xName || o.xLabel || "x", num: true }].concat(o.series.map(function (s) { return { name: s.name, num: true }; })),
      function () {
        return xs.map(function (x) {
          return [xFmt(x)].concat(S.map(function (d) { var i = d.at[x]; return i == null ? "" : yFmt(d.ys[i]); }));
        });
      }) : htmlEl("div", "chart-tools", null, el);
    var back = htmlEl("button", "btn btn-small chart-back", "Zoom out", null);
    back.type = "button";
    back.hidden = true;
    back.addEventListener("click", function () { setView(null); });
    bar.insertBefore(back, bar.firstChild);
    if (o.yLabel) host.setAttribute("data-ylabel", o.yLabel);

    var peer = { show: function () {}, hide: function () {}, redraw: function () { redraw(); } };
    if (o.sync) syncJoin(o.sync, el, peer);

    redraw = observe(host, function (width) {
      Array.prototype.slice.call(host.querySelectorAll("svg")).forEach(function (n) { n.remove(); });
      tip.hidden = true;
      var zoom = view(), xd = zoom || full;

      // what is in view: per series the first and last index, and the y range
      var ylo = Infinity, yhi = -Infinity, inView = 0;
      S.forEach(function (d) {
        d.i0 = 0; d.i1 = -1;
        for (var i = 0; i < d.xs.length; i++) {
          if (d.xs[i] < xd[0] || d.xs[i] > xd[1]) continue;
          if (d.i1 < 0) d.i0 = i;
          d.i1 = i;
          if (d.ys[i] == null) continue;
          ylo = Math.min(ylo, d.ys[i]); yhi = Math.max(yhi, d.ys[i]);
          if (d.lo && d.lo[i] != null && d.hi[i] != null) { ylo = Math.min(ylo, d.lo[i]); yhi = Math.max(yhi, d.hi[i]); }
        }
        if (d.i1 >= 0) inView = Math.max(inView, d.i1 - d.i0 + 1);
      });
      if (!isFinite(ylo)) { ylo = gylo; yhi = gyhi; }
      if (o.yMin != null) ylo = Math.min(ylo, o.yMin);
      if (o.yMax != null) yhi = Math.max(yhi, o.yMax);
      var yd = niceDomain(ylo, yhi, 4);
      if (o.yMin != null && o.yClamp) yd[0] = o.yMin;
      if (o.yMax != null && o.yClamp) yd[1] = o.yMax;
      var xsIn = xs.filter(function (x) { return x >= xd[0] && x <= xd[1]; });

      // spans (the worlds of a run): only when wide enough to tell apart
      var spans = (o.spans || []).map(function (sp, i) { return { sp: sp, odd: i % 2 === 1, a: Math.max(xd[0], sp.from - 0.5), b: Math.min(xd[1], sp.to + 0.5) }; })
        .filter(function (z) { return z.b > z.a; });
      var m = { l: 56, r: 16, t: 10, b: 34 };
      var W = width, pw = W - m.l - m.r;
      var showSpans = spans.length > 0 && pw / spans.length >= 8;
      if (showSpans) m.t = 28;
      var H = height + (showSpans ? 18 : 0), ph = H - m.t - m.b;
      var X = function (v) { return m.l + (v - xd[0]) / (xd[1] - xd[0]) * pw; };
      var Y = function (v) { return m.t + (1 - (v - yd[0]) / (yd[1] - yd[0])) * ph; };

      // Crowded: the values get a moving average.  With spans, the jumps from
      // one span to the next are what clutters the chart, so it is crowded
      // exactly when the spans are too narrow to be drawn; the window then
      // covers at least five of them.
      var perPoint = pw / Math.max(1, inView), markersOnly = S.some(function (d) { return d.s.line === false; });
      var crowded = o.smooth !== false && inView >= 20 &&
        (spans.length ? !showSpans && perPoint < 3 : perPoint < (markersOnly ? 6 : 1));
      var win = Math.max(5, Math.round(inView / 25), spans.length ? Math.round(5 * inView / spans.length) : 0);
      if (win % 2 === 0) win += 1;

      var parts = [];
      if (crowded) parts.push((S.some(function (d) { return d.s.line === false; }) ? "Line" : "Bold line") + ": moving average over " + fmt(win, 0) + " " + pointName + "s. Faint: every " + pointName + ".");
      if (zoom) parts.push("Zoomed in on " + (o.xLabel ? o.xLabel + "s " : "") + xFmt(xd[0]) + " to " + xFmt(xd[1]) + ".");
      noteEl.textContent = parts.join(" ");
      noteEl.hidden = !parts.length;
      back.hidden = !zoom;

      var svg = svgEl("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "img",
        "aria-label": (o.title || "chart") + ": " + o.series.map(function (s) { return s.name; }).join(", ") });
      host.insertBefore(svg, tip);
      var clipId = "chart-clip-" + (++UID);
      svgEl("rect", { x: m.l, y: m.t - 5, width: pw, height: ph + 10 }, svgEl("clipPath", { id: clipId }, svgEl("defs", {}, svg)));

      if (showSpans) {
        // a stripe under every other span; a tag over every span, or over every
        // n-th one when they are narrower than their tags (like axis ticks)
        var tagW = spans.reduce(function (w, z) { return Math.max(w, String(z.sp.tag).length); }, 1) * 6.6 + 12;
        var every = Math.max(1, Math.ceil(tagW / (pw / spans.length)));
        if (o.spanName) svgEl("text", { x: m.l - 8, y: m.t - 11, "text-anchor": "end", "class": "span-tag" }, svg).textContent = o.spanName;
        spans.forEach(function (z, i) {
          var x0 = X(z.a), x1 = X(z.b), mid = (x0 + x1) / 2;
          if (z.odd) svgEl("rect", { x: x0, y: m.t, width: Math.max(0, x1 - x0), height: ph, "class": "span" }, svg);
          if (i % every || mid < m.l + tagW / 2 - 6 || mid > W - m.r - tagW / 2 + 6) return;
          svgEl("text", { x: mid, y: m.t - 11, "text-anchor": "middle", "class": "span-tag" }, svg).textContent = String(z.sp.tag);
        });
      }

      ticks(yd[0], yd[1], 4).values.forEach(function (v) {
        svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), "class": "grid" }, svg);
        svgEl("text", { x: m.l - 8, y: Y(v) + 4, "text-anchor": "end", "class": "tick" }, svg).textContent = yFmt(v);
      });
      ticks(xd[0], xd[1], Math.max(2, Math.floor(pw / 90))).values.forEach(function (v) {
        if (v < xd[0] || v > xd[1] || (whole && v !== Math.round(v))) return;
        svgEl("text", { x: X(v), y: H - m.b + 18, "text-anchor": "middle", "class": "tick" }, svg).textContent = xFmt(v);
      });
      svgEl("line", { x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b, "class": "axis" }, svg);
      if (o.xLabel) svgEl("text", { x: W - m.r, y: H - 4, "text-anchor": "end", "class": "axis-label" }, svg).textContent = o.xLabel;

      (o.refs || []).forEach(function (r) {
        if (r.x != null && r.x >= xd[0] && r.x <= xd[1]) svgEl("line", { x1: X(r.x), x2: X(r.x), y1: m.t, y2: H - m.b, "class": "ref" }, svg);
        if (r.y != null) {
          svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(r.y), y2: Y(r.y), "class": "ref" }, svg);
          svgEl("text", { x: W - m.r, y: Y(r.y) - 4, "text-anchor": "end", "class": "ref-label" }, svg)
            .textContent = r.label + " " + yFmt(r.y);
        }
      });

      // The data, clipped to the plot.  One point beyond each edge is drawn too,
      // so a zoomed line runs to the edge instead of stopping short of it.
      var plot = svgEl("g", { "clip-path": "url(#" + clipId + ")" }, svg);
      function pathOf(d, ys) {
        var out = "", pen = false, a = Math.max(0, d.i0 - 1), b = Math.min(d.xs.length - 1, d.i1 + 1);
        for (var i = a; i <= b; i++) {
          if (ys[i] == null) { pen = false; continue; }
          out += (pen ? "L" : "M") + X(d.xs[i]).toFixed(1) + "," + Y(ys[i]).toFixed(1);
          pen = true;
        }
        return out;
      }
      function areaOf(d, lo, hi) {
        var top = [], bot = [], a = Math.max(0, d.i0 - 1), b = Math.min(d.xs.length - 1, d.i1 + 1);
        for (var i = a; i <= b; i++) {
          if (lo[i] == null || hi[i] == null) continue;
          top.push(X(d.xs[i]).toFixed(1) + "," + Y(hi[i]).toFixed(1));
          bot.unshift(X(d.xs[i]).toFixed(1) + "," + Y(lo[i]).toFixed(1));
        }
        return top.concat(bot).join(" ");
      }
      var shown = S.filter(function (d) { return d.i1 >= 0; });
      shown.forEach(function (d) { d.c = "var(--series-" + d.s.slot + ")"; d.A = crowded ? averages(d, win) : null; });
      // bands first, then the faint values, then the lines: the first series on top
      shown.forEach(function (d) {
        if (d.lo) svgEl("polygon", { points: crowded ? areaOf(d, d.A.lo, d.A.hi) : areaOf(d, d.lo, d.hi), fill: d.c, "class": "band" }, plot);
      });
      if (crowded) shown.forEach(function (d) {
        if (d.s.line !== false) { svgEl("path", { d: pathOf(d, d.ys), stroke: d.c, "class": "series raw" }, plot); return; }
        for (var i = d.i0; i <= d.i1; i++) if (d.ys[i] != null) svgEl("circle", { cx: X(d.xs[i]), cy: Y(d.ys[i]), r: 2, fill: d.c, "class": "raw-dot" }, plot);
      });
      shown.slice().reverse().forEach(function (d) {
        if (crowded) svgEl("path", { d: pathOf(d, d.A.y), stroke: d.c, "class": "series" + (d.s.dashed ? " dashed" : "") }, plot);
        else if (d.s.line !== false) svgEl("path", { d: pathOf(d, d.ys), stroke: d.c, "class": "series" + (d.s.dashed ? " dashed" : "") }, plot);
      });
      shown.forEach(function (d) {
        var s = d.s, at;
        if (s.dots) at = s.dots.filter(function (x) { return d.at[x] != null && x >= xd[0] && x <= xd[1]; }).map(function (x) { return d.at[x]; });
        else if (!crowded && (d.xs.length === 1 || s.markers || s.line === false)) { at = []; for (var i = d.i0; i <= d.i1; i++) at.push(i); }
        else at = [];
        if (s.dots && (crowded || at.length > 60)) at = [];          // too many to tell apart
        at.forEach(function (i) {
          if (d.ys[i] == null) return;
          svgEl("circle", { cx: X(d.xs[i]), cy: Y(d.ys[i]), r: 4, fill: d.c, "class": "dot" }, plot);
        });
      });

      // Hover: a crosshair at the nearest point and every series' value there.
      var cross = svgEl("line", { y1: m.t, y2: H - m.b, "class": "crosshair", visibility: "hidden" }, svg);
      var marks = S.map(function (d) {
        return svgEl("circle", { r: 4, fill: "var(--series-" + d.s.slot + ")", "class": "dot", visibility: "hidden" }, svg);
      });
      var sel = svgEl("rect", { y: m.t, height: ph, "class": "zoom-sel", visibility: "hidden" }, svg);
      var hit = svgEl("rect", { x: m.l, y: m.t, width: pw, height: ph, fill: "transparent", "class": "hit" }, svg);
      function hide() { cross.setAttribute("visibility", "hidden"); marks.forEach(function (k) { k.setAttribute("visibility", "hidden"); }); tip.hidden = true; }
      // Crosshair, markers and (own only) tooltip at x.  A peer that has no
      // point within half a unit of x draws the crosshair alone.
      function showAt(gx, own) {
        if (!xsIn.length || (!own && (gx < xd[0] - 0.5 || gx > xd[1] + 0.5))) { hide(); return null; }
        var best = xsIn[nearestIndex(xsIn, gx)], exact = own || Math.abs(best - gx) <= 0.5;
        var at = exact ? best : gx;
        cross.setAttribute("x1", X(at)); cross.setAttribute("x2", X(at)); cross.setAttribute("visibility", "visible");
        S.forEach(function (d, k) {
          var i = exact ? d.at[best] : null, y = i == null ? null : (crowded && d.A ? d.A.y[i] : d.ys[i]);
          if (y == null) { marks[k].setAttribute("visibility", "hidden"); return; }
          marks[k].setAttribute("cx", X(best)); marks[k].setAttribute("cy", Y(y)); marks[k].setAttribute("visibility", "visible");
        });
        if (!own) { tip.hidden = true; return null; }
        return best;
      }
      peer.show = function (x) { showAt(x, false); };
      peer.hide = hide;
      var toX = function (ev) { var px = ev.clientX - svg.getBoundingClientRect().left; return xd[0] + (Math.min(m.l + pw, Math.max(m.l, px)) - m.l) / pw * (xd[1] - xd[0]); };

      // Zoom: drag across the plot; double-click goes back to everything.
      var dragFrom = null;
      function dragMove(ev) {
        var a = X(dragFrom), b = X(toX(ev));
        sel.setAttribute("x", Math.min(a, b)); sel.setAttribute("width", Math.abs(b - a));
        sel.setAttribute("visibility", Math.abs(b - a) >= 4 ? "visible" : "hidden");
      }
      function dragEnd(ev) {
        window.removeEventListener("mousemove", dragMove);
        window.removeEventListener("mouseup", dragEnd);
        var a = dragFrom, b = toX(ev);
        dragFrom = null;
        sel.setAttribute("visibility", "hidden");
        if (Math.abs(X(b) - X(a)) < 6) return;                        // a click, not a drag
        var lo = Math.min(a, b), hi = Math.max(a, b);
        if (whole) { lo = Math.floor(lo); hi = Math.ceil(hi); }
        // at least two points of this chart in view, or there is nothing to read
        if (xsIn.filter(function (x) { return x >= lo && x <= hi; }).length < 2) return;
        setView([lo, hi]);
      }
      hit.addEventListener("mousedown", function (ev) {
        if (ev.button !== 0) return;
        ev.preventDefault();
        dragFrom = toX(ev);
        hide(); syncSend(o.sync, el, null);
        window.addEventListener("mousemove", dragMove);
        window.addEventListener("mouseup", dragEnd);
      });
      hit.addEventListener("dblclick", function () { if (view()) setView(null); });
      hit.addEventListener("mouseleave", function () { hide(); syncSend(o.sync, el, null); });
      hit.addEventListener("mousemove", function (ev) {
        if (dragFrom != null) return;
        var best = showAt(toX(ev), true);
        if (best == null) return;
        syncSend(o.sync, el, best);
        tip.innerHTML = "";
        htmlEl("div", "tip-head", (o.xName || o.xLabel || "x") + " " + xFmt(best), tip);
        S.forEach(function (d) {
          var i = d.at[best];
          if (i == null || d.ys[i] == null) return;
          var row = htmlEl("div", "tip-row", null, tip);
          htmlEl("i", "legend-key", null, row).style.setProperty("--c", "var(--series-" + d.s.slot + ")");
          htmlEl("span", null, d.s.name, row);
          var extra = "";
          if (!crowded && d.lo && d.lo[i] != null && d.hi[i] != null) extra = "  (" + yFmt(d.lo[i]) + " to " + yFmt(d.hi[i]) + ")";
          htmlEl("b", null, yFmt(d.ys[i]) + extra, row);
          if (crowded && d.A && d.A.y[i] != null) htmlEl("span", "tip-avg", "avg " + yFmt(d.A.y[i]), row);
        });
        if (crowded) htmlEl("div", "tip-note", "avg: moving average over " + fmt(win, 0) + " " + pointName + "s", tip);
        (o.refs || []).forEach(function (r) { if (r.x === best && r.label) htmlEl("div", "tip-note", r.label, tip); });
        (o.spans || []).forEach(function (sp) { if (best >= sp.from && best <= sp.to && sp.label) htmlEl("div", "tip-note", sp.label, tip); });
        var extra = o.note ? o.note(best) : null;
        (Array.isArray(extra) ? extra : extra ? [extra] : []).forEach(function (line, k) {
          htmlEl("div", k === 0 ? "tip-note" : "tip-note tip-formula", line, tip);
        });
        tip.hidden = false;
        var tx = X(best) + 12, tw = tip.offsetWidth;
        if (tx + tw > W) tx = X(best) - tw - 12;
        tip.style.left = Math.max(0, tx) + "px";
        tip.style.top = m.t + "px";
      });
    });
  }

  // ── Strip chart: dots per group, with box (quartiles) and median ──────────
  function strip(el, o) {
    el.innerHTML = "";
    el.classList.add("chart");
    header(el, o);
    legend(el, (o.legend || []).map(function (it) { return { name: it.name, slot: it.slot, kind: "dot" }; }));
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
    var yd = niceDomain(lo, hi, 4), height = o.height || 260;
    if (o.yLabel) host.setAttribute("data-ylabel", o.yLabel);
    // The number written over each column: the median where the group has its
    // values (the line of the box), the mean where it has only a summary.
    function headline(g) {
      var s = g.stats;
      if (!s || !s.n) return null;
      return g.values && g.values.length ? (s.median != null ? { name: "median", y: s.median } : null) : { name: "mean", y: s.mean };
    }
    var heads = o.groups.map(headline), headName = (heads.filter(Boolean)[0] || {}).name;

    observe(host, function (width) {
      Array.prototype.slice.call(host.querySelectorAll("svg")).forEach(function (n) { n.remove(); });
      var m = { l: 62, r: 12, t: 30, b: (o.rotate ? 70 : 40) + (o.xLabel ? 14 : 0) };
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
      if (o.xLabel) svgEl("text", { x: W - m.r, y: H - 4, "text-anchor": "end", "class": "axis-label" }, svg).textContent = o.xLabel;
      (o.refs || []).forEach(function (r) {
        svgEl("line", { x1: m.l, x2: W - m.r, y1: Y(r.y), y2: Y(r.y), "class": "ref" }, svg);
        svgEl("text", { x: W - m.r, y: Y(r.y) - 4, "text-anchor": "end", "class": "ref-label" }, svg).textContent = r.label + " " + yFmt(r.y);
      });
      // one number per column, on a row of its own above the plot
      var labelled = headName && band >= 46;
      if (labelled) svgEl("text", { x: m.l - 8, y: m.t - 12, "text-anchor": "end", "class": "tick" }, svg).textContent = headName;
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
        if (labelled && heads[gi]) svgEl("text", { x: cx, y: m.t - 12, "text-anchor": "middle", "class": "value-label" }, svg).textContent = yFmt(heads[gi].y);
        var s = g.stats;
        if (s && s.n && g.values && g.values.length >= 4) {
          var bw = Math.min(44, band * 0.6);
          svgEl("line", { x1: cx, x2: cx, y1: Y(s.min), y2: Y(s.max), "class": "whisker" }, svg);
          svgEl("rect", { x: cx - bw / 2, y: Y(s.q3), width: bw, height: Math.max(1, Y(s.q1) - Y(s.q3)), rx: 3, fill: c, stroke: c, "class": "box" }, svg);
          svgEl("line", { x1: cx - bw / 2 - 4, x2: cx + bw / 2 + 4, y1: Y(s.median), y2: Y(s.median), "class": "median" }, svg);
        } else if (s && s.n && !(g.values && g.values.length)) {
          // summary only: mean and one standard deviation
          svgEl("line", { x1: cx, x2: cx, y1: Y(s.mean - s.sd), y2: Y(s.mean + s.sd), "class": "whisker" }, svg);
          svgEl("line", { x1: cx - 5, x2: cx + 5, y1: Y(s.mean - s.sd), y2: Y(s.mean - s.sd), "class": "whisker" }, svg);
          svgEl("line", { x1: cx - 5, x2: cx + 5, y1: Y(s.mean + s.sd), y2: Y(s.mean + s.sd), "class": "whisker" }, svg);
          svgEl("circle", { cx: cx, cy: Y(s.mean), r: 5, fill: c, "class": "dot" }, svg);
          var hitS = svgEl("rect", { x: cx - Math.min(24, band / 2), y: m.t, width: Math.min(48, band), height: ph, fill: "transparent" }, svg);
          hitS.addEventListener("mousemove", function (ev) { show(ev, [g.name, "mean " + yFmt(s.mean) + " ± " + yFmt(s.sd), "n = " + s.n]); });
          hitS.addEventListener("mouseleave", function () { tip.hidden = true; });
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
    header(el, o);
    legend(el, [{ name: "Transfer", slot: 2 }, { name: "Execution", slot: 1 }]);
    var host = htmlEl("div", "chart-plot", null, el);
    var tip = htmlEl("div", "chart-tip", null, host);
    tip.hidden = true;
    var lo = Infinity, hi = -Infinity;
    o.bars.forEach(function (b) { lo = Math.min(lo, b.start); hi = Math.max(hi, b.end); });
    if (!isFinite(lo)) { htmlEl("div", "chart-empty", "No jobs in this snapshot.", host); return; }
    var xd = niceDomain(lo, hi, 6), lane = 24, H = o.lanes.length * lane + 44;
    observe(host, function (width) {
      Array.prototype.slice.call(host.querySelectorAll("svg")).forEach(function (n) { n.remove(); });
      var m = { l: 130, r: 16, t: 8, b: 34 }, W = width, pw = W - m.l - m.r;
      var X = function (v) { return m.l + (v - xd[0]) / (xd[1] - xd[0]) * pw; };
      var svg = svgEl("svg", { width: W, height: H, viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": "timeline" });
      host.insertBefore(svg, tip);
      // a stripe under every other lane, so a bar is easy to follow back to its name
      o.lanes.forEach(function (name, i) {
        if (i % 2 === 1) svgEl("rect", { x: m.l, y: m.t + i * lane, width: pw, height: lane, "class": "span" }, svg);
      });
      ticks(xd[0], xd[1], Math.max(2, Math.floor(pw / 90))).values.forEach(function (v) {
        svgEl("line", { x1: X(v), x2: X(v), y1: m.t, y2: H - m.b, "class": "grid" }, svg);
        svgEl("text", { x: X(v), y: H - m.b + 18, "text-anchor": "middle", "class": "tick" }, svg).textContent = fmt(v, 1);
      });
      svgEl("text", { x: W - m.r, y: H - 4, "text-anchor": "end", "class": "axis-label" }, svg).textContent = o.xLabel || "";
      o.lanes.forEach(function (name, i) {
        svgEl("text", { x: m.l - 8, y: m.t + i * lane + 16, "text-anchor": "end", "class": "tick" }, svg).textContent = name.length > 18 ? name.slice(0, 17) + "…" : name;
      });
      o.bars.forEach(function (b) {
        var y = m.t + b.lane * lane + 5, mid = b.start + b.transfer;
        var g = svgEl("g", {}, svg);
        svgEl("rect", { x: X(b.start), y: y, width: Math.max(1, X(mid) - X(b.start) - 1), height: lane - 10, rx: 2, fill: "var(--series-2)" }, g);
        svgEl("rect", { x: X(mid), y: y, width: Math.max(1, X(b.end) - X(mid)), height: lane - 10, rx: 2, fill: "var(--series-1)" }, g);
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

  window.Charts = { line: line, strip: strip, gantt: gantt, fmt: fmt, resetViews: resetViews, movingAverage: movingAverage };
})();

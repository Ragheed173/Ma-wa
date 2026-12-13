"use strict";
(function () {
  var AR = {Jenin: "جنين", Tubas: "طوباس", Tulkarm: "طولكرم", Nablus: "نابلس", Qalqiliya: "قلقيلية", Salfit: "سلفيت",
    Ramallah: "رام الله والبيرة", Jericho: "أريحا والأغوار", Jerusalem: "القدس", Bethlehem: "بيت لحم", Hebron: "الخليل"};
  var T = {
    en: {title: "Verified Update Map", source: "Source", measure: "Measure", from: "From", to: "To", replay: "Replay", stop: "Stop",
      region: "Governorate", value: "Value", table: "Values by governorate", records: "Records (source rows)",
      asof: "Data as of release {id}, published {date}", none: "No published release yet.",
      mode: "Verified Update mode: the map changes only when a person approves a new release. It is not real-time incident tracking.",
      unit: "Values are specific to the selected source. They are not additive or comparable across sources. Governorate level only; no exact locations are shown.",
      regional: "Not assigned to a governorate (regional totals)", rregion: "Region", unmapped: "These source rows have no governorate (the publisher withholds exact locations), so they cannot be coloured on the map.", novalue: "no value", attribution: "Source: {name}{pub}",
      legend: "Low → High (selected months)", dark: "Dark", light: "Light", other: "العربية"},
    ar: {title: "خريطة التحديثات الموثقة", source: "المصدر", measure: "المقياس", from: "من", to: "إلى", replay: "إعادة العرض", stop: "إيقاف",
      region: "المحافظة", value: "القيمة", table: "القيم حسب المحافظة", records: "السجلات (صفوف المصدر)",
      asof: "البيانات حتى الإصدار {id}، تاريخ النشر {date}", none: "لا يوجد إصدار منشور بعد.",
      mode: "وضع التحديث الموثق: لا تتغير الخريطة إلا بعد موافقة شخص على إصدار جديد. هذه ليست تتبعًا لحظيًا للحوادث.",
      unit: "القيم خاصة بالمصدر المختار ولا تُجمع ولا تُقارن بين المصادر. المستوى المعروض هو المحافظة فقط دون مواقع دقيقة.",
      regional: "غير مسندة إلى محافظة (مجاميع إقليمية)", rregion: "المنطقة", unmapped: "هذه السجلات بلا محافظة (الناشر يحجب المواقع الدقيقة)، لذلك لا يمكن تلوينها على الخريطة.", novalue: "لا توجد قيمة", attribution: "المصدر: {name}{pub}",
      legend: "منخفض ← مرتفع (الأشهر المختارة)", dark: "داكن", light: "فاتح", other: "English"}
  };
  var $ = function (id) { return document.getElementById(id); };
  var state = {lang: "en", release: null, geo: null, data: null, timer: null, etag: null};
  var SVGNS = "http://www.w3.org/2000/svg";

  function t(key, vars) {
    var s = T[state.lang][key] || key;
    Object.keys(vars || {}).forEach(function (k) { s = s.replace("{" + k + "}", vars[k]); });
    return s;
  }
  function name(region) { return state.lang === "ar" && AR[region] ? AR[region] : region; }
  function getJSON(url, revalidate) { return fetch(url, {headers: {Accept: "application/json"}, cache: revalidate ? "no-cache" : "default"}).then(function (r) {
    if (!r.ok) { throw new Error(url + " " + r.status); } return r.json(); }); }

  function applyText() {
    var d = document.documentElement;
    d.lang = state.lang; d.dir = state.lang === "ar" ? "rtl" : "ltr";
    document.title = "Ma'wa — " + t("title");
    $("title").textContent = t("title");
    ["source", "measure", "from", "to"].forEach(function (k) { $("l-" + k).textContent = t(k); });
    $("th-region").textContent = t("region"); $("th-value").textContent = t("value"); $("h-table").textContent = t("table");
    $("h-regional").textContent = t("regional"); $("th-rregion").textContent = t("rregion"); $("th-rvalue").textContent = t("value");
    $("mode").textContent = t("mode"); $("unitnote").textContent = t("unit");
    $("lang").textContent = t("other");
    $("theme").textContent = d.dataset.theme === "dark" ? t("light") : t("dark");
    $("play").textContent = state.timer ? t("stop") : t("replay");
    if (state.release) {
      $("asof").textContent = t("asof", {id: state.release.release_id, date: state.release.published_at.slice(0, 10)});
    } else { $("asof").textContent = t("none"); }
  }

  function project(geo) {
    var pts = [];
    geo.features.forEach(function (f) {
      var polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.coordinates;
      polys.forEach(function (p) { p.forEach(function (ring) { ring.forEach(function (c) { pts.push(c); }); }); });
    });
    var lons = pts.map(function (p) { return p[0]; }), lats = pts.map(function (p) { return p[1]; });
    var minLon = Math.min.apply(null, lons), maxLon = Math.max.apply(null, lons);
    var minLat = Math.min.apply(null, lats), maxLat = Math.max.apply(null, lats);
    var k = Math.cos(((minLat + maxLat) / 2) * Math.PI / 180);
    var w = (maxLon - minLon) * k, h = maxLat - minLat, s = Math.min(380 / w, 540 / h);
    return function (c) { return [10 + (c[0] - minLon) * k * s, 10 + (maxLat - c[1]) * s]; };
  }
  function pathFor(geometry, proj) {
    var polys = geometry.type === "Polygon" ? [geometry.coordinates] : geometry.coordinates;
    return polys.map(function (poly) { return poly.map(function (ring) {
      return ring.map(function (c, i) { var p = proj(c); return (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1); }).join("") + "Z";
    }).join(""); }).join("");
  }

  function months() { return state.data ? Array.from(new Set(state.data.rows.map(function (r) { return r.month; }))).sort() : []; }
  function fillSelect(sel, values, labelFn, keep) {
    var prev = keep ? sel.value : null; sel.textContent = "";
    values.forEach(function (v) { var o = document.createElement("option"); o.value = v; o.textContent = labelFn ? labelFn(v) : v; sel.appendChild(o); });
    if (prev && values.indexOf(prev) >= 0) { sel.value = prev; }
  }

  function aggregate() {
    var from = $("from").value, to = $("to").value, measure = $("measure").value, out = {}, unmapped = {};
    var known = {}; state.geo.features.forEach(function (f) { known[f.properties.governorate] = true; });
    state.data.rows.forEach(function (r) {
      if (r.month < from || r.month > to) { return; }
      var v = measure === "__records" ? r.records : r.measures[measure];
      var bucket = known[r.region] ? out : unmapped;
      if (v === null || v === undefined) { if (!(r.region in bucket)) { bucket[r.region] = null; } return; }
      bucket[r.region] = (bucket[r.region] || 0) + v;
    });
    return {values: out, unmapped: unmapped};
  }

  function render() {
    if (!state.data) { return; }
    var agg = aggregate(), vals = Object.keys(agg.values).map(function (k) { return agg.values[k]; }).filter(function (v) { return v !== null; });
    var max = vals.length ? Math.max.apply(null, vals) : 0;
    var svg = $("map"); svg.textContent = "";
    var proj = project(state.geo);
    var tbody = document.querySelector("#table tbody"); tbody.textContent = "";
    state.geo.features.forEach(function (f) {
      var g = f.properties.governorate, v = agg.values[g], has = v !== undefined && v !== null;
      var p = document.createElementNS(SVGNS, "path");
      p.setAttribute("d", pathFor(f.geometry, proj)); p.setAttribute("tabindex", "0"); p.setAttribute("data-region", g);
      var shade = has && max > 0 ? v / max : 0;
      p.setAttribute("fill", has ? "color-mix(in srgb, var(--high) " + Math.round(15 + shade * 85) + "%, var(--low))" : "var(--none)");
      var title = document.createElementNS(SVGNS, "title");
      title.textContent = name(g) + ": " + (has ? v : t("novalue")); p.appendChild(title);
      svg.appendChild(p);
      var tr = document.createElement("tr"), a = document.createElement("td"), b = document.createElement("td");
      a.textContent = name(g); b.textContent = has ? String(v) : t("novalue"); tr.appendChild(a); tr.appendChild(b); tbody.appendChild(tr);
    });
    $("legend").textContent = ""; var bar = document.createElement("span"); bar.className = "legend-bar";
    $("legend").appendChild(bar); $("legend").appendChild(document.createTextNode(" " + t("legend") + " (max " + max + ")"));
    var un = Object.keys(agg.unmapped);
    un.sort(function (a, b) { return (agg.unmapped[b] || 0) - (agg.unmapped[a] || 0); });
    var rbody = document.querySelector("#regional tbody"); rbody.textContent = "";
    un.forEach(function (k) {
      var v = agg.unmapped[k], tr = document.createElement("tr"), a = document.createElement("td"), b = document.createElement("td");
      a.textContent = name(k); b.textContent = (v === null || v === undefined) ? t("novalue") : String(v);
      tr.appendChild(a); tr.appendChild(b); rbody.appendChild(tr);
    });
    $("regional-box").hidden = !un.length;
    $("unmapped").textContent = un.length ? t("unmapped") : "";
    var src = state.release.sources.filter(function (s) { return s.id === $("source").value; })[0];
    $("attribution").textContent = src ? t("attribution", {name: src.name, pub: src.publisher ? " (" + src.publisher + ")" : ""}) +
      (src.attribution ? " — " + src.attribution : "") : "";
  }

  function loadSource() {
    return getJSON("/api/v3/data/" + encodeURIComponent($("source").value)).then(function (d) {
      state.data = d;
      var names = {};
      d.rows.forEach(function (r) { Object.keys(r.measures).forEach(function (k) { names[k] = true; }); });
      fillSelect($("measure"), ["__records"].concat(Object.keys(names).sort()), function (v) { return v === "__records" ? t("records") : v; });
      var m = months(); fillSelect($("from"), m); fillSelect($("to"), m); if (m.length) { $("to").value = m[m.length - 1]; }
      render();
    });
  }

  function loadRelease() {
    return getJSON("/api/v3/release", true).then(function (r) {
      if (!r.release) { state.release = null; applyText(); return; }
      var changed = !state.release || state.release.release_id !== r.release.release_id;
      state.release = r.release; applyText();
      if (changed) { fillSelect($("source"), r.release.sources.map(function (s) { return s.id; }), function (id) {
        return r.release.sources.filter(function (s) { return s.id === id; })[0].name; }, true); return loadSource(); }
    });
  }

  function replay() {
    if (state.timer) { clearInterval(state.timer); state.timer = null; applyText(); return; }
    var m = months(); if (!m.length) { return; }
    var i = 0; $("from").value = m[0];
    state.timer = setInterval(function () {
      $("to").value = m[i]; render(); i += 1;
      if (i >= m.length) { clearInterval(state.timer); state.timer = null; applyText(); }
    }, 700);
    applyText();
  }

  $("lang").addEventListener("click", function () { state.lang = state.lang === "en" ? "ar" : "en"; applyText();
    fillSelect($("measure"), Array.from($("measure").options).map(function (o) { return o.value; }),
      function (v) { return v === "__records" ? t("records") : v; }, true); render(); });
  $("theme").addEventListener("click", function () { var d = document.documentElement;
    d.dataset.theme = d.dataset.theme === "dark" ? "light" : "dark"; applyText(); });
  $("source").addEventListener("change", loadSource);
  ["measure", "from", "to"].forEach(function (id) { $(id).addEventListener("change", render); });
  $("play").addEventListener("click", replay);

  getJSON("/v3/static/west-bank.json").then(function (g) { state.geo = g; applyText(); return loadRelease(); })
    .catch(function () { $("asof").textContent = t("none"); });
  setInterval(function () { loadRelease().catch(function () {}); }, 5 * 60 * 1000);
})();

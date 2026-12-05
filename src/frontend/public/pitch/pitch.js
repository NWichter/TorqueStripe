(function () {
  "use strict";
  var DRAFT = false; // true shows "Last updated" on the title slide (working version)
  var CONFIG = { name: "TorqueStripe" }; // working title; overwritten by facts.json product.name
  var q = new URLSearchParams(location.search);
  var body = document.body;
  var slides = Array.prototype.slice.call(document.querySelectorAll(".slide"));
  var N = slides.length;
  var mode = q.has("print") ? "print" : q.has("all") ? "all" : "deck";
  var facts = {}, open = {}, deckUpdated = "", facts_team = [];
  var cur = 0;

  function esc(s) { return String(s).replace(/[&<>]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]; }); }

  function fillFacts() {
    var nodes = document.querySelectorAll("[data-f]");
    Array.prototype.forEach.call(nodes, function (el) {
      var k = el.getAttribute("data-f");
      if (facts[k] != null) { el.textContent = facts[k].value; el.classList.remove("ph"); }
      else if (open[k]) { el.textContent = "{{" + k + "}}"; el.classList.add("ph"); }
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-name]"), function (el) { el.textContent = CONFIG.name; });
    var t = document.querySelector("[data-name-title]");
    if (t) t.textContent = CONFIG.name + " pitch";
  }

  function buildDots() {
    var d = document.getElementById("dots");
    if (!d) return;
    var n = facts.n_files ? parseInt(facts.n_files.value, 10) : 819;
    var h = "";
    for (var i = 0; i < n; i++) h += "<i></i>";
    d.innerHTML = h; var ch = d.children; if (ch.length > 400) ch[Math.floor(ch.length * 0.62)].className = 'y';
  }

  function buildTeam() {
    var box = document.getElementById("team");
    if (!box || !facts_team.length) return;
    facts_team.forEach(function (m) {
      var f = document.createElement("figure");
      var c = document.createElement("div"); c.className = "ph-c";
      var ini = m.name.split(/[\s-]+/).map(function (w) { return w.charAt(0); }).join("").slice(0, 2).toUpperCase();
      c.textContent = ini;
      if (m.img) {
        var im = new Image(); im.alt = m.name; im.src = m.img;
        im.onload = function () { c.textContent = ""; c.appendChild(im); };
      }
      var n = document.createElement("figcaption"); n.textContent = m.name;
      f.appendChild(c); f.appendChild(n); box.appendChild(f);
    });
  }

  function buildProgress() {
    var main = slides.filter(function (s) { return !s.classList.contains("backup"); });
    main.forEach(function (s, i) {
      var p = document.createElement("div");
      p.className = "prog";
      for (var k = 0; k < main.length; k++) {
        var seg = document.createElement("i");
        if (k < i) seg.className = "done"; else if (k === i) seg.className = "cur";
        p.appendChild(seg);
      }
      s.insertBefore(p, s.firstChild);
    });
  }

  function scaleFor() {
    var w = window.innerWidth, h = window.innerHeight;
    if (mode === "print") return 1;
    if (mode === "all") return Math.min(1, w / 1920);
    return Math.min(w / 1920, h / 1080);
  }

  function layout() {
    var s = scaleFor();
    if (mode === "deck") {
      slides.forEach(function (el) {
        el.style.transform = "scale(" + s + ")";
        el.style.position = "absolute";
        el.style.left = Math.max(0, (window.innerWidth - 1920 * s) / 2) + "px";
        el.style.top = Math.max(0, (window.innerHeight - 1080 * s) / 2) + "px";
      });
    } else if (mode === "all") {
      slides.forEach(function (el) {
        el.style.transform = "scale(" + s + ")";
        el.style.marginBottom = (1080 * s - 1080 + 16) + "px";
        el.style.marginRight = (1920 * s - 1920) + "px";
      });
    }
  }

  function show(i, push) {
    cur = Math.max(0, Math.min(N - 1, i));
    slides.forEach(function (el, k) { el.classList.toggle("on", k === cur); });
    document.getElementById("pos").textContent = slides[cur].classList.contains("backup") ? "Backup" : (cur + 1) + " / " + slides.filter(function (s) { return !s.classList.contains("backup"); }).length;
    if (push !== false) {
      var u = new URL(location.href); u.searchParams.set("slide", cur + 1);
      history.replaceState(null, "", u.toString());
    }
  }

  function go(d) { show(cur + d); }

  function wire() {
    document.addEventListener("keydown", function (e) {
      var k = e.key;
      if (k === "ArrowRight" || k === "ArrowDown" || k === " " || k === "PageDown" || k === "Enter") { e.preventDefault(); go(1); }
      else if (k === "ArrowLeft" || k === "ArrowUp" || k === "PageUp" || k === "Backspace") { e.preventDefault(); go(-1); }
      else if (k === "Home") show(0);
      else if (k === "End") show(N - 1);
      else if (k === "f" || k === "F") { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen && document.documentElement.requestFullscreen(); }
    });
    document.getElementById("deck").addEventListener("click", function (e) {
      if (e.target.closest && e.target.closest("a")) return;
      go(e.clientX < window.innerWidth / 3 ? -1 : 1);
    });
    document.getElementById("prev").addEventListener("click", function () { go(-1); });
    document.getElementById("next").addEventListener("click", function () { go(1); });
    var x0 = null;
    document.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; }, { passive: true });
    document.addEventListener("touchend", function (e) {
      if (x0 == null) return;
      var dx = e.changedTouches[0].clientX - x0; x0 = null;
      if (Math.abs(dx) > 50) go(dx < 0 ? 1 : -1);
    }, { passive: true });
    var t;
    document.addEventListener("mousemove", function () {
      var b = document.getElementById("bar"); b.classList.remove("hide");
      clearTimeout(t); t = setTimeout(function () { b.classList.add("hide"); }, 2500);
    });
    window.addEventListener("resize", layout);
  }

  function draftStamp() {
    if (!DRAFT || mode !== "deck" || q.has("present")) return;
    var urls = ["/pitch/index.html", "/pitch/facts.json", "/pitch/pitch.js", "/pitch/pitch.css"];
    Promise.all(urls.map(function (u) {
      return fetch(u, { method: "HEAD", cache: "no-store" }).then(function (r) {
        var d = r.headers.get("last-modified"); return d ? new Date(d).getTime() : 0;
      }).catch(function () { return 0; });
    })).then(function (t) {
      var du = deckUpdated ? new Date(deckUpdated).getTime() : 0;
      var m = Math.max(du || 0, Math.max.apply(null, t));
      if (!m) return;
      var el = document.createElement("div");
      el.className = "draft-stamp";
      el.textContent = "Last updated: " + new Date(m).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Zurich" });
      slides[0].appendChild(el);
    });
  }

  function boot() {
    body.classList.add(mode === "deck" ? "deckmode" : mode);
    if (mode !== "deck") body.classList.add("static");
    if (mode === "print" || mode === "all") slides.forEach(function (s) { s.classList.add("on"); });
    fillFacts(); buildDots(); buildTeam(); buildProgress(); layout();
    if (mode === "deck") {
      wire();
      var s = parseInt(q.get("slide") || "1", 10);
      show((isNaN(s) ? 1 : s) - 1, false);
    }
    draftStamp();
  }

  function j(u) { return fetch(u).then(function (r) { return r.json(); }); }
  Promise.all([j("/pitch/facts.json")]).then(function (r) {
    if (r[0].product && r[0].product.name) CONFIG.name = r[0].product.name;
    r[0].facts.forEach(function (f) { facts[f.key] = f; });
    (r[0].open || []).forEach(function (f) { open[f.key] = f; });
    deckUpdated = r[0].deck_updated || "";
    facts_team = r[0].team || [];
  }).catch(function () {}).then(function () {
    var go = function () { boot(); document.documentElement.setAttribute("data-ready", "1"); };
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(go); else go();
  });
})();

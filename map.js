(function () {
  const cfg = window.BOT_MAP_CONFIG || {};
  const FEED = cfg.FEED_URL || "status.json";
  const state = {
    data: null,
    filterCluster: "all",
    q: "",
    nodes: [],
    hubs: [],
    t0: performance.now(),
  };

  function $(sel) { return document.querySelector(sel); }
  function fmtTime(iso) {
    if (!iso) return "—";
    try {
      const d = new Date(iso);
      return d.toLocaleString("zh-CN", { timeZone: cfg.DISPLAY_TZ || "Asia/Shanghai", hour12: false });
    } catch { return iso; }
  }

  function matches(b) {
    if (state.filterCluster !== "all" && b.cluster !== state.filterCluster) return false;
    if (!state.q) return true;
    const q = state.q.toLowerCase();
    return (b.name || "").toLowerCase().includes(q)
      || (b.role || "").toLowerCase().includes(q)
      || (b.id || "").includes(q);
  }

  function clusterColor(key) {
    const c = (state.data?.clusters || []).find((x) => x.key === key);
    return (c && c.color) || "#94a3b8";
  }

  function layoutNodes(bots, w, h) {
    const clusters = state.data.clusters || [];
    const cx = w / 2, cy = h / 2;
    const R = Math.min(w, h) * 0.32;
    const hubs = clusters.map((c, i) => {
      const a = (i / Math.max(clusters.length, 1)) * Math.PI * 2 - Math.PI / 2;
      return { key: c.key, name: c.name, color: c.color, x: cx + Math.cos(a) * R, y: cy + Math.sin(a) * R * 0.86 };
    });
    const by = {};
    hubs.forEach((h) => { by[h.key] = []; });
    bots.forEach((b) => {
      const k = by[b.cluster] ? b.cluster : "other";
      (by[k] || (by[k] = [])).push(b);
    });
    const nodes = [];
    hubs.forEach((hub) => {
      const list = by[hub.key] || [];
      list.forEach((b, i) => {
        const n = list.length;
        const a = (i / Math.max(n, 1)) * Math.PI * 2 + state.t0 / 8000;
        const r = 36 + Math.min(70, n * 6);
        nodes.push({
          bot: b,
          hub,
          x: hub.x + Math.cos(a) * r,
          y: hub.y + Math.sin(a) * r,
          phase: i * 0.7,
        });
      });
    });
    state.hubs = hubs;
    state.nodes = nodes;
  }

  function draw() {
    const canvas = $("#stage");
    if (!canvas || !state.data) return;
    const ctx = canvas.getContext("2d");
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width, h = rect.height;
    layoutNodes(state.data.bots || [], w, h);
    ctx.clearRect(0, 0, w, h);

    // soft vignette grid
    ctx.save();
    ctx.strokeStyle = "rgba(148,163,184,0.05)";
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 40) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 0; y < h; y += 40) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
    ctx.restore();

    const t = (performance.now() - state.t0) / 1000;

    // hub links
    state.nodes.forEach((n) => {
      const on = matches(n.bot);
      ctx.beginPath();
      ctx.strokeStyle = on ? n.hub.color + "55" : "rgba(148,163,184,0.08)";
      ctx.lineWidth = on ? 1.2 : 0.6;
      ctx.moveTo(n.hub.x, n.hub.y);
      ctx.lineTo(n.x, n.y);
      ctx.stroke();
    });

    // hubs
    state.hubs.forEach((hub) => {
      const on = state.filterCluster === "all" || state.filterCluster === hub.key;
      ctx.beginPath();
      ctx.fillStyle = on ? hub.color + "33" : "rgba(148,163,184,0.08)";
      ctx.strokeStyle = on ? hub.color : "rgba(148,163,184,0.25)";
      ctx.lineWidth = 1.5;
      ctx.arc(hub.x, hub.y, 18, 0, Math.PI * 2);
      ctx.fill(); ctx.stroke();
      ctx.fillStyle = on ? "#e2e8f0" : "#64748b";
      ctx.font = "600 11px ui-sans-serif, system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(hub.name, hub.x, hub.y + 32);
    });

    // bots
    state.nodes.forEach((n) => {
      const on = matches(n.bot);
      const live = n.bot.status === "live";
      const r = live ? 7 + Math.sin(t * 2.4 + n.phase) * 1.3 : 5.5;
      if (live && on) {
        ctx.beginPath();
        ctx.fillStyle = n.hub.color + "22";
        ctx.arc(n.x, n.y, r + 10 + Math.sin(t * 2 + n.phase) * 2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.beginPath();
      ctx.fillStyle = on ? n.hub.color : "rgba(100,116,139,0.45)";
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
      ctx.fill();
      if (on) {
        ctx.fillStyle = "#f8fafc";
        ctx.font = "12px ui-sans-serif, system-ui, sans-serif";
        ctx.textAlign = "left";
        ctx.fillText(n.bot.name, n.x + 10, n.y + 4);
      }
    });

    requestAnimationFrame(draw);
  }

  function renderSide() {
    const legend = $("#legend");
    const ticker = $("#ticker");
    const list = $("#botlist");
    if (!state.data) return;
    legend.innerHTML = `<span class="chip ${state.filterCluster === "all" ? "on" : ""}" data-k="all" style="--c:#38bdf8">全部</span>`
      + state.data.clusters.map((c) =>
        `<span class="chip ${state.filterCluster === c.key ? "on" : ""}" data-k="${c.key}" style="--c:${c.color}">${c.name}</span>`
      ).join("");
    legend.querySelectorAll(".chip").forEach((el) => {
      el.onclick = () => { state.filterCluster = el.dataset.k; renderSide(); };
    });

    const ticks = (state.data.ticker || []).filter((t) => {
      if (state.filterCluster === "all") return true;
      const b = state.data.bots.find((x) => x.id === t.bot_id);
      return b && b.cluster === state.filterCluster;
    });
    ticker.innerHTML = `<h3>动态</h3>` + (ticks.length
      ? ticks.map((t) => `<div class="tick">${escapeHtml(t.text)}</div>`).join("")
      : `<div class="tick">暂无动态</div>`);

    const bots = (state.data.bots || []).slice().sort((a, b) => {
      const o = { live: 0, recent: 1, idle: 2, quiet: 3, unknown: 4 };
      return (o[a.status] ?? 9) - (o[b.status] ?? 9) || a.name.localeCompare(b.name, "zh");
    });
    list.innerHTML = `<h3>机器人 · ${bots.filter(matches).length}/${bots.length}</h3>`
      + bots.map((b) => {
        const on = matches(b);
        const color = clusterColor(b.cluster);
        return `<div class="card ${on ? "glow" : "dim"}" style="--c:${color}">
          <div class="row"><span class="name">${escapeHtml(b.name)}</span>
          <span class="pill ${b.status}">${escapeHtml(b.status)}</span></div>
          <div class="role">${escapeHtml(b.role || "")}</div>
          <div class="row" style="margin-top:6px">
            <span class="meta">${escapeHtml(b.activity)} · 例行 ${b.routines || 0}</span>
            <span class="meta">${escapeHtml(fmtTime(b.last_seen))}</span>
          </div>
        </div>`;
      }).join("");
  }

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[c]);
  }

  async function load() {
    const res = await fetch(FEED + (FEED.includes("?") ? "&" : "?") + "t=" + Date.now(), { cache: "no-store" });
    if (!res.ok) throw new Error("feed " + res.status);
    const data = await res.json();
    state.data = data;
    const gen = $("#generated");
    if (gen) gen.textContent = `更新 ${fmtTime(data.generated_at)} · ${cfg.DISPLAY_TZ_ABBR || data.tz_abbr || ""} · ${data.counts?.bots || 0} 个机器人`;
    const live = $("#livecount");
    if (live) live.textContent = String(data.counts?.live ?? 0);
    renderSide();
  }

  function boot() {
    const title = cfg.TITLE || "机器人活地图";
    document.title = title;
    const brand = $(".brand");
    if (brand) brand.textContent = title;
    const search = $("#search");
    if (search) search.addEventListener("input", () => { state.q = search.value.trim(); renderSide(); });
    load().then(() => requestAnimationFrame(draw)).catch((e) => {
      const gen = $("#generated");
      if (gen) gen.textContent = "加载失败：" + e.message;
    });
    setInterval(() => { load().catch(() => {}); }, cfg.REFRESH_MS || 60000);
  }

  window.BotMap = { boot, state, load, matches, clusterColor, fmtTime, escapeHtml };
  document.addEventListener("DOMContentLoaded", boot);
})();

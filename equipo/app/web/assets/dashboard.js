// Kevin: tablero de triage.
// Lee GET /api/dashboard (server.py → Postgres kevin). Si no hay servidor ni base,
// muestra datos de prueba y lo dice en el indicador de estado.
(() => {
  "use strict";
  const API = "api/dashboard";
  const REFRESH_MS = 5000;
  const PRIOS = ["critico", "alto", "normal", "bajo"];
  const PRIO_LABEL = { critico: "crítico", alto: "alto", normal: "normal", bajo: "bajo", revisar: "revisar" };
  const ORIGEN_LABEL = { llm: "Clasificado por el modelo", humano: "Corregido a mano", sin_ia: "El modelo no respondió" };
  const TZ = "America/Managua";

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const k = (name) => $(`[data-k="${name}"]`);

  const PAGE_SIZE = 20;
  const state = { data: null, casos: null, demo: false, filter: "todos", query: "", pendingOnly: true, page: 1, open: new Set(), editing: new Set() };

  // ---------- util ----------
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtTime = (iso) => new Intl.DateTimeFormat("es-NI", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: TZ }).format(new Date(iso));
  const fmtDay = (iso) => new Intl.DateTimeFormat("es-NI", { day: "numeric", month: "short", timeZone: TZ }).format(new Date(iso));
  const localDay = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(d);
  const localHour = (d) => Number(new Intl.DateTimeFormat("en-US", { hour: "2-digit", hour12: false, timeZone: TZ }).format(d)) % 24;
  const isToday = (iso) => localDay(new Date(iso)) === localDay(new Date());
  const ago = (iso) => {
    const m = Math.round((Date.now() - new Date(iso)) / 60000);
    if (m < 1) return "ahora";
    if (m < 60) return `hace ${m} min`;
    const h = Math.floor(m / 60);
    return h < 24 ? `hace ${h} h` : fmtDay(iso);
  };
  const prioOf = (m) => (m.revisar ? "revisar" : m.prio_final || "revisar");
  const pending = (m) => m.estado !== "cerrado";

  // ---------- datos ----------
  async function load() {
    try {
      const r = await fetch(API, { headers: { accept: "application/json" }, cache: "no-store" });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const d = await r.json();
      state.demo = false;
      return d;
    } catch (e) {
      state.demo = true;
      return state.data && state.data.__demo ? state.data : demoData();
    }
  }

  async function loadCasos() {
    const params = { page: state.page, size: PAGE_SIZE, prio: state.filter, q: state.query.trim(), pendientes: state.pendingOnly };
    if (state.demo) return demoCasos(params);
    try {
      const r = await fetch(`api/casos?${new URLSearchParams(params)}`, { headers: { accept: "application/json" }, cache: "no-store" });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return await r.json();
    } catch (e) {
      return state.casos || { items: [], total: 0, page: 1, size: PAGE_SIZE, conteo: {} };
    }
  }

  // Reloads only the message list (filters, search, paging, after an edit).
  // Filters and page live in the URL so a view survives a reload and can be shared.
  function syncUrl() {
    const u = new URLSearchParams();
    if (state.filter !== "todos") u.set("prio", state.filter);
    if (state.query.trim()) u.set("q", state.query.trim());
    if (!state.pendingOnly) u.set("todos", "1");
    if (state.page > 1) u.set("page", state.page);
    history.replaceState(null, "", u.size ? `?${u}` : location.pathname);
  }
  function readUrl() {
    const u = new URLSearchParams(location.search);
    const f = u.get("prio");
    if (f && $(`[data-f="${CSS.escape(f)}"]`)) state.filter = f;
    state.query = u.get("q") || "";
    state.pendingOnly = u.get("todos") !== "1";
    state.page = Math.max(1, Number(u.get("page")) || 1);
    $$("[data-f]").forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.f === state.filter)));
    $("[data-search]").value = state.query;
    $("[data-pending]").checked = state.pendingOnly;
  }

  let seq = 0;
  async function reloadCasos() {
    const mine = ++seq;
    let c = await loadCasos();
    if (c.items.length === 0 && state.page > 1) {
      state.page = Math.max(1, Math.ceil(c.total / PAGE_SIZE));
      c = await loadCasos();
    }
    if (mine !== seq) return; // a newer search/page request already answered
    state.casos = c;
    syncUrl();
    renderMsgs();
  }

  let refreshing = false;
  async function refresh(manual = false) {
    // Skip a poll while the previous one is still in flight.
    if (refreshing) return;
    refreshing = true;
    const btn = $("[data-refresh]");
    if (manual) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); }
    try {
      state.data = await load();
      // Don't repaint the list under an open edit form; the next refresh catches up.
      const editing = state.editing.size > 0;
      if (!editing) state.casos = await loadCasos();
      render(!editing);
    } finally {
      refreshing = false;
      if (manual) { btn.disabled = false; setTimeout(() => btn.removeAttribute("aria-busy"), 600); }
    }
  }

  async function send(url, method, body) {
    const r = await fetch(url, { method, headers: { "content-type": "application/json", accept: "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `HTTP ${r.status}`);
    return r.json();
  }

  // ---------- render ----------
  function render(withMsgs = true) {
    const d = state.data;
    const status = $("[data-status]");
    status.classList.toggle("is-demo", state.demo);
    status.textContent = state.demo
      ? "Sin conexión con el servidor: datos de prueba. Inicia server.py para ver la base real."
      : `Actualizado a las ${fmtTime(d.generado || new Date().toISOString())}`;
    $("[data-today]").textContent = new Intl.DateTimeFormat("es-NI", { weekday: "long", day: "numeric", month: "long", timeZone: TZ }).format(new Date());

    // KPI: solicitudes hoy
    k("hoy").textContent = d.hoy;
    const diff = d.hoy - (d.ayer_misma_hora ?? 0);
    k("hoy-ctx").innerHTML = d.ayer_misma_hora == null
      ? "&nbsp;"
      : `<b class="${diff >= 0 ? "up" : "down"}">${diff >= 0 ? "+" : "−"}${Math.abs(diff)}</b> frente a ayer a esta hora (${d.ayer_misma_hora})`;

    // KPI: críticos
    const pend = d.pendientes || {};
    const crit = pend.critico || 0;
    k("criticos").textContent = crit;
    $("[data-crit]").classList.toggle("is-on", crit > 0);
    const oldest = d.critico_mas_antiguo;
    k("criticos-ctx").innerHTML = crit === 0 ? "Ningún crítico abierto" : oldest ? `El más antiguo entró <b>${ago(oldest)}</b>` : "&nbsp;";

    // KPI: otros pendientes
    const others = ["alto", "normal", "bajo"];
    const sinClas = pend.sin_clasificar || 0;
    const totalOthers = others.reduce((s, p) => s + (pend[p] || 0), 0) + sinClas;
    k("otros").textContent = totalOthers;
    const parts = others.map((p) => ({ p, n: pend[p] || 0 }));
    if (sinClas) parts.push({ p: "revisar", n: sinClas, label: "sin clasificar" });
    k("stack").innerHTML = parts.filter((x) => x.n).map((x) => `<span style="--c:var(--p-${x.p});flex-grow:${x.n}"></span>`).join("");
    k("legend").innerHTML = parts.map((x) => `<li><i style="--c:var(--p-${x.p})"></i>${esc(x.label || PRIO_LABEL[x.p])} <b>${x.n}</b></li>`).join("");

    k("revisar").textContent = d.revisar || 0;

    renderHours(d.por_hora || []);
    renderLoad(d.carga || []);
    if (withMsgs) renderMsgs();
    renderNotes(d.notificaciones || []);
  }

  function renderHours(rows) {
    const byH = new Array(24).fill(0);
    rows.forEach((r) => (byH[r.h] = r.n));
    const max = Math.max(1, ...byH);
    const now = localHour(new Date());
    const peak = byH.indexOf(Math.max(...byH));
    const el = $("[data-hours]");
    el.setAttribute("aria-label", "Solicitudes por hora hoy: " + byH.map((n, h) => (n ? `${h}h ${n}` : null)).filter(Boolean).join(", "));
    el.innerHTML = byH.map((n, h) => {
      const pct = (n / max) * 100;
      const cls = ["bar", h === now && "is-now", n && h === peak && "is-peak", !n && "is-empty"].filter(Boolean).join(" ");
      return `<div class="${cls}" style="--h:${pct}%" title="${String(h).padStart(2, "0")}:00 · ${n} solicitudes"><b>${n || ""}</b><i style="height:${pct}%"></i><span>${String(h).padStart(2, "0")}</span></div>`;
    }).join("");
    $("[data-hours-table]").innerHTML = byH.map((n, h) => (n ? `<tr><td>${String(h).padStart(2, "0")}:00</td><td>${n}</td></tr>` : "")).join("") || `<tr><td colspan="2">Sin solicitudes hoy</td></tr>`;
  }

  function renderLoad(rows) {
    const max = Math.max(1, ...rows.map((r) => r.pendientes));
    $("[data-load]").innerHTML = rows.length
      ? rows.slice().sort((a, b) => b.pendientes - a.pendientes).map((r) =>
          `<li class="${r.pendientes === max && max > 0 ? "is-max" : ""}"><b>${esc(r.nombre)}</b><span class="n">${r.pendientes}</span><span class="track"><i style="width:${(r.pendientes / max) * 100}%"></i></span></li>`
        ).join("")
      : `<li class="empty">Sin empleados activos</li>`;
  }

  const ESTADO_LABEL = { nuevo: "nuevo", asignado: "asignado", en_progreso: "en progreso", cerrado: "atendido" };

  function editForm(m) {
    const cat = state.data.catalogos || { prioridades: PRIOS, categorias: [] };
    const opts = (list, cur, label = (x) => x) =>
      list.map((x) => `<option value="${esc(x)}"${x === cur ? " selected" : ""}>${esc(label(x))}</option>`).join("");
    return `<form class="edit" data-form="${m.id}">
      <label><span>Prioridad</span><select name="prio" required>${opts(cat.prioridades, m.prio_final, (x) => PRIO_LABEL[x] || x)}</select></label>
      <label><span>Categoría</span><select name="categoria" required>${opts(cat.categorias, m.categoria_final)}</select></label>
      <label class="edit__wide"><span>Resumen</span><textarea name="resumen" rows="2" maxlength="2000">${esc(m.resumen)}</textarea></label>
      <label class="edit__wide"><span>Motivo</span><textarea name="motivo" rows="2" maxlength="2000">${esc(m.motivo)}</textarea></label>
      <div class="edit__actions">
        <button class="btn" type="submit">Guardar corrección</button>
        <button class="btn btn--glass" type="button" data-cancel="${m.id}">Cancelar</button>
        <span class="edit__err" role="alert"></span>
      </div>
    </form>`;
  }

  function renderMsgs() {
    const c = state.casos || { items: [], total: 0, page: 1, size: PAGE_SIZE, conteo: {} };
    $$("[data-n]").forEach((s) => (s.textContent = c.conteo[s.dataset.n] || 0));
    const pages = Math.max(1, Math.ceil(c.total / c.size));
    $("[data-count]").textContent = `${c.total} ${c.total === 1 ? "mensaje" : "mensajes"}`;
    const pager = $("[data-pager]");
    pager.hidden = c.total <= c.size;
    pager.innerHTML = `<button class="btn btn--glass" type="button" data-page="${c.page - 1}"${c.page <= 1 ? " disabled" : ""}>Anterior</button>
      <span class="label">Página ${c.page} de ${pages}</span>
      <button class="btn btn--glass" type="button" data-page="${c.page + 1}"${c.page >= pages ? " disabled" : ""}>Siguiente</button>`;

    const ul = $("[data-msgs]");
    if (!c.items.length) {
      ul.innerHTML = `<li class="empty">Ningún mensaje coincide. Prueba con “Todos”, desmarca “Solo pendientes” o borra la búsqueda.</li>`;
      return;
    }
    ul.innerHTML = c.items.map((m) => {
      const p = prioOf(m);
      const open = state.open.has(m.id);
      const editing = state.editing.has(m.id);
      return `<li class="msg msg--${p}${open ? " is-open" : ""}${pending(m) ? "" : " is-done"}">
        <button type="button" class="msg__row" data-open="${m.id}" aria-expanded="${open}" aria-controls="m${m.id}">
          <span class="prio prio--${p}">${PRIO_LABEL[p]}</span>
          <span class="msg__main"><b>${esc(m.cliente)}</b><span>${esc(m.asunto)}</span></span>
          <span class="msg__who"><b>${esc(m.asignado || "Sin asignar")}</b>${esc(ESTADO_LABEL[m.estado] || m.estado)}</span>
          <time class="msg__time" datetime="${esc(m.creado)}">${isToday(m.creado) ? fmtTime(m.creado) : fmtDay(m.creado)}</time>
        </button>
        <div class="msg__detail" id="m${m.id}"><div>
          <p>${esc(m.descripcion)}</p>
          ${m.resumen || m.motivo ? `<div class="msg__ai"><em>${esc(ORIGEN_LABEL[m.origen] || "Clasificación")}</em>${m.resumen ? `<span>${esc(m.resumen)}</span>` : ""}${m.motivo ? `<span class="msg__why">${esc(m.motivo)}</span>` : ""}</div>` : ""}
          <dl class="msg__meta">
            <div><dt>Caso</dt><dd>#${m.id}</dd></div>
            <div><dt>Correo</dt><dd>${esc(m.correo)}</dd></div>
            <div><dt>Categoría</dt><dd>${esc(m.categoria_final || "—")}</dd></div>
            <div><dt>Entró</dt><dd>${fmtDay(m.creado)} ${fmtTime(m.creado)}</dd></div>
          </dl>
          <div class="msg__actions">
            <button class="btn${pending(m) ? "" : " btn--glass"}" type="button" data-estado="${m.id}" data-atendido="${pending(m)}">${pending(m) ? "Marcar atendido" : "Marcar pendiente"}</button>
            ${editing ? "" : `<button class="btn btn--glass" type="button" data-edit="${m.id}">Corregir clasificación</button>`}
          </div>
          ${editing ? editForm(m) : ""}
        </div></div>
      </li>`;
    }).join("");
  }

  function renderNotes(rows) {
    $("[data-notes-count]").textContent = rows.length ? `${rows.length} sin leer` : "Todo al día";
    $("[data-notes]").innerHTML = rows.length
      ? rows.map((n) => `<li class="note note--${esc(n.tipo)}">
          <p>${esc(n.mensaje)}</p>
          <small>${esc(n.para || "Todo el equipo")}, ${ago(n.creada)}</small>
          <button type="button" data-read="${n.id}" >Marcar leída</button>
        </li>`).join("")
      : `<li class="empty">No hay notificaciones pendientes.</li>`;
  }

  // ---------- eventos ----------
  $("[data-filters]").addEventListener("click", (e) => {
    const b = e.target.closest("[data-f]");
    if (!b) return;
    state.filter = b.dataset.f;
    $$("[data-f]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    state.page = 1;
    reloadCasos();
  });
  $("[data-pending]").addEventListener("change", (e) => { state.pendingOnly = e.target.checked; state.page = 1; reloadCasos(); });
  let searchTimer;
  $("[data-search]").addEventListener("input", (e) => {
    state.query = e.target.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { state.page = 1; reloadCasos(); }, 250);
  });
  $("[data-pager]").addEventListener("click", (e) => {
    const b = e.target.closest("[data-page]");
    if (!b || b.disabled) return;
    state.page = Number(b.dataset.page);
    reloadCasos().then(() => ($("[data-msgs]").scrollTop = 0));
  });

  // After a change: KPIs and the list both move.
  async function afterChange() {
    state.data = await load();
    render(false);
    await reloadCasos();
  }

  $("[data-msgs]").addEventListener("click", async (e) => {
    const open = e.target.closest("[data-open]");
    if (open) {
      const id = Number(open.dataset.open);
      state.open.has(id) ? state.open.delete(id) : state.open.add(id);
      open.parentElement.classList.toggle("is-open");
      open.setAttribute("aria-expanded", String(state.open.has(id)));
      return;
    }
    const est = e.target.closest("[data-estado]");
    if (est) {
      const id = Number(est.dataset.estado);
      const atendido = est.dataset.atendido === "true";
      est.disabled = true;
      try {
        if (state.demo) demoUpdate(id, { estado: atendido ? "cerrado" : "asignado" });
        else await send(`api/casos/${id}/estado`, "POST", { atendido });
      } catch { est.disabled = false; est.textContent = "Reintentar"; return; }
      await afterChange();
      return;
    }
    const edit = e.target.closest("[data-edit]");
    if (edit) {
      state.editing.add(Number(edit.dataset.edit));
      renderMsgs();
      $(`[data-form="${edit.dataset.edit}"] select`)?.focus();
      return;
    }
    const cancel = e.target.closest("[data-cancel]");
    if (cancel) { state.editing.delete(Number(cancel.dataset.cancel)); renderMsgs(); }
  });
  $("[data-msgs]").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target;
    const id = Number(form.dataset.form);
    const body = Object.fromEntries(new FormData(form));
    const btn = form.querySelector("[type=submit]");
    btn.disabled = true;
    try {
      if (state.demo) demoUpdate(id, { prio_final: body.prio, categoria_final: body.categoria, resumen: body.resumen, motivo: body.motivo, origen: "humano", revisar: false });
      else await send(`api/casos/${id}/clasificacion`, "PUT", body);
    } catch (err) {
      btn.disabled = false;
      form.querySelector(".edit__err").textContent = `No se guardó: ${err.message}`;
      return;
    }
    state.editing.delete(id);
    await afterChange();
  });
  $("[data-notes]").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-read]");
    if (!b) return;
    const id = Number(b.dataset.read);
    b.disabled = true;
    if (!state.demo) {
      try {
        const r = await fetch(`api/notificaciones/${id}/leida`, { method: "POST" });
        if (!r.ok) throw new Error();
      } catch { b.disabled = false; b.textContent = "Reintentar"; return; }
    }
    state.data.notificaciones = state.data.notificaciones.filter((n) => n.id !== id);
    const li = b.closest(".note");
    li.classList.add("is-leaving");
    setTimeout(() => renderNotes(state.data.notificaciones), 200);
  });
  $("[data-refresh]").addEventListener("click", () => refresh(true));

  let timer = setInterval(refresh, REFRESH_MS);
  document.addEventListener("visibilitychange", () => {
    clearInterval(timer);
    if (!document.hidden) { refresh(); timer = setInterval(refresh, REFRESH_MS); }
  });
  readUrl();
  refresh();

  // ---------- demostración ----------
  function demoData() {
    const now = Date.now();
    const empleados = ["Ana Mendoza", "Carlos Rivas", "Lucía Pérez", "Marvin Ortega", "Sofía Castillo"];
    const base = [
      ["Transportes Sandino", "No podemos facturar", "No podemos facturar desde las 8am, hay camiones esperando en el portón.", "critico", "facturacion", "La facturación está detenida y hay operación esperando."],
      ["Agroexport León", "ERP sin acceso en cierre", "Contabilidad no puede entrar al ERP y hoy cerramos mes.", "critico", "accesos", "Bloquea el cierre contable del día."],
      ["Clínica San Rafael", "Correo sospechoso con adjunto", "Tres personas abrieron un correo con un .zip que pedía su contraseña.", "critico", "seguridad", "Posible robo de credenciales."],
      ["Ferretería El Clavo", "Impresora fiscal caja 2", "La impresora fiscal de caja 2 no responde, estamos usando caja 1.", "alto", "infraestructura", "Afecta las ventas pero hay otra caja."],
      ["Supermercado La Colonia Sur", "Reporte de ventas vacío", "El reporte diario de ventas sale en blanco para todas las sucursales.", "alto", "reportes", "Varias sucursales sin reporte, hay alternativa manual."],
      ["Hotel Granada Real", "Wi-Fi lento en lobby", "Los huéspedes se quejan de que el Wi-Fi del lobby está lento desde ayer.", "alto", "infraestructura", "Afecta a muchos usuarios."],
      ["Óptica Visión", "Outlook pide contraseña", "Mi Outlook pide la contraseña cada rato.", "normal", "soporte", "Problema de una sola persona."],
      ["Farmacia Médica Norte", "Error al exportar PDF", "Cuando exporto la factura a PDF sale cortada a la derecha.", "normal", "facturacion", "Puntual, tiene alternativa."],
      ["Colegio Pinolero", "Cambiar firma de correo", "Quiero actualizar la firma del correo con el nuevo logo.", "normal", "soporte", "Puede esperar unas horas."],
      ["Distribuidora Masaya", "Usuario nueva cajera", "Necesito un usuario para la nueva cajera.", "bajo", "accesos", "Solicitud rutinaria."],
      ["Constructora Pacífico", "Vencimiento de licencia", "El servidor NO está caído, solo pregunto cuándo vence la licencia.", "bajo", "licencias", "Consulta informativa."],
      ["Café Las Flores", "Cotización de antivirus", "¿Cuánto cuesta renovar el antivirus para 12 equipos?", "bajo", "licencias", "Consulta comercial."],
      ["Taller Hermanos Ruiz", "asdf urgente!!!", "hola necesito ayuda con lo de siempre", null, null, null],
    ];
    const hourNow = localHour(new Date());
    const mensajes = [];
    let id = 1040;
    const count = 34;
    for (let i = 0; i < count; i++) {
      const t = base[i % base.length];
      const minsAgo = Math.round((i / count) * Math.max(60, (hourNow - 7) * 60)) + (i * 7) % 13;
      const creado = new Date(now - minsAgo * 60000).toISOString();
      const sinIA = t[3] == null;
      const estado = i < 6 ? (i % 3 === 0 ? "nuevo" : "asignado") : ["asignado", "en_progreso", "cerrado", "cerrado"][i % 4];
      mensajes.push({
        id: id--, cliente: t[0], correo: `soporte@${t[0].toLowerCase().normalize("NFD").replace(/[^a-z]/g, "")}.example`,
        asunto: t[1], descripcion: t[2], prio_final: sinIA ? "normal" : t[3], categoria_final: sinIA ? "otro" : t[4],
        resumen: sinIA ? null : t[2].split(",")[0] + ".", motivo: t[5], origen: sinIA ? "sin_ia" : "llm", revisar: sinIA,
        estado, creado, asignado: empleados[i % empleados.length],
      });
    }
    const pend = mensajes.filter(pending);
    const pendientes = {};
    pend.forEach((m) => { if (!m.revisar) pendientes[m.prio_final] = (pendientes[m.prio_final] || 0) + 1; });
    if (pend.some((m) => m.revisar)) pendientes.sin_clasificar = pend.filter((m) => m.revisar).length;
    const hoy = mensajes.filter((m) => isToday(m.creado));
    const por_hora = {};
    hoy.forEach((m) => { const h = localHour(new Date(m.creado)); por_hora[h] = (por_hora[h] || 0) + 1; });
    const carga = empleados.map((nombre) => ({ nombre, pendientes: pend.filter((m) => m.asignado === nombre).length }));
    const notificaciones = mensajes.filter((m) => pending(m) && (m.prio_final === "critico" || m.prio_final === "alto" || m.revisar)).slice(0, 8).map((m, i) => ({
      id: 500 + i, caso_id: m.id,
      tipo: m.revisar ? "sistema" : m.prio_final,
      mensaje: m.revisar ? `Caso #${m.id} sin clasificar, revisar a mano` : `Caso #${m.id} ${m.prio_final === "critico" ? "crítico" : "alto"}: ${m.asunto} (${m.cliente})`,
      para: m.revisar || i % 2 ? null : m.asignado, creada: m.creado,
    }));
    return {
      __demo: true, generado: new Date().toISOString(),
      hoy: hoy.length, ayer_misma_hora: Math.max(0, hoy.length - 5),
      por_hora: Object.entries(por_hora).map(([h, n]) => ({ h: Number(h), n })),
      pendientes, revisar: pend.filter((m) => m.revisar).length, carga, mensajes, notificaciones,
      critico_mas_antiguo: pend.filter((m) => m.prio_final === "critico" && !m.revisar).map((m) => m.creado).sort()[0] ?? null,
      catalogos: { prioridades: PRIOS, categorias: ["accesos", "facturacion", "infraestructura", "licencias", "otro", "reportes", "seguridad", "soporte"] },
    };
  }

  // Same filtering, order and paging as GET /api/casos, over the demo data.
  function demoCasos(p) {
    const rank = { critico: 0, revisar: 1, alto: 2, normal: 3, bajo: 4 };
    const q = p.q.toLowerCase();
    const base = state.data.mensajes.filter((m) => (!p.pendientes || pending(m))
      && (!q || `${m.cliente} ${m.asunto} ${m.correo} ${m.descripcion}`.toLowerCase().includes(q)));
    const conteo = { todos: base.length };
    base.forEach((m) => (conteo[prioOf(m)] = (conteo[prioOf(m)] || 0) + 1));
    const list = base.filter((m) => p.prio === "todos" || prioOf(m) === p.prio).sort((a, b) =>
      (pending(b) - pending(a)) || (pending(a) ? rank[prioOf(a)] - rank[prioOf(b)] : 0) || new Date(b.creado) - new Date(a.creado));
    return { items: list.slice((p.page - 1) * p.size, p.page * p.size), total: list.length, page: p.page, size: p.size, conteo };
  }
  const demoUpdate = (id, patch) => Object.assign(state.data.mensajes.find((m) => m.id === id), patch);
})();

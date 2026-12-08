"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const roles = ["obc", "pl"];
const phases = ["MIL", "SIL", "HIL"];
const roleName = { obc: "OBC", pl: "Carga útil" };
const kindNames = {
  model: "UPPAAL", create: "CREATE", code: "Código C/C++", sketch: "Sketch Arduino",
  library: "Biblioteca", guide: "Guia", script: "Roteiro", log: "Log",
};

const state = {
  info: null, project: null, view: "bench", ports: [], cursor: 0, panels: {}, ui: {},
  eventView: {}, busy: false, generation: 0, artifactFilter: "all", runFilter: "all",
  logRun: "", closing: false,
};

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

function button(text, action, cls = "text-button", value = "") {
  const el = node("button", text, "button " + cls);
  el.type = "button";
  el.dataset.action = action;
  if (value) el.dataset.value = value;
  return el;
}

function link(text, url) {
  const el = node("a", text, "button text-button");
  el.href = url;
  el.download = "";
  return el;
}

function pill(text, cls = "") {
  return node("span", text, "pill " + cls);
}

function option(value, label) {
  const item = node("option", label);
  item.value = value;
  return item;
}

function fill(select, options, picked = select.value) {
  select.replaceChildren(...options.map(([value, label]) => option(value, label)));
  if (options.some(([value]) => value === String(picked))) {
    select.value = picked;
  }
}

function updateText(el, value) {
  if (el.textContent !== value) el.textContent = value;
}

function roleOptions() {
  return roles.map(role => [role, roleName[role]]);
}

function localDate(iso) {
  return new Date(iso).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function shortRun(run) {
  return run.phase + " · " + run.case;
}

function runOptions() {
  return [...state.project.runs].reverse().map(run => [run.id, shortRun(run) + " · " + localDate(run.created)]);
}

function path(part = "") {
  return "/api/project/" + state.project.id + part;
}

function artifactLink(id) {
  return path("/artifact/" + id);
}

function activeRun() {
  return state.project?.runs.find(run => run.id === state.project.activeRun);
}

function artifact(id) {
  return state.project?.artifacts.find(item => item.id === id);
}

async function api(url, body) {
  const init = { cache: "no-store" };
  if (body !== undefined) {
    init.method = "POST";
    init.headers = { "X-SATS-Token": state.info.token };
    if (body instanceof FormData) {
      init.body = body;
    } else {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
  }
  let response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new Error("O aplicativo local está indisponível.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Não foi possível completar a operação.");
  return data;
}

let toastTimer;
function toast(message, { error = false, url } = {}) {
  const area = $("#toast");
  area.replaceChildren(document.createTextNode(message));
  if (url) area.append(link("Baixar", url));
  area.classList.toggle("error", error);
  area.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { area.hidden = true; }, url ? 11000 : 6500);
}

function notice(message = "") {
  const el = $("#main-notice");
  el.hidden = !message;
  updateText(el, message);
}

function renderProjectSelect() {
  const select = $("#project-select");
  if (!state.info.projects.length) {
    fill(select, [["", "Nenhum projeto"]], "");
    select.disabled = true;
    return;
  }
  select.disabled = false;
  fill(select, state.info.projects.map(p => [p.id, p.name]), state.project?.id || state.info.active);
}

function selectView(view) {
  state.view = view;
  const visible = state.project || view === "help" ? view : "empty";
  for (const section of $$("main > section")) section.hidden = section.id !== "view-" + visible;
  for (const nav of $$(".nav-item[data-view]")) {
    if (nav.dataset.view === view) nav.setAttribute("aria-current", "page");
    else nav.removeAttribute("aria-current");
  }
  if (visible === "files") renderArtifacts();
  if (visible === "runs") renderRuns();
  if (visible === "firmware") renderFirmware();
}

function updateProject(project, replaceContext = false) {
  const changed = replaceContext || state.project?.id !== project.id ||
    state.project.activeRun !== project.activeRun;
  state.project = project;
  if (changed) {
    state.generation++;
    state.cursor = 0;
    state.panels = {};
    state.eventView = {};
    for (const role of roles) state.eventView[role] = { items: [], cutoff: 0, cleared: false };
    notice();
    for (const role of roles) {
      state.ui[role].form.reset();
    }
  }
  renderProjectSelect();
  renderBench(changed);
  selectView(state.view);
}

async function refreshProject() {
  if (!state.project) return;
  const id = state.project.id;
  const generation = state.generation;
  const project = await api(path());
  if (state.project.id === id && state.generation === generation) updateProject(project);
}

function connectState() {
  return roles.some(role => state.panels[role]?.connected);
}

function canSwitch(question) {
  return !connectState() || window.confirm(question);
}

async function activate(id) {
  if (state.project?.id === id) return;
  if (!canSwitch("Trocar de projeto e desconectar os monitores atuais?")) {
    renderProjectSelect();
    return;
  }
  try {
    const p = await api("/api/project/" + id + "/activate", { disconnect: true });
    state.info.active = p.id;
    state.artifactFilter = "all";
    state.logRun = "";
    state.view = "bench";
    updateProject(p, true);
    await refreshPorts();
  } catch (err) {
    renderProjectSelect();
    throw err;
  }
}

async function createProject(data) {
  const result = await api("/api/project", data);
  state.info.projects = result.projects;
  state.info.active = result.active;
  if (result.active === result.project.id) {
    state.view = "bench";
    state.artifactFilter = "all";
    state.logRun = "";
    updateProject(result.project, true);
  } else {
    renderProjectSelect();
    await activate(result.project.id);
  }
}

function makePanel(role) {
  const panel = $("#panel-template").content.firstElementChild.cloneNode(true);
  panel.dataset.role = role;
  $(".panel-chip", panel).textContent = role.toUpperCase();
  $(".panel-description", panel).textContent = role === "obc" ? "Computador de bordo" : "Carga útil";
  $(".terminal", panel).setAttribute("aria-label", "Console serial de " + roleName[role]);
  const elements = Object.fromEntries($$("[data-field]", panel).map(el => [el.dataset.field, el]));
  const form = $(".command-form", panel);
  const ui = {
    panel, fields: elements, form, log: $(".terminal", panel), output: $(".terminal-lines", panel),
    placeholder: $(".terminal-placeholder", panel), count: $(".terminal-count", panel),
    connect: $(".connect", panel), reset: $(".reset-button", panel), send: $(".send-button", panel),
    error: $(".panel-error", panel), status: $(".panel-status", panel), pending: false,
  };
  fill(elements.baud, state.info.baudRates.map(v => [String(v), String(v)]), "115200");
  for (const field of Object.values(elements)) {
    field.addEventListener("change", () => runAction(() => panelAction(role, "configure", { config: panelConfig(role) })));
  }
  ui.connect.addEventListener("click", () => runAction(() => {
    const connected = state.panels[role]?.connected;
    return panelAction(role, connected ? "disconnect" : "connect", connected ? {} : { config: panelConfig(role) });
  }));
  ui.reset.addEventListener("click", () => runAction(() => panelAction(role, "reset")));
  $(".clear-button", panel).addEventListener("click", () => runAction(async () => {
    const result = await panelAction(role, "clear");
    if (!result) return;
    const remaining = state.eventView[role].items.filter(event => event.seq > result.cursor);
    state.eventView[role] = { items: remaining, cutoff: result.cursor, cleared: true };
    renderConsole(role);
  }));
  $(".save-button", panel).addEventListener("click", () => saveLogDialog(role));
  form.addEventListener("submit", event => {
    event.preventDefault();
    runAction(async () => {
      const input = form.elements.command;
      const result = await panelAction(role, "send", { text: input.value });
      if (result) {
        input.value = "";
        if (!input.disabled) input.focus();
      }
    });
  });
  $("#panels").append(panel);
  return ui;
}

function panelConfig(role) {
  const f = state.ui[role].fields;
  return {
    name: state.project.panels[role].name, port: f.port.value, baud: Number(f.baud.value),
    timestamp: f.timestamp.checked, lines: f.lines.checked, ending: f.ending.value,
  };
}

function realPortOptions(selected, otherRole = "") {
  const list = [["", state.ports.length ? "Selecione a porta" : "Nenhuma porta detectada"]];
  for (const port of state.ports) {
    const otherPort = otherRole && state.panels[otherRole]?.port;
    list.push([port, port + (port === otherPort ? " · em uso" : "")]);
  }
  if (selected && !state.ports.includes(selected) && !selected.startsWith("SIM-")) {
    list.push([selected, selected + " · não detectada"]);
  }
  return list;
}

function refreshPanelPort(role) {
  const config = state.project.panels[role];
  const status = state.panels[role] || {};
  const other = role === "obc" ? "pl" : "obc";
  if (activeRun().mode === "sim") {
    const virtual = "SIM-" + role.toUpperCase();
    fill(state.ui[role].fields.port, [[virtual, virtual]], virtual);
  } else {
    const selected = status.port || config.port;
    fill(state.ui[role].fields.port, realPortOptions(selected, other), selected);
  }
}

function renderBench(resetConsole = false) {
  if (!state.project) return;
  const p = state.project;
  const run = activeRun();
  updateText($("#bench-title"), p.title);
  document.title = p.title + " · SATS Testbed";
  const mode = $("#bench-mode");
  mode.className = "pill " + run.mode;
  mode.textContent = run.mode === "sim" ? "Simulação" : "Portas seriais";
  fill($("#bench-run"), [...p.runs].reverse().map(item => [
    item.id, shortRun(item) + (p.runs.some(other => other.id !== item.id && shortRun(other) === shortRun(item)) ? " · " + item.id.slice(0, 6) : ""),
  ]), p.activeRun);
  $("#bench-run").title = shortRun(run) + " · " + localDate(run.created);
  $("#demo-banner").hidden = run.mode !== "sim";
  updateText($("#bench-foot-note"), run.mode === "sim"
    ? "Eventos simulados. O relógio do computador marca a captura."
    : "Os timestamps seguem o relógio do computador.");
  for (const role of roles) {
    const ui = state.ui[role];
    const c = p.panels[role];
    updateText($("h3", ui.panel), c.name);
    ui.log.setAttribute("aria-label", "Console serial de " + c.name);
    refreshPanelPort(role);
    ui.fields.baud.value = String(c.baud);
    ui.fields.timestamp.checked = c.timestamp;
    ui.fields.lines.checked = c.lines;
    ui.fields.ending.value = c.ending;
    if (resetConsole) renderConsole(role);
  }
  renderStatus();
}

function renderStatus() {
  const run = activeRun();
  if (!run) return;
  for (const role of roles) {
    const s = state.panels[role] || {};
    const ui = state.ui[role];
    let current = ["Desconectado", ""];
    if (s.error) current = ["Erro na porta", "fail"];
    if (s.connected) current = ["Conectado", "ok"];
    if (s.starting) current = ["Inicializando", "wait"];
    if (s.uploading) current = ["Gravando", "wait"];
    ui.status.className = "pill panel-status " + current[1];
    updateText($(".status-text", ui.status), current[0]);
    const blocked = ui.pending || !!s.uploading;
    ui.fields.port.disabled = blocked || !!s.connected || run.mode === "sim";
    ui.fields.baud.disabled = blocked || !!s.connected;
    ui.fields.timestamp.disabled = blocked;
    ui.fields.lines.disabled = blocked;
    ui.fields.ending.disabled = blocked;
    ui.connect.disabled = blocked || (!s.connected && run.mode === "real" && !ui.fields.port.value);
    updateText(ui.connect, s.connected ? "Desconectar" : "Conectar");
    ui.reset.disabled = blocked || !s.connected || !!s.starting;
    ui.send.disabled = blocked || !s.connected || !!s.starting;
    ui.form.elements.command.disabled = !s.connected || !!s.uploading;
    ui.error.hidden = !s.error;
    updateText(ui.error, s.error || "");
  }
  const demo = $('[data-action="connect-demo"]');
  const all = roles.every(role => state.panels[role]?.connected);
  demo.disabled = all || roles.some(role => state.ui[role].pending);
  updateText(demo, all ? "Simulação conectada" : "Conectar simulação");
}

function briefTime(event) {
  return event.time.slice(11, 23);
}

function textWithBreaks(text) {
  return text.replaceAll("\r", "\\r").replaceAll("\n", "\\n");
}

function bytes(event) {
  return Uint8Array.from(atob(event.data || ""), char => char.charCodeAt(0));
}

function row(event, message, showTimestamp) {
  const line = node("div", undefined, "line " + event.kind.toLowerCase());
  if (showTimestamp) line.append(node("span", briefTime(event), "timestamp"));
  line.append(node("span", event.kind === "SYS" ? "•" : event.kind, "direction"));
  line.append(node("span", message, "message"));
  if (message.startsWith("RESULTADO")) line.classList.add("result");
  return line;
}

function lineElements(events, showTimestamp) {
  const frag = document.createDocumentFragment();
  let decoder = new TextDecoder();
  let message = null;
  let afterCR = false;
  for (const event of events) {
    if (event.kind !== "RX") {
      const detail = event.kind === "TX" ? textWithBreaks(new TextDecoder().decode(bytes(event))) : event.message;
      frag.append(row(event, detail, showTimestamp));
      if (event.kind === "SYS" && /porta.*(fechada|desconectada|aberta|liberada)|reconexão|canal simulado|troca de/i.test(detail)) {
        decoder = new TextDecoder();
        message = null;
        afterCR = false;
      }
      continue;
    }
    const data = decoder.decode(bytes(event), { stream: true });
    for (const part of data.split(/([\r\n])/)) {
      if (!part) continue;
      if (afterCR && part === "\n") {
        afterCR = false;
        continue;
      }
      afterCR = false;
      if (message === null) {
        const el = row(event, "", showTimestamp);
        frag.append(el);
        message = { el, content: $(".message", el) };
      }
      if (part === "\n" || part === "\r") {
        afterCR = part === "\r";
        message = null;
      } else {
        message.content.append(document.createTextNode(part));
        if (message.content.textContent.startsWith("RESULTADO")) message.el.classList.add("result");
      }
    }
  }
  return frag;
}

function rawElements(events, showTimestamp) {
  const frag = document.createDocumentFragment();
  let decoder = new TextDecoder();
  let continuous = null;
  for (const event of events) {
    if (event.kind !== "RX") {
      const detail = event.kind === "TX" ? textWithBreaks(new TextDecoder().decode(bytes(event))) : event.message;
      frag.append(row(event, detail, showTimestamp));
      continuous = null;
      if (event.kind === "SYS") decoder = new TextDecoder();
      continue;
    }
    const text = decoder.decode(bytes(event), { stream: true });
    if (!text) continue;
    if (!continuous) {
      continuous = node("div", undefined, "raw");
      frag.append(continuous);
    }
    if (showTimestamp) continuous.append(node("span", briefTime(event), "timestamp"));
    continuous.append(node("span", text, text.startsWith("RESULTADO") ? "result" : ""));
  }
  return frag;
}

function renderConsole(role) {
  const config = state.project.panels[role];
  const view = state.eventView[role];
  const ui = state.ui[role];
  const offset = ui.log.scrollTop;
  const bottom = ui.log.scrollHeight - ui.log.clientHeight - offset <= 26;
  ui.placeholder.hidden = view.items.length > 0;
  if (!view.items.length) {
    const label = view.cleared ? "Monitor limpo" : "Aguardando conexão";
    updateText($("p", ui.placeholder), label);
  }
  const results = config.lines ? lineElements(view.items, config.timestamp) : rawElements(view.items, config.timestamp);
  ui.output.replaceChildren(results);
  const count = config.lines ? ui.output.childElementCount : view.items.length;
  updateText(ui.count, count === 1 ? "1 registro" : count + " registros");
  ui.log.scrollTop = bottom ? ui.log.scrollHeight : offset;
}

function receive(events) {
  const changed = new Set();
  for (const event of events) {
    const view = state.eventView[event.role];
    if (!view || event.seq <= view.cutoff) continue;
    view.items.push(event);
    if (view.items.length > 650) view.items.splice(0, 100);
    changed.add(event.role);
  }
  for (const role of changed) renderConsole(role);
}

async function panelAction(role, action, extra = {}) {
  const ui = state.ui[role];
  if (ui.pending) return null;
  const generation = state.generation;
  ui.pending = true;
  renderStatus();
  try {
    const result = await api(path("/panel/" + role), { action, ...extra });
    if (generation !== state.generation) return null;
    const previous = state.project.panels[role];
    state.project.panels[role] = result.config;
    state.panels = result.panels;
    if (previous.timestamp !== result.config.timestamp || previous.lines !== result.config.lines) {
      renderConsole(role);
    }
    if (action === "configure") refreshPanelPort(role);
    return result;
  } catch (error) {
    if (generation === state.generation) renderBench();
    throw error;
  } finally {
    ui.pending = false;
    renderStatus();
  }
}

async function poll() {
  while (!state.closing) {
    if (state.project) {
      const generation = state.generation;
      const run = state.project.activeRun;
      const url = path("/bench?run=" + run + "&after=" + state.cursor);
      try {
        const snapshot = await api(url);
        if (state.generation === generation && snapshot.run !== run) {
          await refreshProject();
        } else if (state.generation === generation) {
          const wasBusy = state.busy;
          state.busy = snapshot.busy;
          state.panels = snapshot.panels;
          state.cursor = snapshot.cursor;
          renderStatus();
          receive(snapshot.events);
          notice(snapshot.warning || (snapshot.trimmed ? "O console mostra a captura recente. O TXT exporta a execução completa." : ""));
          if (wasBusy !== state.busy) await refreshProject();
        }
      } catch (err) {
        if (!state.closing && state.generation === generation) notice(err.message);
      }
    }
    await new Promise(resolve => setTimeout(resolve, 310));
  }
}

async function refreshPorts(showToast = false) {
  try {
    state.ports = await api("/api/ports");
    if (state.project) {
      for (const role of roles) refreshPanelPort(role);
      renderStatus();
      if (state.view === "firmware") renderUploadPorts();
    }
    if (showToast) toast(state.ports.length ? "Portas disponíveis atualizadas." : "Nenhuma porta serial detectada.");
  } catch (err) {
    if (showToast) throw err;
  }
}

function renderFilter(root, values, selected, action) {
  const items = values.map(([value, label]) => {
    const b = button(label, action, "filter", value);
    b.setAttribute("aria-pressed", String(value === selected));
    return b;
  });
  root.replaceChildren(...items);
}

function tableInto(target, columns, records, empty) {
  if (!records.length) {
    target.replaceChildren(node("p", empty, "empty-table"));
    return;
  }
  const holder = node("div", undefined, "table-scroll");
  const table = node("table");
  const th = node("tr");
  for (const column of columns) {
    const cell = node("th", column);
    cell.scope = "col";
    th.append(cell);
  }
  table.createTHead().append(th);
  const tbody = table.createTBody();
  for (const values of records) {
    const tr = tbody.insertRow();
    for (const value of values) {
      const td = tr.insertCell();
      if (typeof value === "string") td.textContent = value;
      else if (value) td.append(value);
    }
  }
  holder.append(table);
  target.replaceChildren(holder);
}

function itemTitle(title, sub = "") {
  const heading = node("div");
  heading.append(node("strong", title));
  if (sub) heading.append(node("small", sub));
  return heading;
}

function artifactListRows(items) {
  return items.map(item => {
    const context = [];
    if (item.role) context.push(roleName[item.role]);
    if (item.phase) context.push(item.phase);
    if (item.case) context.push(item.case);
    const title = itemTitle(item.name, item.detail || (item.files.length + (item.files.length === 1 ? " arquivo" : " arquivos")));
    if (item.sha256) title.title = "SHA-256 " + item.sha256;
    return [title, kindNames[item.kind], item.revision || "—", context.join(" · ") || "—", link("Baixar", artifactLink(item.id))];
  });
}

function renderArtifacts() {
  const choices = [["all", "Todos"], ...Object.entries(kindNames)];
  renderFilter($("#artifact-filters"), choices, state.artifactFilter, "filter-artifact");
  const items = [...state.project.artifacts].reverse().filter(item =>
    (state.artifactFilter === "all" || item.kind === state.artifactFilter)
      && (!state.logRun || item.run === state.logRun));
  const root = $("#artifact-list");
  tableInto(root, ["Arquivo", "Tipo", "Revisão", "Componente ou ensaio", ""], artifactListRows(items), "Nenhum arquivo nesta seleção.");
  if (state.logRun) {
    const b = button("Mostrar logs de todas as execuções", "filter-artifact", "text-button", "log");
    const wrap = node("div", undefined, "surface-head");
    wrap.append(b);
    root.prepend(wrap);
  }
}

function renderRuns() {
  renderFilter($("#run-filters"), [["all", "Todas"], ...phases.map(value => [value, value])], state.runFilter, "filter-run");
  const runs = [...state.project.runs].reverse().filter(run => state.runFilter === "all" || run.phase === state.runFilter);
  const rows = runs.map(run => {
    const count = state.project.artifacts.filter(item => item.kind === "log" && item.run === run.id).length;
    const selected = run.id === state.project.activeRun;
    const cells = node("div", undefined, "cell-actions");
    cells.append(button("Logs (" + count + ")", "run-logs", "text-button", run.id));
    if (!selected) cells.append(button("Abrir", "select-run", "text-button", run.id));
    const model = artifact(run.model);
    const identifiers = [model ? "Modelo " + model.revision : "", ...roles.map(role => {
      const m = artifact(run.firmware?.[role]);
      return m ? roleName[role] + " " + m.revision : "";
    })].filter(Boolean);
    return [
      itemTitle(run.case, localDate(run.created) + (selected ? " · Ativa" : "") + (identifiers.length ? " · " + identifiers.join(" · ") : "")),
      pill(run.phase, "real"), pill(run.mode === "sim" ? "Simulação" : "Portas seriais", run.mode),
      cells,
    ];
  });
  tableInto($("#run-list"), ["Caso de teste", "Fase", "Fonte da captura", ""], rows, "Nenhuma execução nesta fase.");
  const scripts = [...state.project.artifacts].reverse().filter(item => item.kind === "script" && (state.runFilter === "all" || item.phase === state.runFilter));
  tableInto($("#script-list"), ["Roteiro", "Tipo", "Revisão", "Caso", ""], artifactListRows(scripts), "Nenhum roteiro nesta fase.");
}

function renderUploadPorts() {
  const upload = $("#upload-form");
  const b = state.project.builds.find(item => item.id === upload.elements.build.value);
  const m = b && artifact(b.sketch);
  const existing = upload.elements.port.value;
  const status = m && state.panels[m.role];
  const candidate = status?.port || existing || (m && state.project.panels[m.role].port) || "";
  fill(upload.elements.port, realPortOptions(candidate), candidate);
  upload.elements.port.disabled = activeRun().mode !== "real" || state.busy;
}

function renderFirmware() {
  const cli = state.info.cli;
  const found = !!cli.path && cli.source !== "inválido";
  const banner = $("#cli-banner");
  banner.classList.toggle("warning", !found);
  banner.textContent = found
    ? "Arduino CLI disponível · " + cli.source + " · " + cli.path
    : "Arduino CLI não localizado. Instale o Arduino AVR Boards na Arduino IDE 2 ou informe o caminho em Configurar Arduino CLI.";
  const compile = $("#compile-form");
  const sketches = state.project.artifacts.filter(item => item.kind === "sketch").reverse();
  fill(compile.elements.sketch, [["", "Selecione um sketch"], ...sketches.map(item => [
    item.id, roleName[item.role] + " · " + item.name + " · " + item.revision,
  ])]);
  const checked = new Set($$('input[type="checkbox"]:checked', $("#libraries")).map(input => input.value));
  const libs = state.project.artifacts.filter(item => item.kind === "library");
  $("#libraries").replaceChildren(...libs.map(lib => {
    const label = node("label", undefined, "check");
    const input = node("input");
    input.type = "checkbox";
    input.value = lib.id;
    input.checked = checked.has(lib.id);
    label.append(input, document.createTextNode(lib.name + " · " + lib.revision));
    return label;
  }));
  if (!libs.length) $("#libraries").append(node("p", "Nenhuma biblioteca adicional importada.", "field-note"));
  $('[type="submit"]', compile).disabled = !found || state.busy || !sketches.length;
  const upload = $("#upload-form");
  const builds = [...state.project.builds].reverse();
  const uploads = [...state.project.uploads].reverse();
  const ready = builds.filter(b => b.state === "ok");
  fill(upload.elements.build, [["", "Selecione uma compilação"], ...ready.map(b => {
    const m = artifact(b.sketch);
    return [b.id, m.name + " · " + m.revision + " · " + localDate(b.created)];
  })]);
  renderUploadPorts();
  const simulated = activeRun().mode === "sim";
  upload.elements.build.disabled = state.busy;
  $('[type="submit"]', upload).disabled = !found || state.busy || !ready.length || simulated;
  $("#upload-hint").textContent = simulated
    ? "Abra uma execução com portas seriais para gravar uma placa."
    : "Caso a porta esteja conectada ao painel, o SATS tentará reconectá-la ao terminar.";
  const status = item => pill(item.state === "running" ? "Em andamento" : item.state === "ok" ? "Concluído" : "Falhou",
    item.state === "running" ? "wait" : item.state === "ok" ? "ok" : "fail");
  const jobs = [...builds.map(b => ({ tag: "Compilação", ...b })), ...uploads.map(u => ({ tag: "Gravação", ...u }))];
  jobs.sort((a, b) => new Date(b.created) - new Date(a.created));
  const rows = jobs.map(job => {
    const b = job.tag === "Compilação" ? job : builds.find(item => item.id === job.build);
    const m = artifact(b?.sketch);
    const actions = node("div");
    if (job.state !== "running") {
      if (job.tag === "Gravação") {
        actions.append(link("Relatório", path("/upload/" + job.id)));
      } else {
        actions.append(link("Relatório", path("/build/" + job.id + "/compilacao.txt")));
        for (const file of job.binaries || []) {
          const a = link(file, path("/build/" + job.id + "/" + encodeURIComponent(file)));
          actions.append(a);
        }
      }
    }
    return [
      itemTitle(job.tag + " · " + (m?.name || "Sketch"), localDate(job.created) + " · " + job.message),
      b?.fqbn + (job.port ? " · " + job.port : ""), m?.revision || "—", status(job), actions,
    ];
  });
  tableInto($("#build-list"), ["Operação", "Placa ou porta", "Revisão", "Situação", "Arquivos"], rows, "Nenhuma compilação ou gravação.");
}

const dialog = $("#dialog");
const dialogForm = $("#dialog-form");
let onDialogSubmit;
let submitting = false;

function input(name, value = "", opts = {}) {
  const el = node("input");
  el.name = name;
  el.value = value;
  if (opts.required) el.required = true;
  if (opts.max) el.maxLength = opts.max;
  if (opts.placeholder) el.placeholder = opts.placeholder;
  if (opts.spellcheck === false) el.spellcheck = false;
  return el;
}

function select(name, options, value = "") {
  const el = node("select");
  el.name = name;
  fill(el, options, value);
  return el;
}

function label(text, field) {
  const el = node("label", text);
  field.setAttribute("aria-label", text);
  el.append(field);
  return el;
}

function group(...fields) {
  const el = node("div", undefined, "dialog-fields");
  el.append(...fields);
  return el;
}

function dialogError(message) {
  const alert = $("#dialog-error");
  alert.hidden = !message;
  alert.textContent = message;
}

function showDialog(title, submitLabel, content, onSubmit) {
  $("#dialog-title").textContent = title;
  $("#dialog-submit").textContent = submitLabel;
  $("#dialog-body").replaceChildren(...content);
  onDialogSubmit = onSubmit;
  dialogError("");
  if (!dialog.open) dialog.showModal();
}

dialogForm.addEventListener("submit", async event => {
  event.preventDefault();
  if (submitting) return;
  dialogError("");
  submitting = true;
  $("#dialog-submit").disabled = true;
  $("#dialog-submit").setAttribute("aria-busy", "true");
  try {
    const close = await onDialogSubmit(new FormData(dialogForm));
    if (close !== false && dialog.open) dialog.close();
  } catch (err) {
    dialogError(err.message);
  } finally {
    submitting = false;
    $("#dialog-submit").disabled = false;
    $("#dialog-submit").removeAttribute("aria-busy");
  }
});

dialog.addEventListener("cancel", event => {
  if (submitting) event.preventDefault();
});

function newProjectDialog() {
  showDialog("Novo projeto", "Criar projeto",
    [label("Nome do projeto", input("name", "", { required: true, max: 80, placeholder: "Nome da missão ou do experimento" }))],
    async data => {
      await createProject({name: data.get("name"), demo: false});
      toast("Projeto criado.");
    });
}

function newRunDialog() {
  const run = activeRun();
  const possible = (kind, role = "") => [["", "Sem revisão informada"], ...state.project.artifacts
    .filter(item => item.kind === kind && (!role || item.role === role)).reverse()
    .map(item => [item.id, item.name + " · " + item.revision])];
  const phase = select("phase", phases.map(s => [s, s]), run.phase);
  const source = select("mode", [["real", "Portas seriais"], ["sim", "Simulação da interface"]], run.mode);
  const model = select("model", possible("model"), run.model);
  const content = [
    group(label("Fase", phase), label("Fonte da captura", source)),
    label("Caso de teste", input("case", "", { required: true, max: 120, placeholder: "Ex. Aquisição nominal" })),
    label("Modelo UPPAAL", model),
    group(
      label("Firmware declarado · OBC", select("obc", possible("sketch", "obc"), run.firmware?.obc)),
      label("Firmware declarado · Carga útil", select("pl", possible("sketch", "pl"), run.firmware?.pl)),
    ),
    node("p", "As revisões declaradas acompanham os logs desta execução.", "field-note"),
  ];
  showDialog("Nova execução", "Criar execução", content, async data => {
    if (!canSwitch("Criar uma execução e desconectar os monitores atuais?")) return false;
    const firmware = {};
    for (const role of roles) {
      if (data.get(role)) firmware[role] = data.get(role);
    }
    const p = await api(path("/run"), {
      phase: data.get("phase"), case: data.get("case"), mode: data.get("mode"),
      model: data.get("model"), firmware, disconnect: true,
    });
    state.view = "bench";
    updateProject(p);
    await refreshPorts();
    toast("Execução criada.");
  });
}

async function selectRun(id) {
  if (id === state.project.activeRun) return;
  if (!canSwitch("Trocar de execução e desconectar os monitores atuais?")) {
    $("#bench-run").value = state.project.activeRun;
    return;
  }
  try {
    const project = await api(path("/run/" + id + "/select"), { disconnect: true });
    state.view = "bench";
    updateProject(project);
    await refreshPorts();
  } catch (err) {
    $("#bench-run").value = state.project.activeRun;
    throw err;
  }
}

function editBenchDialog() {
  showDialog("Editar bancada", "Salvar alterações", [
    label("Título da bancada", input("title", state.project.title, { max: 100, required: true })),
    group(...roles.map(role => label("Nome do painel · " + roleName[role],
      input(role, state.project.panels[role].name, { max: 48, required: true })))),
  ], async data => {
    const project = await api(path("/settings"), {
      title: data.get("title"), names: Object.fromEntries(roles.map(role => [role, data.get(role)])),
    });
    updateProject(project);
    toast("Nomes da bancada atualizados.");
  });
}

function saveLogDialog(role) {
  const current = activeRun();
  const labelText = role === "both" ? "Combinado" : state.project.panels[role].name;
  const fileName = current.phase.toLowerCase() + "-" + (role === "both" ? "combinado" : role) + ".txt";
  showDialog("Salvar log " + (role === "both" ? "combinado" : "do painel"), "Salvar log", [
    node("p", shortRun(current) + " · " + labelText, "field-note"),
    label("Nome do arquivo", input("name", fileName, { max: 110, required: true })),
    node("p", "As mensagens anteriores a Limpar e os timestamps ficam no arquivo.", "field-note"),
  ], async data => {
    const log = await api(path("/log"), { role, name: data.get("name") });
    await refreshProject();
    toast("Log salvo na execução.", { url: artifactLink(log.id) });
  });
}

function importDialog(kind = "model") {
  const type = select("kind", Object.entries(kindNames), kind);
  const component = select("role", roleOptions());
  const revision = input("revision", "", { max: 60, placeholder: "Ex. v1.0 ou revisão da equipe" });
  const name = input("name", "", { max: 100, placeholder: "Usa o nome do arquivo se vazio" });
  const phase = select("phase", phases.map(p => [p, p]), state.runFilter !== "all" ? state.runFilter : activeRun().phase);
  const scenario = input("case", "", { max: 120, placeholder: "Ex. Fluxo nominal" });
  const run = select("run", runOptions(), activeRun().id);
  const files = node("input");
  files.type = "file";
  files.multiple = true;
  const folder = node("input");
  folder.type = "file";
  folder.webkitdirectory = true;
  folder.multiple = true;
  const roleField = label("Componente", component);
  const revisionField = label("Revisão", revision);
  const runField = label("Execução vinculada", run);
  const testFields = group(label("Fase", phase), label("Caso de teste", scenario));
  const fileZone = node("div", undefined, "file-pickers");
  const folderField = label("Pasta do sketch ou da biblioteca", folder);
  fileZone.append(label("Arquivos", files), folderField);
  const description = node("p", "", "field-note");
  files.addEventListener("change", () => { if (files.files.length) folder.value = ""; });
  folder.addEventListener("change", () => { if (folder.files.length) files.value = ""; });
  function configure() {
    const value = type.value;
    const revRequired = ["model", "create", "code", "sketch", "library"].includes(value);
    roleField.hidden = !["create", "code", "sketch"].includes(value);
    revisionField.hidden = !revRequired;
    revision.required = revRequired;
    testFields.hidden = value !== "script";
    scenario.required = value === "script";
    runField.hidden = value !== "log";
    folderField.hidden = !["sketch", "library"].includes(value);
    const formats = {
      model: ["Exporte o XML do UPPAAL.", ".xml"], create: ["Use a exportação do itemis CREATE.", ".scm,.sct,.zip"],
      code: ["Selecione os fontes e cabeçalhos ou um ZIP da geração.", ".zip,.c,.cpp,.cc,.cxx,.h,.hpp,.md,.txt"],
      sketch: ["Selecione a pasta inteira, um ZIP ou o .ino e seus arquivos auxiliares.", ""],
      library: ["Selecione a pasta ou um ZIP com library.properties.", ""],
      guide: ["Selecione um guia de montagem, compilação ou uso.", ""],
      script: ["Associe o roteiro à fase e ao caso de teste.", ""],
      log: ["Associe o registro existente a uma execução.", ""],
    };
    description.textContent = formats[value][0];
    files.accept = formats[value][1];
    files.multiple = value !== "model";
    if (!revRequired) revision.value = "";
    if (folderField.hidden) folder.value = "";
  }
  type.addEventListener("change", () => { files.value = ""; folder.value = ""; configure(); });
  configure();
  showDialog("Importar arquivos", "Importar", [
    label("Tipo de artefato", type),
    group(roleField, revisionField),
    label("Nome no projeto", name),
    testFields, runField, description, fileZone,
  ], async () => {
    const payload = new FormData();
    payload.set("kind", type.value);
    payload.set("name", name.value);
    payload.set("role", component.value);
    payload.set("revision", revision.value);
    payload.set("phase", phase.value);
    payload.set("case", scenario.value);
    payload.set("run", run.value);
    const picked = folder.files.length ? [...folder.files] : [...files.files];
    if (!picked.length) throw new Error("Selecione ao menos um arquivo.");
    for (const file of picked) {
      payload.append("files", file);
      payload.append("rel", file.webkitRelativePath || file.name);
    }
    await api(path("/artifact"), payload);
    await refreshProject();
    toast("Importação concluída.");
  });
}

function cliDialog() {
  const current = state.info.cli;
  const editor = input("path", state.info.cliOverride || "", {
    placeholder: "C:\\caminho\\arduino-cli.exe", spellcheck: false,
  });
  showDialog("Configurar Arduino CLI", "Salvar configuração", [
    node("p", current.path ? "Detectado: " + current.path : "Instale Arduino IDE 2 ou Arduino CLI.", "field-note"),
    label("Caminho completo do executável", editor),
    node("p", "Deixe em branco para usar a detecção automática. Para o Uno R3, instale o core Arduino AVR Boards.", "field-note"),
  ], async data => {
    state.info.cli = await api("/api/arduino", { path: data.get("path") });
    state.info.cliOverride = data.get("path");
    renderFirmware();
    toast("Configuração do Arduino CLI salva.");
  });
}

function runAction(fn) {
  if (state.closing) return;
  Promise.resolve().then(fn).catch(err => toast(err.message, { error: true }));
}

const actions = {
  "new-project": newProjectDialog,
  "new-run": newRunDialog,
  "edit-bench": editBenchDialog,
  "save-both": () => saveLogDialog("both"),
  "refresh": () => refreshPorts(true),
  "import-file": () => importDialog(),
  "import-script": () => importDialog("script"),
  "import-sketch": () => importDialog("sketch"),
  "select-run": el => selectRun(el.dataset.value),
  "cli-settings": cliDialog,
  "close-dialog": () => { if (!submitting) dialog.close(); },
  "open-folder": async () => { const res = await api(path("/folder"), {}); toast(res.path); },
  "demo": () => createProject({ name: "", demo: true }),
  "connect-demo": async () => {
    for (const role of roles) {
      if (!state.panels[role]?.connected) await panelAction(role, "connect", { config: panelConfig(role) });
    }
  },
  "filter-artifact": el => {
    state.artifactFilter = el.dataset.value;
    state.logRun = "";
    renderArtifacts();
  },
  "filter-run": el => { state.runFilter = el.dataset.value; renderRuns(); },
  "run-logs": el => {
    state.artifactFilter = "log";
    state.logRun = el.dataset.value;
    selectView("files");
  },
  "quit": async () => {
    if (!canSwitch("Encerrar o aplicativo e desconectar os monitores?")) return;
    await api("/api/quit", {});
    state.closing = true;
    for (const section of $$("main > section")) section.hidden = true;
    notice();
    $("#loading").hidden = false;
    $("#loading").textContent = "Aplicativo encerrado. Você pode fechar esta janela.";
    $("#project-select").disabled = true;
    for (const b of $$("body button")) b.disabled = true;
    setTimeout(() => { window.close(); }, 400);
  },
};

document.addEventListener("click", event => {
  const el = event.target.closest("[data-action], [data-view]");
  if (!el || !state.info) return;
  if (el.dataset.action) {
    runAction(() => actions[el.dataset.action]?.(el));
  } else {
    selectView(el.dataset.view);
  }
});

$("#project-select").addEventListener("change", event => runAction(() => activate(event.target.value)));
$("#bench-run").addEventListener("change", event => runAction(() => selectRun(event.target.value)));

$("#compile-form").addEventListener("submit", event => {
  event.preventDefault();
  runAction(async () => {
    const form = event.target;
    const libraries = $$('#libraries input:checked').map(el => el.value);
    await api(path("/build"), { sketch: form.elements.sketch.value, fqbn: form.elements.fqbn.value, libraries });
    state.busy = true;
    await refreshProject();
    toast("Compilação iniciada.");
  });
});

$("#upload-form").elements.build.addEventListener("change", () => {
  $("#upload-form").elements.port.value = "";
  renderUploadPorts();
});
$("#upload-form").addEventListener("submit", event => {
  event.preventDefault();
  runAction(async () => {
    const form = event.target;
    const port = form.elements.port.value;
    if (!window.confirm("Gravar o firmware em " + port + "? O programa existente nessa placa será substituído.")) return;
    await api(path("/upload"), { build: form.elements.build.value, port });
    state.busy = true;
    await refreshProject();
    toast("Gravação iniciada.");
  });
});

async function boot() {
  try {
    state.info = await api("/api/info");
    $(".version").textContent = "v" + state.info.version;
    Object.assign(state.ui, Object.fromEntries(roles.map(role => [role, makePanel(role)])));
    renderProjectSelect();
    if (state.info.active) updateProject(await api("/api/project/" + state.info.active), true);
    else selectView("bench");
    $("#loading").hidden = true;
    await refreshPorts();
    poll();
  } catch (err) {
    $("#loading").hidden = true;
    notice(err.message);
  }
}

boot();

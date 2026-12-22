"use strict";

const $ = id => document.getElementById(id);
const icons = {
  usb: "M8 3v5m8-5v5M5 8h14v3a7 7 0 0 1-14 0zM12 18v3",
  book: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  arrows: "M3 8h17l-4-4m5 12H4l4 4",
  down: "m6 9 6 6 6-6",
  right: "M4 12h16m-6-6 6 6-6 6",
  radio: "M12 10a2 2 0 1 0 .01 0M7.7 7.7a6 6 0 0 0 0 8.6m8.6-8.6a6 6 0 0 1 0 8.6M5 5a10 10 0 0 0 0 14M19 5a10 10 0 0 1 0 14",
  file: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 12h8m-8 4h6",
  folder: "M2 7V5a2 2 0 0 1 2-2h5l3 4h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7h10",
  send: "m21.5 2.5-7 19-4.2-8-8-4.2zM10.3 13.5l11-11",
  terminal: "m4 5 7 7-7 7m9 0h7",
  speed: "M3 18a10 10 0 1 1 18 0H3Zm9-4 5-6",
  clock: "M12 2a10 10 0 1 0 .01 0M12 6v6l4 2",
  timer: "M12 6a8 8 0 1 0 .01 0M10 2h4m-2 0v4m6 2 2-2m-8 4v4",
  download: "M12 3v12m-5-5 5 5 5-5M3 15v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4",
  trash: "M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15m-9 4v7m4-7v7",
  info: "M12 2a10 10 0 1 0 .01 0M12 11v5m0-9v.1",
  ok: "M12 2a10 10 0 1 0 .01 0M7.5 12l3 3 6-6",
  tx: "M5 19 19 5M6 5h13v13",
  rx: "M19 5 5 19M18 19H5V6",
  error: "M12 2a10 10 0 1 0 .01 0M12 7v6m0 4v.1",
  close: "M6 6l12 12M6 18 18 6",
  refresh: "M21 10a9 9 0 1 0-2 8M21 4v6h-6",
  stop: "M5 5h14v14H5z"
};
function icon(el, name) {
  el.setAttribute("aria-hidden", "true");
  el.innerHTML = '<svg viewBox="0 0 24 24"><path d="' + icons[name] + '"/></svg>';
}
document.querySelectorAll("[data-icon]").forEach(el => icon(el, el.dataset.icon));
document.querySelectorAll("dialog").forEach(dialog => {
  const close = document.createElement("button");
  close.className = "close quiet";
  close.setAttribute("aria-label", "Close");
  icon(close.appendChild(document.createElement("i")), "close");
  close.onclick = () => dialog.close();
  dialog.append(close);
});

let state, file, reuse, pending = false, offline = true, choosing, previousLog;
const selection = {};
const validNode = id => /^!?[a-f\d]{1,8}$/i.test(id) && !/^!?(0+|ffffffff)$/i.test(id);
const normalize = id => "!" + id.replace(/^!/, "").toLowerCase().padStart(8, "0");
const validPath = path => path.startsWith("/") && !/[\x00-\x1f\x7f\\]/.test(path) &&
  path.slice(1).split("/").every(part => part && part !== ".." && part !== ".") && new TextEncoder().encode(path).length <= 127;

function message(el, text = "") {
  el.hidden = !text;
  el.textContent = text;
}
function bytes(n) {
  if (n < 1024) return n + " B";
  const unit = n >= 1048576 ? 1048576 : 1024;
  return +(n / unit).toFixed(2) + (unit === 1024 ? " KiB" : " MiB");
}
function duration(seconds) {
  const n = Math.floor(seconds);
  const parts = [Math.floor(n / 60) % 60, n % 60];
  if (n >= 3600) parts.unshift(Math.floor(n / 3600));
  return parts.map(value => String(value).padStart(2, "0")).join(":");
}
async function api(action, data) {
  const res = await fetch("/api/" + action, data ? {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({session: state.session, ...data})
  } : {});
  if (!res.headers.get("Content-Type")?.includes("application/json")) throw Error("Unexpected console response.");
  const result = await res.json();
  if (!res.ok) throw Error(result.error);
  return result;
}
function confirmAction(title, prompt, button, danger = false) {
  $("confirm-title").textContent = title;
  $("question").textContent = prompt;
  $("proceed").textContent = button;
  $("proceed").className = danger ? "red" : "dark";
  $("confirm").returnValue = "";
  $("confirm").showModal();
  $("back").focus();
  return new Promise(resolve => {
    $("confirm").onclose = () => resolve($("confirm").returnValue === "yes");
    $("back").onclick = () => $("confirm").close();
    $("proceed").onclick = () => $("confirm").close("yes");
  });
}

function nodeName(id) {
  return state.nodes.find(n => n.id === id)?.name || id || "Select node";
}
function drawNodes() {
  for (const key of ["source", "target"]) {
    const id = selection[key], name = nodeName(id);
    $(key).querySelector("strong").textContent = name === id ? "Custom node" : name;
    $(key).querySelector("small").textContent = id || "Choose ID";
    $(key).title = name;
    const label = $(key === "source" ? "fromName" : "toName");
    const current = nodeName(state.job?.active ? state.job[key] : id);
    label.textContent = current.length > 16 ? current.slice(0, 14) + "…" : current;
  }
}

function renderLog(events) {
  const signature = JSON.stringify(events);
  if (previousLog === signature) return;
  previousLog = signature;
  const list = $("events");
  const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 20;
  list.replaceChildren(...events.map(([time, kind, text]) => {
    const row = document.createElement("div");
    row.className = "event " + kind;
    row.appendChild(document.createElement("time")).textContent = time;
    icon(row.appendChild(document.createElement("i")), kind);
    row.appendChild(document.createElement("span")).textContent = text;
    return row;
  }));
  if (atBottom) list.scrollTop = list.scrollHeight;
  $("clear").disabled = $("export").disabled = !events.length;
}

function meter() {
  $("path").title = $("path").value;
  const previous = state.job;
  const edited = file || previous?.source !== selection.source || previous?.target !== selection.target ||
    previous?.path !== $("path").value || previous?.dest !== $("dest").value;
  const job = edited && !previous?.active ? null : previous;
  const complete = job?.state === "Complete";
  const total = job ? job.total : state.device ? 0 : (file?.size ?? previous?.total ?? state.sample);
  const done = job?.done || 0, elapsed = job?.elapsed || 0;
  const rate = elapsed > 0 ? done / elapsed : 0;
  const percent = complete ? 100 : total ? Math.min(100, Math.floor(done * 100 / total)) : 0;
  const status = job?.state || "Ready";
  if ($("status").textContent !== status) $("status").textContent = status;
  $("status").dataset.state = status;
  $("amount").textContent = bytes(done) + " of " + (total || complete || !state.device ? bytes(total) : "—");
  $("percent").textContent = percent + "%";
  $("progress").value = percent;
  $("speed").textContent = rate ? bytes(Math.round(rate)) + "/s" : "—";
  $("elapsed").textContent = duration(elapsed);
  $("remaining").textContent = complete ? "00:00" :
    rate && job.active && total > done ? duration(Math.ceil((total - done) / rate)) : "—";
  $("save").hidden = previous?.state !== "Complete" || !!state.device;
  if (!$("save").hidden) {
    $("save").href = "/api/file/" + previous.id;
    $("save").download = previous.dest.split("/").pop();
    $("save").querySelector("span").textContent = (job ? "Download " : "Last download · ") + $("save").download;
  }
  message($("failure"), ["Failed", "Unconfirmed"].includes(job?.state) ? job.message : "");
  document.querySelector(".monitor").classList.toggle("working", !!job?.active);
}

function buttons() {
  const active = !!state?.job?.active, disabled = offline || pending;
  $("radio").disabled = $("fields").disabled = $("tools").disabled = disabled || active;
  $("start").disabled = disabled || state.job?.state === "Cancelling" || (state.device && !state.connected && !active);
  $("start").classList.toggle("red", active);
  $("start").querySelector("span").textContent = state.job?.state === "Cancelling" ?
    "Cancelling…" : active ? "Cancel transfer" : "Start transfer";
  icon($("start").querySelector("i"), active ? "stop" : "send");
}
function render(next) {
  const switched = next.session !== state?.session;
  const newJob = next.job && next.job.id !== state?.job?.id;
  state = next;
  offline = false;
  const live = !!state.device;
  if (switched || newJob) {
    if (switched) document.querySelectorAll("dialog[open]").forEach(dialog => dialog.close());
    file = null;
    reuse = live ? null : state.job?.id;
    selection.source = state.job?.source || (!live && state.nodes[0].id) || "";
    selection.target = state.job?.target || (!live && state.nodes[1].id) || "";
    $("path").readOnly = !live;
    $("path").value = state.job?.path ?? (live ? "" : "/survey.csv");
    $("dest").value = state.job?.dest ?? (live ? "" : "/received.csv");
    $("size").textContent = bytes(state.job?.total ?? state.sample);
    $("size").hidden = $("browse").hidden = live;
    $("hint").hidden = $("tools").hidden = !live;
    $("radio").querySelector("span").textContent = live ? "Disconnect" : "Connect radio";
    document.querySelector(".command-port").textContent = state.port;
    message($("error"));
  }
  $("mode").textContent = live ? state.connected ? "Connected" : "Link lost" : "Simulation";
  $("mode").className = "pill" + (live ? state.connected ? " live" : " lost" : "");
  $("mode").title = live ? state.device : "Using virtual nodes on this computer";
  message($("notice"), live && !state.connected ? "Radio link lost. Disconnect and reconnect to check your nodes." : "");
  buttons();
  drawNodes();
  meter();
  renderLog(state.events);
}
async function poll() {
  try {
    if (!pending) {
      const next = await api("state");
      if (!pending) render(next);
    }
  } catch {
    offline = true;
    message($("notice"), "Console unavailable. Start the local server to reconnect.");
    if (state) buttons();
  } finally {
    setTimeout(poll, state?.job?.active ? 350 : 1800);
  }
}
poll();

$("help").onclick = () => $("guide").showModal();
$("swap").onclick = () => {
  [selection.source, selection.target] = [selection.target, selection.source];
  drawNodes();
  meter();
};
function choose(id) {
  const other = choosing === "source" ? "target" : "source";
  if (selection[other] === id) selection[other] = selection[choosing];
  selection[choosing] = id;
  drawNodes();
  meter();
  message($("error"));
  $("picker").close();
}
for (const key of ["source", "target"]) {
  $(key).onclick = () => {
    choosing = key;
    $("picker-title").textContent = key === "source" ? "Select sender" : "Select receiver";
    $("manual").hidden = !state.device;
    $("nodeId").value = "";
    message($("picker").querySelector(".error"));
    $("options").replaceChildren(...state.nodes.map(node => {
      const item = $(key).cloneNode(true);
      item.removeAttribute("id");
      item.removeAttribute("aria-haspopup");
      item.title = node.name;
      item.querySelector("strong").textContent = node.name;
      item.querySelector("small").textContent = node.id;
      item.querySelector("i:last-child").remove();
      item.classList.toggle("selected", node.id === selection[key]);
      item.onclick = () => choose(node.id);
      return item;
    }));
    $("picker").showModal();
  };
}
$("manual").onsubmit = event => {
  event.preventDefault();
  const id = $("nodeId").value.trim();
  if (validNode(id)) choose(normalize(id));
  else message($("picker").querySelector(".error"), "Enter a unicast node ID such as !a1b2c3d4.");
};
function loadFile(value) {
  if (!value || state.device || $("fields").disabled) return;
  if (value.size > 1048576 || !validPath("/" + value.name)) {
    message($("error"), "Use a file up to 1 MiB with a name up to 126 bytes.");
    return;
  }
  message($("error"));
  file = value;
  reuse = null;
  $("path").value = $("dest").value = "/" + file.name;
  $("size").textContent = bytes(file.size);
  meter();
}
$("path").oninput = $("dest").oninput = () => {
  message($("error"));
  meter();
};
$("browse").onclick = () => $("upload").click();
$("upload").onchange = event => {
  loadFile(event.target.files[0]);
  event.target.value = "";
};
$("drop").ondragover = event => {
  event.preventDefault();
  if (!state.device && !$("fields").disabled) $("drop").classList.add("over");
};
$("drop").ondragleave = () => $("drop").classList.remove("over");
$("drop").ondrop = event => {
  event.preventDefault();
  $("drop").classList.remove("over");
  loadFile(event.dataTransfer.files[0]);
};
function encodeFile(value) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(Error("Could not read this file. Choose it again."));
    reader.readAsDataURL(value);
  });
}
$("form").onsubmit = async event => {
  event.preventDefault();
  if (pending || offline) return;
  pending = true;
  buttons();
  message($("error"));
  try {
    if (state.job?.active) {
      if (state.device && !await confirmAction("Cancel transfer?", "Stopping may leave a partial file on the receiver.", "Cancel transfer", true)) return;
      render(await api("cancel", {job: state.job.id}));
      return;
    }
    const path = $("path").value, dest = $("dest").value;
    if (!selection.source || !selection.target) throw Error("Select a sender and a receiver.");
    if (!validPath(path) || !validPath(dest)) throw Error("Use absolute file paths up to 127 bytes without empty, . or .. segments.");
    if (state.device && !await confirmAction("Review transfer",
      "From " + selection.source + "   " + path + "\nTo " + selection.target + "   " + dest +
      "\n\nPreparing the receiver will overwrite any file at the destination, even if the transfer fails.", "Start transfer")) return;
    const content = file ? await encodeFile(file) : null;
    render(await api("start", {...selection, path, dest, content, reuse, confirmed: !!state.device}));
    if (matchMedia("(max-width: 920px)").matches) document.querySelector(".monitor").scrollIntoView({block:"nearest"});
  } catch (error) {
    message($("error"), error.message);
  } finally {
    pending = false;
    buttons();
  }
};
$("clear").onclick = async () => {
  try { render(await api("clear", {})); }
  catch (error) { message($("error"), error.message); }
};
$("export").onclick = () => {
  const text = state.events.map(row => row.join("\t")).join("\n");
  const link = document.createElement("a");
  link.download = "akita-courier-activity.txt";
  link.href = URL.createObjectURL(new Blob([text], {type:"text/plain"}));
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

const connectionError = $("connection").querySelector(".error");
$("refresh").onclick = async () => {
  $("refresh").disabled = $("connect").disabled = true;
  message(connectionError);
  $("portHelp").textContent = "Looking for serial ports…";
  $("devices").replaceChildren();
  try {
    const ports = await api("devices");
    for (const port of ports) $("devices").add(new Option(port.device + " · " + port.label, port.device));
    if (!ports.length) $("devices").add(new Option("No ports detected", ""));
    $("portHelp").textContent = ports.length ? "Choose the controller radio’s port." : "Plug in your radio, then refresh the port list.";
    $("connect").disabled = !ports.length;
  } catch (error) {
    message(connectionError, error.message);
    $("portHelp").textContent = "";
  } finally {
    $("refresh").disabled = false;
  }
};
$("radio").onclick = () => {
  const live = !!state.device;
  $("connection-title").textContent = live ? "Controller radio" : "Connect radio";
  $("setup").hidden = live;
  message($("deviceInfo"), live ? state.device + " · Command port " + state.port + ". Disconnect to return to simulation." : "");
  $("connect").textContent = live ? "Disconnect" : "Connect";
  $("connect").disabled = false;
  message(connectionError);
  $("connection").showModal();
  if (!live) $("refresh").click();
};
$("connect").onclick = async () => {
  const live = !!state.device;
  pending = true;
  buttons();
  message(connectionError);
  $("connection").oncancel = e => e.preventDefault();
  $("connect").disabled = $("refresh").disabled = $("devices").disabled = $("connection").querySelector(".close").disabled = true;
  $("connect").textContent = live ? "Disconnecting…" : "Connecting…";
  try {
    render(await api(live ? "disconnect" : "connect", {device: $("devices").value}));
  } catch (error) {
    message(connectionError, error.message);
  } finally {
    $("connection").oncancel = null;
    $("connect").disabled = $("refresh").disabled = $("devices").disabled = $("connection").querySelector(".close").disabled = false;
    $("connect").textContent = live ? "Disconnect" : "Connect";
    pending = false;
    buttons();
  }
};
$("tools").onclick = () => {
  $("known").replaceChildren(...state.nodes.map(n => new Option(n.name, n.id)));
  $("controlNode").value = selection.target;
  $("controlResult").textContent = "";
  $("controls").showModal();
};
async function nodeAction(stop) {
  const node = $("controlNode").value.trim();
  if (!validNode(node)) return message($("controlResult"), "Enter a unicast node ID such as !a1b2c3d4.");
  if (stop && !await confirmAction("Abort on " + normalize(node) + "?", "This stops any transfer on this node. A partial file may remain.", "Abort transfer", true)) return;
  $("check").disabled = $("abort").disabled = $("controlNode").disabled = true;
  message($("controlResult"), "Waiting for " + normalize(node) + "…");
  try {
    const result = await api(stop ? "abort" : "status", {node});
    message($("controlResult"), stop ? result.message :
      result.state + " · " + bytes(result.done) + " of " + bytes(result.total) + "\n" + result.path);
  } catch (error) {
    message($("controlResult"), error.message);
  } finally {
    $("check").disabled = $("abort").disabled = $("controlNode").disabled = false;
  }
}
$("check").onclick = () => nodeAction(false);
$("abort").onclick = () => nodeAction(true);

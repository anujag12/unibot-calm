"use strict";

const $ = (id) => document.getElementById(id);
const state = { me: null, busy: false, viewing: null, file: null, recorder: null, chunks: [], timer: null };
const STORE = "unibot-chat";

/* ---------- small helpers ---------- */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, options = {}) {
  const response = await fetch(path, { credentials: "same-origin", ...options });
  let body = null;
  try { body = await response.json(); } catch (error) { /* no body */ }
  if (!response.ok) {
    const failure = new Error((body && typeof body.detail === "string" && body.detail) || "Something went wrong");
    failure.status = response.status;
    throw failure;
  }
  return body;
}

function postJson(path, data) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}

function initials(me) { return (me.first_name[0] + me.last_name[0]).toUpperCase(); }

function say(text, bad = false, recording = false) {
  const notice = $("notice");
  notice.textContent = text || "";  // the line keeps its height when empty, so the page does not jump
  notice.classList.toggle("bad", bad);
  notice.classList.toggle("rec", recording);
}

/* ---------- safe rendering of bot text: plain text, lists and links to our own pages only ---------- */
let LINK = /$^/g;  // set after login from the university web address
let BASE = "";

function addInline(parent, text) {
  text = text.replace(/(\d) (EUR|€)/g, "$1\u00a0$2");  // keep a price and its currency on one line
  text.split(LINK).forEach((part, index) => {
    if (index % 2 === 1) {
      const link = el("a", "", part.replace("https://", ""));
      link.href = part; link.target = "_blank"; link.rel = "noopener noreferrer";
      parent.append(link);
    } else if (part) {
      parent.append(document.createTextNode(part));
    }
  });
}

function renderText(container, text) {
  let body = text, sources = [];
  const cut = text.search(/\n?Sources:\s*\n/);
  if (cut >= 0) {
    body = text.slice(0, cut);
    sources = (text.slice(cut).match(LINK) || []).filter((url, i, all) => all.indexOf(url) === i);
  }
  let list = null;
  body.split("\n").forEach((line) => {
    if (line.startsWith("- ")) {
      if (!list) { list = el("ul"); container.append(list); }
      addInline(list.appendChild(el("li")), line.slice(2));
    } else if (line.trim()) {
      list = null;
      addInline(container.appendChild(el("p")), line);
    }
  });
  if (sources.length) {
    const box = el("div", "sources");
    box.append(el("span", "", "Sources"));
    sources.forEach((url, i) => {
      const link = el("a", "", (i + 1) + ". " + url.replace(BASE + "/", "").replace(/-/g, " "));
      link.setAttribute("aria-label", "Source " + (i + 1) + ": " + url.replace(BASE + "/", "").replace(/-/g, " "));
      link.href = url; link.target = "_blank"; link.rel = "noopener noreferrer";
      box.append(link);
    });
    container.append(box);
  }
}

/* ---------- conversation view ---------- */
function bubble(role, content) {
  const row = el("div", "msg " + role);
  if (role === "bot" || role === "error") row.append(el("span", "mark", "U"));
  if (role === "error") row.classList.add("bot");
  const inner = el("div", "bubble");
  content(inner);
  row.append(inner);
  if (role === "error") row.classList.add("error");
  return row;
}

function scrollDown() { const m = $("messages"); m.scrollTop = m.scrollHeight; }
function scrollToStartOf(row) { row.scrollIntoView({ block: "start" }); }  // a long answer is read from its first line
function history() { try { return JSON.parse(sessionStorage.getItem(STORE) || "[]"); } catch (e) { return []; } }
function remember(entry) { const h = history(); h.push(entry); sessionStorage.setItem(STORE, JSON.stringify(h.slice(-80))); }

function clearQuick() { document.querySelectorAll(".quick").forEach((n) => n.remove()); }

function addUser(text, photoUrl) {
  clearQuick();
  $("thread").querySelector(".welcome")?.remove();
  $("thread").append(bubble("user", (box) => {
    if (photoUrl) { const img = el("img"); img.src = photoUrl; img.alt = "Your photo"; box.append(img); }
    if (text) box.append(el("p", "", text));
  }));
  scrollDown();
}

function addBot(reply, store = true, scroll = "end") {
  clearQuick();
  $("thread").querySelector(".welcome")?.remove();
  const row = bubble(reply.error ? "error" : "bot", (box) => renderText(box, reply.text));
  $("thread").append(row);
  if (reply.buttons && reply.buttons.length) {
    const quick = el("div", "quick");
    reply.buttons.forEach((b) => {
      const button = el("button", "", b.title);
      button.addEventListener("click", () => send(b.payload, b.title));
      quick.append(button);
    });
    $("thread").append(quick);
  }
  if (store && !reply.error) remember({ role: "bot", text: reply.text, buttons: reply.buttons || [] });
  if (scroll === "start") scrollToStartOf(row);
  else if (scroll === "end") scrollDown();
}

function showTyping(on) {
  $("thread").querySelector(".typing")?.remove();
  if (on) {
    const row = bubble("bot", (box) => { box.append(el("i"), el("i"), el("i")); });
    row.classList.add("typing");
    row.setAttribute("role", "status");
    row.append(el("span", "sr-only", "UniBot is typing"));
    $("thread").append(row);
    scrollDown();
  }
}

function showWelcome() {
  const box = el("div", "welcome");
  box.append(el("h2", "", "Hi " + state.me.first_name));
  box.append(el("p", "", "Ask about campus, university rules or your own records."));
  const chips = el("div", "chips");
  document.querySelectorAll("#sidebar [data-ask]").forEach((source) => {
    const chip = el("button");
    chip.append(source.querySelector(".icon").cloneNode(), document.createTextNode(source.textContent.trim()));
    chip.addEventListener("click", () => send(source.dataset.ask));
    chips.append(chip);
  });
  box.append(chips);
  $("thread").append(box);
}

function restore() {
  $("thread").replaceChildren();
  const saved = history();
  if (!saved.length) return showWelcome();
  saved.forEach((entry, index) => {
    if (entry.role === "user") addUser(entry.text);
    else {
      const last = index === saved.length - 1;
      addBot({ text: entry.text, buttons: last ? entry.buttons : [] }, false);
    }
  });
}

/* ---------- chat history: earlier chats can be read and deleted, not continued ---------- */
function when(iso) {
  return new Date(iso).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

async function loadHistory() {
  let chats = [];
  try { chats = await api("/api/chats"); } catch (error) { if (error.status === 401) return; }
  const list = $("history");
  list.replaceChildren();
  if (!chats.length) { list.append(el("p", "empty", "No chats yet")); return; }
  chats.forEach((chat) => {
    const row = el("div", "history-item");
    row.classList.toggle("active", state.viewing ? chat.id === state.viewing : chat.current);
    const open = el("button", "open");
    open.append(el("span", "title", chat.title), el("span", "when", (chat.current ? "Current chat, " : "") + when(chat.started)));
    open.addEventListener("click", () => openChat(chat));
    const remove = el("button", "icon-button");
    remove.setAttribute("aria-label", "Delete this chat");
    remove.append(el("i", "icon i-x"));
    remove.addEventListener("click", () => askDelete(row, chat));
    row.append(open, remove);
    list.append(row);
  });
}

function lockComposer(locked) {
  ["input", "send", "attach", "mic"].forEach((id) => { $(id).disabled = locked; });
  $("input").placeholder = locked ? "You are reading an earlier chat" : "Ask UniBot a question";
  $("viewing").hidden = !locked;
}

async function openChat(chat) {
  if (state.busy) return;
  toggleMenu(false);
  if (chat.current) return leaveViewing();
  let messages;
  try { messages = await api("/api/chats/" + chat.id); } catch (error) { return error.status === 401 ? expired() : say("That chat could not be opened.", true); }
  state.viewing = chat.id;
  $("thread").replaceChildren();
  messages.forEach((m) => (m.role === "user" ? addUser(m.text) : addBot({ text: m.text, buttons: [] }, false)));
  $("viewing-text").textContent = "Earlier chat from " + when(chat.started) + ". You can read it here but not continue it.";
  lockComposer(true); loadHistory(); $("messages").scrollTop = 0;
}

function leaveViewing() {
  state.viewing = null; lockComposer(false); restore(); loadHistory(); $("input").focus();
}

function askDelete(row, chat) {  // an inline question instead of the browser's pop-up
  row.replaceChildren();
  row.classList.add("confirm");
  const yes = el("button", "yes", "Delete");
  const no = el("button", "", "Keep");
  yes.addEventListener("click", () => deleteChat(chat));
  no.addEventListener("click", loadHistory);
  row.append(el("span", "", "Delete this chat?"), yes, no);
  no.focus();
}

async function deleteChat(chat) {
  try { await api("/api/chats/" + chat.id, { method: "DELETE" }); } catch (error) { return say("That chat could not be deleted.", true); }
  if (chat.current) { sessionStorage.removeItem(STORE); }
  if (state.viewing === chat.id || chat.current) { state.viewing = null; lockComposer(false); restore(); }
  loadHistory();
}

/* ---------- sending ---------- */
function setBusy(busy) {
  state.busy = busy;
  $("send").disabled = busy;
  $("new-chat").disabled = busy;
  $("input").disabled = busy;
}

async function expired() {
  sessionStorage.removeItem(STORE);
  showLogin("Your session ended. Please log in again.");
}

async function handle(work) {
  setBusy(true); showTyping(true); say("");
  try {
    const result = await work();
    showTyping(false);
    (result.replies || []).forEach((r, i) => addBot(r, true, i === 0 ? "start" : "none"));
    return result;
  } catch (error) {
    showTyping(false);
    if (error.status === 401) return expired();
    const known = [411, 413, 415, 422, 429].includes(error.status) && typeof error.message === "string";
    addBot({ text: known ? error.message : "The assistant is not available right now. Please try again later.", error: true, buttons: [] });
  } finally {
    setBusy(false);
    $("input").focus();
    loadHistory();
  }
}

async function send(text, shown) {
  text = (text || "").trim();
  if (!text || state.busy) return;
  if (state.viewing) leaveViewing();
  addUser(shown || text); remember({ role: "user", text: shown || text });
  await handle(() => postJson("/api/chat", { message: text }));
}

async function submit() {
  if (state.picking && !(await state.picking)) return;   // sent before the photo was ready: wait for it
  if (state.busy) return;
  const text = $("input").value.trim();
  const file = state.file;
  if (!text && !file) return;
  $("input").value = ""; autosize();
  if (file) {
    const url = URL.createObjectURL(file);
    clearAttachment();
    addUser(text, url); remember({ role: "user", text: text ? text + " (with a photo)" : "Photo sent" });
    const form = new FormData(); form.append("file", file);
    const result = await handle(() => api("/api/photo", { method: "POST", body: form }));
    if (result && result.service_available === false) say("The photo could not be checked. Please describe the problem in words.", true);
    else if (result && !result.recognised) say("I could not tell what is in the photo. Please describe the problem.");
    if (text) await send(text);
  } else {
    await send(text);
  }
}

function autosize() {
  const box = $("input");
  box.style.height = "auto";
  box.style.height = Math.min(box.scrollHeight, 160) + "px";
}

/* ---------- photo ---------- */
function clearAttachment() {
  state.file = null; $("file").value = ""; $("attachment").hidden = true;
}

/* Phone photos are large. Shrinking them here also drops hidden details such as the GPS position. */
async function shrink(file) {
  const picture = await createImageBitmap(file);
  const scale = Math.min(1, 1600 / Math.max(picture.width, picture.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(picture.width * scale); canvas.height = Math.round(picture.height * scale);
  const context = canvas.getContext("2d");
  context.fillStyle = "#fff"; context.fillRect(0, 0, canvas.width, canvas.height);
  context.drawImage(picture, 0, 0, canvas.width, canvas.height); picture.close();
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
  if (!blob) throw new Error("no picture");
  return new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" });
}

async function pickFile(file) {
  if (!file) return;
  if (!/^image\/(png|jpeg)$/.test(file.type)) return say("Please choose a PNG or JPEG photo.", true);
  if (file.size > 30 * 1024 * 1024) return say("The photo must be 30 MB or smaller.", true);
  try { file = await shrink(file); }
  catch (error) { return say("That photo could not be opened. Please choose another one.", true); }
  state.file = file; say("");
  $("attachment-thumb").src = URL.createObjectURL(file);
  $("attachment-name").textContent = file.name;
  $("attachment").hidden = false;
  $("input").focus();
  return true;
}

/* ---------- voice: record in the browser, transcribe on this computer, let the student check the text ---------- */
async function toggleRecording() {
  if (state.recorder) { state.recorder.stop(); return; }
  if (!navigator.mediaDevices || !window.MediaRecorder) return say("This browser cannot record audio.", true);
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch (error) { return say("Microphone access was not allowed.", true); }
  const recorder = new MediaRecorder(stream);
  state.recorder = recorder; state.chunks = [];
  recorder.ondataavailable = (event) => state.chunks.push(event.data);
  recorder.onstop = async () => {
    clearInterval(state.timer); state.recorder = null;
    stream.getTracks().forEach((track) => track.stop());
    $("composer").classList.remove("recording"); $("mic").setAttribute("aria-label", "Speak your message");
    $("mic").setAttribute("aria-pressed", "false"); $("mic").querySelector(".icon").classList.replace("i-stop", "i-microphone");
    const blob = new Blob(state.chunks, { type: recorder.mimeType || "audio/webm" });
    if (blob.size < 2000) return say("I did not hear anything. Please try again.", true);
    say("Listening to your recording...");
    const form = new FormData(); form.append("file", blob, "voice.webm");
    try {
      const result = await api("/api/voice", { method: "POST", body: form });
      if (!result.text) return say("I could not understand the recording. Please try again or type.", true);
      $("input").value = ($("input").value + " " + result.text).trim(); autosize(); $("input").focus();
      say("Check the text, then press send.");
    } catch (error) {
      if (error.status === 401) return expired();
      say(error.status === 503 ? "Voice input is not available right now." : error.message, true);
    }
  };
  recorder.start();
  $("composer").classList.add("recording"); $("mic").setAttribute("aria-label", "Stop recording");
  $("mic").setAttribute("aria-pressed", "true"); $("mic").querySelector(".icon").classList.replace("i-microphone", "i-stop");
  const started = Date.now();
  state.timer = setInterval(() => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    say("Recording " + Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0") + " of 1:00. Press the microphone to stop.", false, true);
    if (seconds >= 60) recorder.stop();
  }, 250);
}

/* ---------- screens ---------- */
function showLogin(message) {
  state.me = null;
  $("app").hidden = true; $("login").hidden = false;
  $("login-error").textContent = message || "";
  setLoginInvalid(false);
  $("password").value = ""; $("student-id").focus();
}

function formatDay(iso) {
  return new Date(iso + "T12:00:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

function showApp(me) {
  state.me = me; BASE = me.base_url; state.viewing = null; lockComposer(false);
  LINK = new RegExp("(" + me.base_url.replace(/[.*+?^${}()|[\]\\\/]/g, "\\$&") + "\\/[A-Za-z0-9\\-_\\/#?=&.]*)", "g");
  $("login").hidden = true; $("app").hidden = false;
  $("university").textContent = me.university;
  $("today").textContent = "Demo date: " + formatDay(me.today);
  const name = me.first_name + " " + me.last_name;
  $("user-name").textContent = name; $("profile-name").textContent = name;
  $("profile-meta").textContent = me.student_id + " · " + me.programme + " · Semester " + me.semester;
  $("avatar").textContent = $("avatar-small").textContent = initials(me);
  $("fact-courses").textContent = me.courses + " this semester";
  $("fact-exam").textContent = me.next_exam ? me.next_exam.title + ", " + formatDay(me.next_exam.date).replace(/^\w+ /, "") + ", room " + me.next_exam.room : "None registered";
  restore(); loadHistory(); $("input").focus();
}

function toggleMenu(open) {
  const wasOpen = $("sidebar").classList.contains("open");
  $("chat").inert = open;  // the page behind the open drawer cannot be reached by keyboard
  $("sidebar").classList.toggle("open", open);
  $("scrim").classList.toggle("show", open);
  $("scrim").hidden = !open;
  $("menu-button").setAttribute("aria-expanded", String(open));
  if (open) $("sidebar").querySelector("button")?.focus();
  else if (wasOpen) $("menu-button").focus();
}

function setLoginInvalid(invalid) {
  ["student-id", "password"].forEach((id) => (invalid ? $(id).setAttribute("aria-invalid", "true") : $(id).removeAttribute("aria-invalid")));
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && $("sidebar").classList.contains("open")) toggleMenu(false);
});

/* ---------- the sidebar lists open on a click and stay closed otherwise ---------- */
function bindSection(toggleId, listId) {
  const toggle = $(toggleId), list = $(listId);
  toggle.addEventListener("click", () => {
    const open = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(open));
    list.hidden = !open;
  });
}
bindSection("shortcuts-toggle", "shortcuts");
bindSection("history-toggle", "history");

/* ---------- wiring ---------- */
$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login-button").disabled = true; $("login-button").textContent = "Logging in..."; $("login-error").textContent = "";
  setLoginInvalid(false);
  try {
    const me = await postJson("/api/login", { student_id: $("student-id").value, password: $("password").value });
    sessionStorage.removeItem(STORE);
    showApp(me);
  } catch (error) {
    $("login-error").textContent = error.message; setLoginInvalid(true); $("password").select();
  } finally { $("login-button").disabled = false; $("login-button").textContent = "Log in"; }
});

api("/api/public").then((site) => { $("privacy-login").hidden = $("privacy-chat").hidden = !site.privacy; }).catch(() => {});

$("logout").addEventListener("click", async () => {
  try { await api("/api/logout", { method: "POST" }); } catch (error) { /* already gone */ }
  sessionStorage.removeItem(STORE);
  showLogin();
});
$("new-chat").addEventListener("click", async () => {
  if (state.busy) return;
  try { await api("/api/new-chat", { method: "POST" }); }
  catch (error) { if (error.status === 401) return expired(); }
  sessionStorage.removeItem(STORE); clearAttachment(); say("");
  state.viewing = null; lockComposer(false);
  $("input").value = ""; autosize(); restore(); loadHistory(); $("input").focus();
});
$("viewing-back").addEventListener("click", leaveViewing);
$("send").addEventListener("click", submit);
$("input").addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); submit(); }
});
$("input").addEventListener("input", autosize);
$("attach").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", async () => {
  const picking = state.picking = pickFile($("file").files[0]);
  try { await picking; } finally { if (state.picking === picking) state.picking = null; }
});
$("attachment-remove").addEventListener("click", clearAttachment);
$("mic").addEventListener("click", toggleRecording);
$("menu-button").addEventListener("click", () => toggleMenu(!$("sidebar").classList.contains("open")));
$("scrim").addEventListener("click", () => toggleMenu(false));
document.querySelectorAll("[data-ask]").forEach((button) => button.addEventListener("click", () => {
  toggleMenu(false); send(button.dataset.ask);
}));
$("composer").addEventListener("paste", (event) => {
  const item = [...(event.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
  if (item) { event.preventDefault(); pickFile(item); }
});

(async function start() {
  try { showApp(await api("/api/me")); } catch (error) { showLogin(); }
})();

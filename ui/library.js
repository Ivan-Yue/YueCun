"use strict";

const el = id => document.getElementById(id);
const view = {
  collapsed: new Set(),
  multi: false, checked: new Set(), managing: false,
  state: null, source: null, notes: [], note: null, tab: "preview",
  sourceRequest: 0, noteRequest: 0, sourceSignature: "", storageLoaded: false, polling: false,
};

const tr = (key, values = {}) => {
  const language = view.state?.preferences.language;
  const text = language === "en" ? (view.state.translations[key] || key) : key;
  return text.replace(/\{(\w+)\}/g, (match, name) => values[name] ?? match);
};

function textNode(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function empty(container, message) {
  container.replaceChildren(textNode("p", "empty", tr(message)));
}

function currentSource() {
  return view.state.sources.find(source => source.name === view.source);
}

function localize() {
  document.documentElement.lang = view.state.preferences.language === "en" ? "en" : "zh-CN";
  document.documentElement.dataset.theme = view.state.preferences.theme;
  document.querySelectorAll("[data-text]").forEach(node => {
    node.textContent = tr(node.dataset.text);
  });
  document.querySelectorAll("[data-close]").forEach(node => node.setAttribute("aria-label", tr("关闭")));
}

function refreshButtons() {
  const current = currentSource();
  const busy = view.state.busy || view.managing;
  el("update").disabled = busy;
  el("add-source").disabled = busy;
  el("edit-source").disabled = busy || !current;
  el("delete-source").disabled = busy || !current;
  el("open-folder").disabled = !current;
  el("connect-source").hidden = !current?.is_douyin;
  el("connect-source").disabled = busy;
  el("open-note").disabled = !view.note;
  el("multi-note").disabled = busy || (!view.multi && !view.notes.length);
  el("multi-note").setAttribute("aria-pressed", String(view.multi));
  el("selection-count").hidden = !view.multi;
  el("selection-count").textContent = tr("已选 {count} 篇", { count: view.checked.size });
  el("filter").disabled = view.managing;
  el("note-list").inert = view.managing;
  el("source-list").inert = view.managing;
  for (const id of ["copy-note", "remove-note"]) {
    el(id).disabled = busy || (view.multi ? !view.checked.size : !view.note || !view.ready);
  }
  el("source-title").textContent = current?.name || tr("本地知识库");
  const detail = current ? [tr("{count} 篇已归档笔记", { count: view.notes.length })] :
    [tr("选择订阅源查看已归档的原文。")];
  if (current?.is_x) detail.push("X Articles");
  if (current?.is_douyin) detail.push(tr("抖音视频与口播"));
  if (current?.error) detail.push(current.error);
  el("source-detail").textContent = detail.join(" · ");

  const result = view.state.last_update;
  let summary = tr("就绪");
  if (view.state.busy) {
    summary = tr("更新进行中");
  } else if (result) {
    summary = tr("获取完成 · 新增 {count} 篇", { count: result.saved });
    if (result.issues) summary += " · " + tr("{count} 个来源需查看更新记录", { count: result.issues });
  }
  el("status").textContent = summary;
}

function syncGroups() {
  const headings = el("source-list").querySelectorAll(".platform-heading");
  let open = false;
  for (const heading of headings) {
    const collapsed = view.collapsed.has(heading.dataset.platform);
    heading.setAttribute("aria-expanded", String(!collapsed));
    el(heading.getAttribute("aria-controls")).hidden = collapsed;
    if (!collapsed) open = true;
  }
  const toggle = el("toggle-groups");
  toggle.hidden = !headings.length;
  toggle.classList.toggle("expand", !open);
  toggle.title = tr(open ? "全部折叠" : "全部展开");
  toggle.setAttribute("aria-label", toggle.title);
}

function renderSources() {
  const signature = JSON.stringify([view.source, view.state.preferences.language,
    view.state.sources.map(item => [item.platform, item.name, item.status_label])]);
  if (signature === view.sourceSignature) return;
  view.sourceSignature = signature;
  const sources = el("source-list");
  if (!view.state.sources.length) {
    empty(sources, "暂无订阅源");
    syncGroups();
    return;
  }
  const fragment = document.createDocumentFragment();
  for (const platform of [...view.state.platforms, "其他"]) {
    const members = view.state.sources.filter(source => source.platform === platform);
    if (!members.length) continue;
    const group = textNode("section", "source-group", "");
    const heading = textNode("button", "platform-heading", tr(platform));
    const rows = textNode("div", "platform-members", "");
    rows.id = "platform-members-" + fragment.childElementCount;
    heading.type = "button";
    heading.dataset.platform = platform;
    heading.setAttribute("aria-controls", rows.id);
    heading.onclick = () => {
      if (!view.collapsed.delete(platform)) view.collapsed.add(platform);
      syncGroups();
    };
    heading.append(textNode("span", "platform-count", String(members.length)));
    group.append(heading, rows);
    for (const source of members) {
      const row = textNode("button", "source-row", "");
      row.type = "button";
      row.title = source.name;
      row.setAttribute("aria-pressed", String(source.name === view.source));
      const prefix = platform + "-";
      const label = source.name.startsWith(prefix) ? source.name.slice(prefix.length).trim() : source.name;
      row.append(textNode("span", "source-name", label || source.name),
        textNode("span", "source-status", source.status_label));
      row.addEventListener("click", () => chooseSource(source.name));
      rows.append(row);
    }
    fragment.append(group);
  }
  sources.replaceChildren(fragment);
  syncGroups();
}

function visibleNotes() {
  const term = el("filter").value.trim().toLocaleLowerCase();
  return view.notes.filter(note => note.title.toLocaleLowerCase().includes(term));
}

function renderNotes() {
  const list = el("note-list");
  const visible = visibleNotes();
  if (view.multi) {
    const ids = new Set(visible.map(note => note.id));
    for (const id of view.checked) if (!ids.has(id)) view.checked.delete(id);
    refreshButtons();
  }
  if (!visible.length) {
    empty(list, view.notes.length ? "没有匹配的笔记" : "暂无笔记");
    return;
  }
  const fragment = document.createDocumentFragment();
  for (const note of visible) {
    const card = textNode(view.multi ? "span" : "button", "note-card", "");
    card.dataset.note = note.id;
    card.append(textNode("strong", "", note.title));
    if (note.date) {
      const date = textNode("time", "", note.date);
      date.dateTime = note.date;
      card.append(date);
    }
    if (view.multi) {
      const row = textNode("label", "note-row", "");
      const box = document.createElement("input");
      box.type = "checkbox";
      box.checked = view.checked.has(note.id);
      box.setAttribute("aria-label", note.title);
      box.onchange = () => {
        if (box.checked) view.checked.add(note.id);
        else view.checked.delete(note.id);
        refreshButtons();
      };
      row.append(box, card);
      fragment.append(row);
    } else {
      card.type = "button";
      card.setAttribute("aria-pressed", String(note.id === view.note));
      card.addEventListener("click", () => chooseNote(note.id, true));
      card.addEventListener("dblclick", () => invokePath("open_note", view.source, note.id));
      fragment.append(card);
    }
  }
  list.replaceChildren(fragment);
}

function selectTab(tab) {
  view.tab = tab;
  const activity = tab === "activity";
  el("reader").setAttribute("aria-labelledby", activity ? "activity-title" : "source-title");
  el("activity-head").hidden = !activity;
  for (const id of ["note-head", "reader-tabs", "open-note"]) el(id).hidden = activity;
  for (const id of ["preview", "activity"]) {
    el(id).hidden = id !== tab;
    el(id + "-tab").setAttribute("aria-pressed", String(id === tab));
  }
  if (activity) el("activity").scrollTop = el("activity").scrollHeight;
}

async function chooseNote(id, reveal = false) {
  const request = ++view.noteRequest;
  view.note = id;
  view.ready = false;
  for (const card of el("note-list").querySelectorAll("button.note-card")) {
    card.setAttribute("aria-pressed", String(id === card.dataset.note));
  }
  refreshButtons();
  if (reveal) selectTab("preview");
  if (!id) {
    empty(el("article"), view.notes.length ? "选择一篇笔记查看原文。" :
      (view.source ? "回填进度与结果可在「更新记录」查看。" : "添加订阅源后，即可回填近期发布的原文。"));
    return;
  }
  const result = await window.pywebview.api.note(view.source, id);
  if (request !== view.noteRequest) return;
  if (result.error) {
    empty(el("article"), result.error);
  } else {
    // Markup comes from the local renderer with raw HTML disabled and safe link/image rules.
    el("article").innerHTML = result.markup;
    view.ready = true;
    refreshButtons();
    el("preview").scrollTop = 0;
  }
}

async function chooseSource(name, force = false) {
  if (name === view.source && !force) return;
  const sameSource = name === view.source;
  const selected = sameSource ? view.note : null;
  const request = ++view.sourceRequest;
  ++view.noteRequest;
  view.source = name;
  if (!sameSource) {
    view.multi = false;
    view.checked.clear();
    view.notes = [];
    view.note = null;
    el("filter").value = "";
    el("article").replaceChildren();
    renderNotes();
  }
  renderSources();
  refreshButtons();
  const result = name ? await window.pywebview.api.notes(name) : [];
  if (request !== view.sourceRequest) return;
  view.notes = Array.isArray(result) ? result : [];
  if (result.error) empty(el("note-list"), result.error);
  else renderNotes();
  const visible = visibleNotes();
  const next = visible.find(note => note.id === selected) || visible[0];
  await chooseNote(next?.id || null);
}

function renderActivity() {
  const log = el("log");
  const next = view.state.activity.join("\n");
  if (next === log.textContent) return;
  log.textContent = next;
  el("activity").scrollTop = el("activity").scrollHeight;
}

async function applyState(state, force = false) {
  const previous = view.state;
  view.state = state;
  if (!previous || previous.preferences.language !== state.preferences.language ||
      previous.preferences.theme !== state.preferences.theme) localize();
  renderSources();
  renderActivity();
  refreshButtons();
  if (force || !previous || previous.revision !== state.revision) {
    const name = currentSource()?.name || state.sources[0]?.name || null;
    await chooseSource(name, true);
  }
}

async function poll() {
  if (view.polling) return;
  view.polling = true;
  try {
    while (view.state.busy) {
      await new Promise(resolve => setTimeout(resolve, 450));
      await applyState(await window.pywebview.api.state());
    }
  } finally {
    view.polling = false;
  }
}

async function invokePath(method, ...args) {
  const result = await window.pywebview.api[method](...args);
  if (result.error) el("status").textContent = result.error;
}

function sourceDialog(source = null) {
  const platform = el("source-platform");
  platform.replaceChildren(...view.state.platforms.map(name => new Option(tr(name), name)));
  platform.disabled = platform.closest("label").hidden = Boolean(source);
  el("source-form").dataset.current = source?.name || "";
  el("source-form-title").textContent = tr(source ? "编辑来源" : "添加网址");
  el("source-url-label").textContent = tr(source ? "博主主页或 RSS / Atom 地址" : "博主主页链接");
  el("source-feed").closest("label").hidden = el("source-full").closest("label").hidden = !source;
  el("save-source").textContent = tr(source ? "保存并获取" : "添加并回填");
  el("source-name").value = source?.name || "";
  el("source-url").value = source?.url || "";
  el("source-root").value = source?.root || view.state.default_root;
  el("source-root").readOnly = Boolean(source);
  el("root-help").hidden = Boolean(source);
  el("source-feed").value = source?.feed || "";
  el("source-full").checked = source?.trust_summary || false;
  el("source-name").readOnly = el("source-url").readOnly = Boolean(source);
  el("source-feed").disabled = el("source-full").disabled = Boolean(source?.is_x || source?.is_douyin);
  el("source-error").textContent = "";
  el("source-dialog").showModal();
}

async function showStorage() {
  const button = el("refresh-storage");
  if (button.disabled) return;
  button.disabled = true;
  el("storage-status").textContent = tr("正在统计…");
  try {
    const result = await window.pywebview.api.storage();
    for (const [name, value] of Object.entries(result.items)) el("size-" + name).textContent = value;
    el("storage-status").textContent = tr(result.partial ? "统计未能覆盖部分不可访问的目录或文件。" :
      "显示文件大小合计。归档内容单独统计，不计入缓存。");
    view.storageLoaded = true;
  } finally {
    button.disabled = false;
  }
}

function settingsSection(id) {
  el("settings-form").querySelector(".dialog-footer").hidden = id === "about";
  for (const button of document.querySelectorAll("[data-settings-tab]")) {
    const active = button.dataset.settingsTab === id;
    button.setAttribute("aria-pressed", String(active));
    el(button.dataset.settingsTab).hidden = !active;
  }
  if (id === "storage" && !view.storageLoaded) showStorage();
}

function targets() {
  return visibleNotes().filter(note => view.multi ? view.checked.has(note.id) : note.id === view.note);
}

function copyDialog() {
  const notes = targets();
  if (!notes.length || view.managing) return;
  const source = view.source;
  const dialog = el("copy-dialog");
  const fields = el("copy-fields");
  const error = el("copy-error");
  fields.replaceChildren();
  error.textContent = "";
  const inputs = notes.map(note => {
    const label = textNode("label", "settings-pane", "");
    const input = document.createElement("input");
    input.type = "text";
    input.required = true;
    input.autocomplete = "off";
    input.value = note.title.replace(/[<>:"/\\|?*\x00-\x1f]/g, "_").trim().replace(/[. ]+$/, "");
    input.oninput = () => {
      input.removeAttribute("aria-invalid");
      error.textContent = "";
    };
    label.append(textNode("strong", "", note.title), textNode("span", "label", tr("入库名称")), input);
    fields.append(label);
    return input;
  });
  el("copy-form").onsubmit = async event => {
    event.preventDefault();
    if (view.managing) return;
    view.managing = true;
    const controls = dialog.querySelectorAll("input, button");
    controls.forEach(control => { control.disabled = true; });
    error.textContent = tr("正在复制到 Raw…");
    let focus = null;
    try {
      const items = notes.map((note, i) => ({ id: note.id, title: inputs[i].value }));
      const result = await window.pywebview.api.copy_notes(source, items);
      if (result.error) {
        error.textContent = (result.completed ? tr("已入库 {count} 篇", { count: result.completed }) + " · " : "") + result.error;
        focus = inputs[result.index];
        focus.setAttribute("aria-invalid", "true");
      } else {
        dialog.close();
        el("status").textContent = notes.length > 1 ? tr("已入库 {count} 篇", { count: notes.length })
          : tr(result.existing ? "已在知识库 Raw 中" : "已复制到知识库 Raw");
      }
    } catch {
      error.textContent = tr("操作失败，请检查文件及目录权限。");
    } finally {
      view.managing = false;
      controls.forEach(control => { control.disabled = false; });
      focus?.focus();
      focus?.select();
    }
  };
  dialog.showModal();
  fields.scrollTop = 0;
  inputs[0].focus();
  inputs[0].select();
}

async function deleteNotes(source, notes) {
  if (view.managing || !notes.length) return;
  view.managing = true;
  refreshButtons();
  const dialog = el("remove-dialog");
  const output = el("remove-error");
  const progress = tr("正在删除…");
  el("confirm-remove").disabled = true;
  dialog.querySelector("[data-close]").disabled = true;
  let message;
  const failures = [];
  try {
    for (const [index, note] of notes.entries()) {
      output.textContent = progress + " " + (index + 1) + "/" + notes.length;
      const result = await window.pywebview.api.manage_note(source, note.id, "delete");
      if (result.error) failures.push(note.title + " · " + result.error);
    }
    dialog.close();
    await applyState(await window.pywebview.api.state(), true);
    message = notes.length > 1
      ? tr("已删除 {count} 篇", { count: notes.length - failures.length })
      : tr("已删除本地笔记");
    if (failures.length) message = (notes.length > 1 ?
      message + " · " + tr("失败 {count} 篇", { count: failures.length }) + " · " : "") + failures[0];
  } catch {
    message = tr("操作失败，请检查文件及目录权限。");
  } finally {
    view.managing = false;
    el("confirm-remove").disabled = false;
    dialog.querySelector("[data-close]").disabled = false;
    refreshButtons();
    (dialog.open ? el("remove-error") : el("status")).textContent = message;
  }
}

function bind() {
  el("toggle-groups").onclick = () => {
    const expand = el("toggle-groups").classList.contains("expand");
    view.collapsed = new Set(expand ? [] : view.state.sources.map(source => source.platform));
    syncGroups();
  };
  el("multi-note").onclick = () => {
    view.multi = !view.multi;
    view.checked.clear();
    renderNotes();
    refreshButtons();
  };
  el("remove-dialog").oncancel = event => { if (view.managing) event.preventDefault(); };
  el("copy-dialog").oncancel = event => { if (view.managing) event.preventDefault(); };
  el("copy-note").onclick = async () => {
    if (await window.pywebview.api.raw_location()) return copyDialog();
    el("raw-error").textContent = "";
    el("raw-path").value = "";
    el("raw-dialog").showModal();
  };
  el("raw-dialog").oncancel = event => { if (el("save-raw").disabled) event.preventDefault(); };
  el("raw-form").onsubmit = async event => {
    event.preventDefault();
    const controls = el("raw-dialog").querySelectorAll("button, input");
    controls.forEach(control => { control.disabled = true; });
    try {
      const result = await window.pywebview.api.set_raw_location(el("raw-path").value);
      if (result.error) {
        el("raw-error").textContent = result.error;
        return;
      }
      el("raw-dialog").close();
      copyDialog();
    } catch {
      el("raw-error").textContent = tr("操作失败，请检查文件及目录权限。");
    } finally {
      controls.forEach(control => { control.disabled = false; });
    }
  };
  el("remove-note").onclick = () => {
    const notes = targets();
    if (!notes.length) return;
    const source = view.source;
    el("remove-title").textContent = source + " · " + tr("将删除 {count} 篇笔记", { count: notes.length })
      + "\n" + notes.map(note => note.title).join("\n");
    el("remove-error").textContent = "";
    el("confirm-remove").onclick = () => deleteNotes(source, notes);
    el("remove-dialog").showModal();
  };
  el("add-source").onclick = () => sourceDialog();
  el("edit-source").onclick = () => sourceDialog(currentSource());
  el("delete-source").onclick = () => {
    const source = currentSource();
    if (!source || view.state.busy) return;
    el("delete-form").dataset.source = source.name;
    el("delete-message").textContent = tr("删除后将停止获取「{name}」的更新。已归档的笔记和图片会保留。",
      { name: source.name });
    el("delete-error").textContent = "";
    el("delete-dialog").showModal();
  };
  el("delete-form").onsubmit = async event => {
    event.preventDefault();
    const button = el("confirm-delete");
    button.disabled = true;
    try {
      const result = await window.pywebview.api.delete_source(event.currentTarget.dataset.source);
      if (result.error) {
        el("delete-error").textContent = result.error;
        return;
      }
      el("delete-dialog").close();
      await applyState(result);
    } catch {
      el("delete-error").textContent = tr("无法保存");
    } finally {
      button.disabled = false;
    }
  };
  el("open-note").onclick = () => invokePath("open_note", view.source, view.note);
  el("open-folder").onclick = () => invokePath("open_folder", view.source);
  el("connect-source").onclick = async () => {
    const result = await window.pywebview.api.connect_douyin(view.source);
    el("status").textContent = result.error || tr("抖音登录窗口已打开。");
  };
  el("connect-platform").onclick = async () => {
    const result = await window.pywebview.api.connect_douyin(currentSource()?.is_douyin ? view.source : null);
    el("settings-error").textContent = result.error || tr("抖音登录窗口已打开。");
  };
  el("preview-tab").onclick = () => selectTab("preview");
  el("back-to-reading").onclick = () => selectTab("preview");
  el("activity-tab").onclick = () => selectTab("activity");
  el("filter").oninput = () => {
    renderNotes();
    const visible = visibleNotes();
    if (!visible.some(note => note.id === view.note)) chooseNote(visible[0]?.id || null);
  };
  el("article").onclick = event => {
    const link = event.target.closest("a[data-original], a[data-video]");
    if (!link) return;
    event.preventDefault();
    if (link.dataset.video) invokePath("open_video", view.source, view.note);
    else invokePath("open_original", link.dataset.original);
  };
  el("update").onclick = async () => {
    if (!view.state.sources.length) {
      sourceDialog();
      return;
    }
    el("update").disabled = true;
    selectTab("activity");
    const result = await window.pywebview.api.update();
    await applyState(result);
    if (result.error) el("status").textContent = result.error;
    else poll();
  };
  el("source-form").onsubmit = async event => {
    event.preventDefault();
    const button = el("save-source");
    button.disabled = true;
    try {
      const result = await window.pywebview.api.save_source({
        current: event.currentTarget.dataset.current, name: el("source-name").value,
        platform: el("source-platform").value,
        root: el("source-root").value,
        url: el("source-url").value, feed: el("source-feed").value, full: el("source-full").checked,
      });
      if (result.error) {
        el("source-error").textContent = result.error;
        return;
      }
      if (!el("source-form").dataset.current) view.collapsed.delete(el("source-platform").value);
      el("source-dialog").close();
      selectTab("activity");
      await applyState(await window.pywebview.api.state());
      await chooseSource(result.name);
      poll();
    } finally {
      button.disabled = false;
    }
  };
  el("settings").onclick = () => {
    const preferences = view.state.preferences;
    view.storageLoaded = false;
    el("language").value = preferences.language;
    el("theme").value = preferences.theme;
    const speech = preferences.transcription;
    el("transcription-mode").value = speech.mode;
    el("transcription-local-model").value = speech.local_model;
    el("transcription-base").value = speech.base_url;
    el("transcription-model-id").value = speech.api_model;
    el("transcription-key").value = "";
    el("transcription-clear").checked = false;
    el("transcription-clear-row").hidden = !speech.has_key;
    el("transcription-key-status").textContent = tr(speech.has_key ?
      "已保存密钥。同一地址留空即可沿用，切换地址请填写新密钥。" : "密钥由当前 Windows 账户加密保存。");
    showTranscriptionMode();
    el("settings-error").textContent = "";
    settingsSection("looks");
    el("settings-dialog").showModal();
  };
  el("settings-form").onsubmit = async event => {
    event.preventDefault();
    const button = event.submitter;
    button.disabled = true;
    try {
      const result = await window.pywebview.api.save_preferences({
        language: el("language").value, theme: el("theme").value,
        transcription: {
          mode: el("transcription-mode").value, local_model: el("transcription-local-model").value,
          base_url: el("transcription-base").value, api_model: el("transcription-model-id").value,
          api_key: el("transcription-key").value, clear_key: el("transcription-clear").checked,
        },
      });
      if (result.error) {
        el("settings-error").textContent = result.error;
      } else {
        el("transcription-key").value = "";
        el("settings-dialog").close();
        await applyState(result, true);
      }
    } finally {
      button.disabled = false;
    }
  };
  for (const button of document.querySelectorAll("[data-settings-tab]")) {
    button.onclick = () => settingsSection(button.dataset.settingsTab);
  }
  for (const button of document.querySelectorAll("[data-close]")) {
    button.onclick = () => button.closest("dialog").close();
  }
  el("refresh-storage").onclick = showStorage;
  el("transcription-mode").onchange = showTranscriptionMode;
  el("settings-dialog").onclose = () => { el("transcription-key").value = ""; };
}

function showTranscriptionMode() {
  const remote = el("transcription-mode").value === "api";
  el("transcription-api").hidden = !remote;
  el("transcription-local").hidden = remote;
}

window.addEventListener("pywebviewready", async () => {
  try {
    bind();
    selectTab("preview");
    await applyState(await window.pywebview.api.state());
  } catch {
    el("status").textContent = "界面加载失败。 / Could not load the library.";
  }
}, { once: true });

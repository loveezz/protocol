"use strict";

const $ = id => document.getElementById(id);
const esc = value => String(value).replace(/[&<>"']/g, ch =>
  ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[ch]));
const paths = {
  database:'M3 5a9 3 0 1 0 18 0 9 3 0 1 0-18 0v14a9 3 0 0 0 18 0V5M3 12a9 3 0 0 0 18 0',
  table:'M3 4h18v16H3zM3 10h18M10 10v10', plus:'M5 12h14M12 5v14',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',
  book:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14', arrow:'M6 18 18 6M7 6h11v11',
  refresh:'M20 10a8 8 0 1 0-1 6M20 4v6h-6', x:'M6 6l12 12M18 6 6 18',
  edit:'M4 16 16 4q2-2 4 0t0 4L8 20l-5 1zM14 6l4 4', bin:'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7',
  columns:'M3 4h18v16H3zM9 4v16M15 4v16', link:'M10 14a5 5 0 0 1 0-7l3-3a5 5 0 1 1 7 7l-2 2M14 10a5 5 0 0 1 0 7l-3 3a5 5 0 0 1-7-7l2-2',
  rows:'M4 5h16M4 12h16M4 19h16', key:'M13 8a5 5 0 1 1 5 5l-3-1-3 3v3H9v3H3v-4l10-9',
  left:'M15 5l-7 7 7 7', right:'M9 5l7 7-7 7'
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el => el.outerHTML = icon(el.dataset.icon));

let schema, active, tab = "rows", page = 0, rows = [], sequence = 0, timer;
const size = 25;
const tabs = {rows:"Записи", columns:"Структура", link:"Связи"};
const current = () => schema.tables.find(t => t.name === active);
const keys = () => current().primary;
const base = () => "/admin/tables/" + active;
const button = (action, glyph, label, cls="") =>
  `<button data-action="${action}" class="${cls}">${icon(glyph)}${label}</button>`;
const mini = (action, glyph, label) =>
  `<button data-action="${action}" title="${label}" aria-label="${label}" class="mini ${glyph}">${icon(glyph)}</button>`;

async function request(path, method="GET", body) {
  const options = {method};
  if (body !== undefined) {
    options.headers = {"Content-Type":"application/json"};
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  if (response.status === 204) return;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw Error(data.detail || "Ошибка сервера. Обновите схему.");
  return data;
}

function notify(message) {
  clearTimeout(timer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  timer = setTimeout(() => $("toast").hidden = true, 4300);
}

function sidebar() {
  const filter = $("search").value.trim().toLowerCase();
  $("database").textContent = schema.database;
  $("count").textContent = schema.tables.length;
  $("tables").innerHTML = schema.tables.filter(t => t.name.toLowerCase().includes(filter))
    .map(t => `<button data-table="${esc(t.name)}" class="${t.name === active ? 'selected':''}">${icon("table")}<span>${esc(t.name)}</span></button>`)
    .join("") || `<small>${filter ? "Нет совпадений" : "Пока нет таблиц"}</small>`;
  $("warning").hidden = !schema.skipped.length;
  $("warning").textContent = "Не поддерживаются имена со спецсимволами или таблицы без столбцов: " + schema.skipped.join(", ");
}

function select(name, view="rows") {
  active = name;
  page = 0;
  tab = view;
  render();
}

async function reload() {
  try {
    schema = await request("/admin/refresh","POST");
    select(current()?.name || schema.tables[0]?.name, tab);
    notify("Схема обновлена");
  } catch (e) { notify(e.message); }
}

const blank = (glyph, title, note, action="") =>
  `<div class="blank"><span>${icon(glyph)}</span><h2>${title}</h2><p>${note}</p>${action}</div>`;
const grid = (head, body) => `<div class="scroll"><table><thead><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;

async function render() {
  const run = ++sequence;
  sidebar();
  const t = current();
  if (!t) {
    $("content").innerHTML = `<div class="panel welcome">${blank("table","Создайте первую таблицу",
      "В схеме public пока нет доступных таблиц. После создания таблицы её API появится в Swagger.",
      button("new","plus","Создать таблицу","primary"))}</div>`;
    return;
  }
  const actions = {rows:"Добавить запись", columns:"Добавить столбец", link:"Создать связь"};
  $("content").innerHTML = `<div class="line"><h1>${esc(t.name)}</h1>${button("drop","bin","Удалить таблицу","danger")}</div>
    <div class="tabs">${Object.keys(tabs).map(k => button(k, k, tabs[k], k === tab ? "on" : "")).join("")}</div>
    <div class="line bar"><code>/api/${esc(t.name)}</code>${button("add","plus",actions[tab],"primary")}</div>
    <div class="panel" id="panel"></div>`;
  const panel = $("panel");
  if (tab === "columns") {
    panel.innerHTML = grid(["Столбец","Тип данных","Ограничения",""],t.columns.map((c,i) =>
      `<tr><td><strong>${esc(c.name)}</strong></td><td><code>${esc(c.type)}</code></td>
      <td>${[c.primary && "PRIMARY KEY", !c.nullable && "NOT NULL", c.unique && !c.primary && "UNIQUE", c.generated && "AUTO"].filter(Boolean).map(s=>`<mark>${s}</mark>`).join("") || "—"}</td>
      <td>${c.primary ? "" : mini("delcol:"+i,"bin","Удалить столбец")}</td></tr>`).join(""));
    return;
  }
  if (tab === "link") {
    panel.innerHTML = t.relations.length ? grid(["Внешний ключ","Ссылка на столбец","Ограничение",""], t.relations.map((r,i) =>
      `<tr><td>${esc(r.column)}</td><td><code>${esc(r.target)}</code></td><td>${esc(r.name)}</td><td>${mini("unlink:"+i,"bin","Удалить связь")}</td></tr>`).join(""))
      : blank("link","Нет исходящих связей","Свяжите столбец этой таблицы с уникальным столбцом другой таблицы.");
    return;
  }
  panel.innerHTML = '<p class="hint">Загрузка записей…</p>';
  try {
    const data = await request(`/api/${active}?offset=${page*size}&limit=${size+1}`);
    if (run !== sequence) return;
    if (!data.length && page) { page--; return render(); }
    rows = data.slice(0,size);
    const head = t.columns.map(c=>`<div>${c.primary ? icon("key") : ""}${esc(c.name)}</div><small>${esc(c.type)}</small>`);
    if (keys().length) head.push("");
    panel.innerHTML = grid(head,rows.map((row,i) =>
      `<tr>${t.columns.map(c => {
        const value = row[c.name];
        const str = esc(typeof value === "object" ? JSON.stringify(value) : value);
        return `<td title="${str}">${value === null ? '<em>NULL</em>' : str}</td>`;
      }).join("")}${keys().length ? `<td class="actions">${mini("edit:"+i,"edit","Изменить запись")}${mini("delrow:"+i,"bin","Удалить запись")}</td>` : ""}</tr>`).join(""))
      + (rows.length ? "" : blank("rows","Таблица пуста","Добавьте запись, чтобы увидеть её здесь."))
      + (!keys().length ? '<p class="hint">Без первичного ключа доступны только просмотр и добавление.</p>' : "")
      + `<footer><small>${rows.length ? `Записи ${page*size+1}–${page*size+rows.length}` : "0 записей"}</small>
      <button data-action="prev" aria-label="Назад" ${!page?"disabled":""}>${icon("left")}</button>
      <button data-action="next" aria-label="Вперёд" ${data.length<=size?"disabled":""}>${icon("right")}</button></footer>`;
  } catch(e) { if (run === sequence) panel.textContent = e.message; }
}

function modal(title, fields, label, save, danger=false) {
  $("title").textContent = title;
  $("fields").innerHTML = fields;
  $("error").hidden = true;
  $("submit").className = danger ? "red" : "primary";
  $("submit").textContent = label;
  $("form").onsubmit = async e => {
    e.preventDefault();
    if ($("submit").disabled) return;
    $("submit").disabled = true;
    try {
      await save();
      $("dialog").close();
      render();
      notify("Изменения сохранены");
    } catch (e) {
      $("error").textContent = e.message;
      $("error").hidden = false;
    } finally { $("submit").disabled = false; }
  };
  $("dialog").showModal();
}

const nameInput = (label, placeholder) =>
  `<label>${label}<input required id="name" maxlength="63" pattern="[A-Za-z_][A-Za-z0-9_]{0,62}" placeholder="${placeholder}" title="Латинские буквы, цифры и _. Начните с буквы или _."></label>`;
const options = items => items.map(v=>`<option>${esc(v)}</option>`).join("");

function newTable() {
  modal("Создать таблицу", nameInput("Имя таблицы","products") +
    '<p>Первичный ключ <code>id</code> создастся автоматически. Добавить столбцы можно во вкладке «Структура».</p>', "Создать", async () => {
    const name = $("name").value;
    schema = await request("/admin/tables","POST",{name});
    $("search").value = "";
    active = name;
    page = 0;
    tab = "columns";
  });
}

function column() {
  modal("Добавить столбец", nameInput("Имя столбца","price") +
    `<label>Тип данных<select id="type">${options(schema.types)}</select></label>
    <label class="inline"><input type="checkbox" id="required">Обязательное значение (NOT NULL)</label>
    <label class="inline"><input type="checkbox" id="unique">Уникальное значение (UNIQUE)</label>`, "Добавить", async () => {
    schema = await request(base()+"/columns","POST",{name:$("name").value,type:$("type").value,nullable:!$("required").checked,unique:$("unique").checked});
  });
}

function relation() {
  const sources = current().columns.filter(c=>!c.generated);
  if (!sources.length) return notify("Сначала добавьте столбец для внешнего ключа в «Структуре».");
  modal("Создать связь", `<label>Столбец в ${esc(active)}<select id="source">${options(sources.map(c=>c.name))}</select></label>
    <label>Целевая таблица<select id="target">${options(schema.tables.map(t=>t.name))}</select></label>
    <label>Столбец с уникальными значениями<select id="reference" required></select></label>
    <p>Проверьте совместимость типов. Все заполненные значения должны существовать в целевой таблице.</p>`, "Создать связь", async () => {
    schema = await request(base()+"/relations","POST",{column:$("source").value,target:$("target").value,reference:$("reference").value});
  });
  const targets = () => {
    const table = schema.tables.find(t=>t.name===$("target").value);
    $("reference").innerHTML = options(table.columns.filter(c=>c.unique).map(c=>c.name));
  };
  $("target").onchange = targets;
  targets();
}

function drop(name, title, path, note) {
  modal(title, `<p>${note} Для подтверждения введите <strong>${esc(name)}</strong>.</p>
    <label>Имя объекта<input id="confirm" required autocomplete="off"></label>`, "Удалить", async () => {
    schema = await request(path, "DELETE", {confirm:$("confirm").value});
    if (!current()) { active=schema.tables[0]?.name; tab="rows"; page=0; }
  },true);
}

function itemURL(row) {
  const parts = keys().map(k=>row[k]);
  return "/api/"+active+"/"+encodeURIComponent(parts.length === 1 ? parts[0] : JSON.stringify(parts));
}

function record(row) {
  const cols = current().columns.filter(c=>!c.generated && !(row && c.primary));
  if (row && !cols.length) return notify("В этой таблице нет редактируемых столбцов.");
  const fields = cols.map((c,i) => {
    const v = row?.[c.name];
    const value = v == null ? "" : /JSON/.test(c.type) ? JSON.stringify(v) : String(v);
    const input = c.type === "BOOLEAN"
      ? `<select id="v${i}"><option value="">—</option><option ${v===true?"selected":""}>true</option><option ${v===false?"selected":""}>false</option></select>`
      : /JSON|TEXT/.test(c.type) ? `<textarea id="v${i}">${esc(value)}</textarea>`
      : `<input id="v${i}" value="${esc(value)}" ${c.type==="DATE"?'type="date"':""}>`;
    return `<div><label>${esc(c.name)}${!c.nullable && !c.default?" *":""} <small>${esc(c.type)}</small>${input}</label>
      ${c.nullable?`<label class="inline"><input id="null${i}" type="checkbox" ${v===null?"checked":""}> NULL</label>`:""}</div>`;
  }).join("");
  modal(row?"Изменить запись":"Добавить запись", fields || "<p>Все поля заполняются автоматически.</p>", row?"Сохранить":"Добавить", async () => {
    const body = Object.create(null);
    cols.forEach((c,i) => {
      const field = $("v"+i);
      const isNull = $("null"+i)?.checked ?? false;
      if (row && !field.dataset.touched && isNull === (row[c.name] === null)) return;
      if (isNull) { body[c.name] = null; return; }
      const raw = field.value;
      if (!row && !raw && (c.nullable || c.default) && !field.dataset.touched) return;
      if (!raw && !/TEXT|CHAR/.test(c.type)) throw Error("Укажите значение для "+c.name);
      if (/JSON/.test(c.type)) {
        try { body[c.name] = JSON.parse(raw); } catch { throw Error("Некорректный JSON в "+c.name); }
      } else body[c.name] = raw;
    });
    if (row && !Object.keys(body).length) throw Error("Нет изменений для сохранения.");
    await request(row?itemURL(row):"/api/"+active, row?"PATCH":"POST", body);
  });
  cols.forEach((c,i)=>{
    const field = $("v"+i);
    field.oninput = () => {
      field.dataset.touched = "1";
      if ($("null"+i)) $("null"+i).checked = false;
    };
  });
}

$("content").onclick = e => {
  const btn = e.target.closest("[data-action]");
  if (!btn) return;
  const [action,i] = btn.dataset.action.split(":");
  if (Object.hasOwn(tabs,action)) return select(active,action);
  switch(action) {
    case "new": return newTable();
    case "add": return ({rows:record,columns:column,link:relation})[tab]();
    case "prev": page--; return render();
    case "next": page++; return render();
    case "edit": return record(rows[i]);
    case "delrow": return modal("Удалить запись",`<p>Запись из ${esc(active)} будет удалена. Отменить действие нельзя.</p>`,"Удалить",async()=>{
      await request(itemURL(rows[i]),"DELETE");
    },true);
    case "drop": return drop(active,"Удалить таблицу",base(),"Все записи и столбцы этой таблицы будут удалены.");
    case "delcol": {
      const col = current().columns[i].name;
      return drop(col,"Удалить столбец",base()+"/columns/"+col,"Все значения этого столбца и его ограничения будут удалены.");
    }
    case "unlink": {
      const name = current().relations[i].name;
      return drop(name,"Удалить связь",base()+"/relations/"+encodeURIComponent(name),"Ограничение внешнего ключа будет удалено. Данные сохранятся.");
    }
  }
};
$("tables").onclick = e => {
  const btn = e.target.closest("[data-table]");
  if (btn) select(btn.dataset.table);
};
$("new").onclick = newTable;
$("search").oninput = sidebar;
$("refresh").onclick = reload;
$("cancel").onclick = $("close").onclick = () => $("dialog").close();
request("/admin/schema").then(data => {
  schema = data;
  select(schema.tables[0]?.name);
}).catch(e => $("content").textContent = e.message);

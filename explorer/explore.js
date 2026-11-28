"use strict";
const $ = (id) => document.getElementById(id);
const kinds = ["address", "block"];
const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const clock = (hour) => String(hour).padStart(2, "0") + ":00";
const number = (n) => n.toLocaleString("en-US");
const cache = new Map();
let meta;
let request = 0;
const downloads = {};

async function json(path) {
  if (!cache.has(path)) {
    const pending = (async () => {
      const response = await fetch("data/" + path);
      if (!response.ok) throw new Error("Archive data unavailable");
      if (!path.endsWith(".gz")) return response.json();
      const stream = response.body.pipeThrough(new DecompressionStream("gzip"));
      return new Response(stream).json();
    })();
    cache.set(path, pending);
    pending.catch(() => cache.delete(path));
    if (cache.size > 24) cache.delete(cache.keys().next().value);
  }
  return cache.get(path);
}

function choose(grain, key) {
  $("grain").value = grain;
  options();
  (grain === "date" ? $("issueDate") : $("periodValue")).value = key;
  void update();
}

function options() {
  const grain = $("grain").value;
  $("valueField").hidden = ["all", "date"].includes(grain);
  $("dateField").hidden = grain !== "date";
  $("valueLabel").textContent = {
    year:"Issue year", month:"Issue month", weekday:"Weekday", hour:"Local hour",
  }[grain] || "";
  const choices = {
    year: [...meta.years].reverse().map((n) => [n, n]),
    month: [...meta.months].reverse().map((n) => [n, n]),
    weekday: weekdays.map((day, i) => [i, day]),
    hour: Array.from({length:24}, (_, i) => [i, clock(i)]),
  }[grain] || [];
  const select = $("periodValue");
  select.replaceChildren(...choices.map(([key, label]) => new Option(label, key)));
}

function tableFor(id, headings) {
  const table = document.createElement("table");
  const header = table.createTHead().insertRow();
  for (const label of headings) {
    const th = document.createElement("th");
    th.scope = "col";
    if (label instanceof HTMLElement) th.append(label);
    else th.textContent = label;
    header.append(th);
  }
  $(id).replaceChildren(table);
  return table.createTBody();
}
function tableText(body, label, values) {
  const row = body.insertRow();
  const title = document.createElement("th");
  title.scope = "row";
  if (label instanceof HTMLElement) title.append(label);
  else title.textContent = label;
  row.append(title);
  for (const text of values) row.insertCell().textContent = text;
  return row;
}
function selectButton(label, target, value) {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.textContent = label;
  btn.onclick = () => choose(target, value);
  return btn;
}
function heatChart(heat) {
  const body = tableFor("heat", ["Day", ...Array.from({length:24}, (_, h) => selectButton(clock(h).slice(0,2), "hour", h))]);
  const max = Math.max(1, ...heat.flat());
  for (let day = 0; day < weekdays.length; day++) {
    const label = weekdays[day];
    const line = tableText(body, selectButton(label.slice(0,3), "weekday", day), heat[day].map(n => n ? number(n) : "·"));
    [...line.cells].slice(1).forEach((cell, hour) => {
      const n = heat[day][hour];
      cell.style.backgroundColor = `rgba(219,115,58,${n ? .11 + .61 * Math.sqrt(n/max) : .04})`;
      cell.title = `${label} ${clock(hour)} · ${number(n)} citations`;
    });
  }
}
function showTrend(data, grain) {
  const max = Math.max(1, ...data.map(([, count]) => count));
  $("trendNote").textContent = grain === "date" ? "Hourly counts for this date." :
    grain === "all" || grain === "hour" || grain === "weekday" ?
      "Yearly counts. Select a bar to inspect that year." :
      "Monthly counts. Select a bar to inspect that month.";
  $("trend").replaceChildren(...data.map(([key, count]) => {
    const target = key.length === 7 ? "month" : key.length === 4 ? "year" : "hour";
    const btn = selectButton(target === "hour" ? clock(Number(key)) : key, target, key);
    btn.title = `${key} · ${number(count)} citations`;
    btn.setAttribute("aria-label", btn.title);
    const fill = document.createElement("i");
    fill.style.height = count ? (3 + 87 * count/max) + "px" : "1px";
    btn.prepend(fill);
    return btn;
  }));
}
async function trends(grain, key, type) {
  const heat = Array.from({length:7}, () => Array(24).fill(0));
  const counts = new Map();
  const add = (key, n) => counts.set(key, (counts.get(key) || 0) + n);
  if (grain === "date") {
    const year = key.slice(0,4);
    const rows = meta.years.includes(Number(year)) ? await json(`daily-${year}.json.gz`) : [];
    const day = (new Date(key + "T00:00:00Z").getUTCDay()+6)%7;
    for (let i=0; i<24; i++) counts.set(String(i), 0);
    for (const [date, hour, id, n] of rows) {
      if (date === key && (type === -1 || type === id)) {
        heat[day][hour] += n;
        add(String(hour), n);
      }
    }
    return {heat, bars:[...counts]};
  }
  const rows = await json(`time-${type === -1 ? "all" : type}.json.gz`).catch((error) => {
    if (type !== -1 && !meta.datedTypes.includes(type)) return [];
    throw error;
  });
  const monthly = grain === "month" || grain === "year";
  const periods = monthly
    ? Array.from({length:12}, (_, i) => key.slice(0,4)+"-"+String(i+1).padStart(2,"0")).filter((k) => k <= meta.latest.slice(0,7))
    : meta.years.map(String);
  for (const period of periods) counts.set(period, 0);
  for (const [month, day, hour, n] of rows) {
    if (monthly && !month.startsWith(key.slice(0,4))) continue;
    if ((grain === "weekday" && day !== Number(key)) || (grain === "hour" && hour !== Number(key))) continue;
    if (grain !== "month" || month === key) heat[day][hour] += n;
    add(monthly ? month : month.slice(0,4), n);
  }
  return {heat, bars:[...counts]};
}
async function ranking(kind, grain, key, type) {
  const shard = grain === "month" || grain === "date" ? "-" + key.slice(0,4) : "";
  if (shard && !meta.years.includes(Number(key.slice(0,4)))) return [];
  const data = await json(`top-${kind}-${grain}${shard}.json.gz`);
  return data.filter(([period, id]) => period === key && id === type).map(([, , place, n]) => [place, n]);
}
async function update() {
  const generation = ++request;
  const grain = $("grain").value;
  const key = grain === "all" ? "all" : (grain === "date" ? $("issueDate") : $("periodValue")).value;
  const type = Number($("violation").value);
  if (!key) return;
  $("status").textContent = "Loading selected totals and rankings…";
  try {
    const [{bars,heat}, ...ranks] = await Promise.all([
      trends(grain, key, type), ...kinds.map((kind) => ranking(kind, grain, key, type)),
    ]);
    if (generation !== request) return;
    showTrend(bars, grain);
    heatChart(heat);
    ranks.forEach((rows, i) => {
      const kind = kinds[i];
      downloads[kind] = rows;
      const table = tableFor(kind, [kind === "address" ? "Address" : "Block", "Citations"]);
      for (const [place,n] of rows) tableText(table, place, [number(n)]);
      if (!rows.length) tableText(table, "No ranked locations for this selection", ["—"]);
      $(kind+"Csv").disabled = !rows.length;
    });
    const dated = heat.flat().reduce((sum, n) => sum+n, 0);
    const total = grain === "all" ? (type === -1 ? meta.records : meta.types[type][2]) : dated;
    $("status").textContent = `${number(total)} citations` + (total > dated ? ` · ${number(total-dated)} with unusable issue times` : "");
  } catch (error) {
    if (generation !== request) return;
    $("status").textContent = "The selected data could not be loaded. Change a filter to retry.";
    for (const id of ["trend", "heat", ...kinds]) $(id).replaceChildren();
  }
}
function csv(kind) {
  const rows = downloads[kind];
  const field = (value) => '"' + String(value).replaceAll('"','""').replace(/^[=+\-@]/, "'$&") + '"';
  const blob = new Blob([[kind + ",citations", ...rows.map(([location,n]) => field(location)+","+n)].join("\r\n")], {type:"text/csv"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `curbside-${kind}-rankings.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
(async () => {
  try {
    meta = await json("source.json");
    $("source").textContent = `${number(meta.records)} citations · ${meta.first} to ${meta.latest} · DataSF revision ${meta.revisionDate.slice(0,10)}`;
    $("issueDate").min = meta.first;
    $("issueDate").max = $("issueDate").value = meta.latest;
    $("violation").append(...meta.types.map(([code, desc], i) =>
      new Option(code ? (desc ? desc + " · " + code : code) : "No published violation code", i)));
    $("grain").onchange = () => { options(); void update(); };
    for (const id of ["violation", "periodValue", "issueDate"]) $(id).onchange = update;
    for (const kind of kinds) $(kind+"Csv").onclick = () => csv(kind);
    await update();
  } catch (error) {
    $("source").textContent = "The citation archive could not be loaded. Reload to try again.";
  }
})();

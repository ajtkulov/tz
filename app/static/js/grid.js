const boot = JSON.parse(document.getElementById("boot").textContent);
const viewerTimezone = boot.viewerTimezone || Intl.DateTimeFormat().resolvedOptions().timeZone;
const joinZone = document.querySelector("#join-form [name=timezone_name]");
if (joinZone && !joinZone.value) joinZone.value = basicHourZone(viewerTimezone);

function basicHourZone(timeZone) {
  const exact = joinZone && [...joinZone.options].some((option) => option.value === timeZone);
  if (exact) return timeZone;
  const hours = wholeHourOffset(timeZone);
  if (hours === 0) return "UTC";
  return hours > 0 ? `Etc/GMT-${hours}` : `Etc/GMT+${-hours}`;
}

function zoneLabel(timeZone) {
  const select = document.querySelector("[name=timezone_name]");
  if (!select) return timeZone;
  const match = [...select.options].find((option) => option.value === timeZone);
  return match && match.value ? match.textContent.trim() : timeZone;
}

function wholeHourOffset(timeZone) {
  const part = new Intl.DateTimeFormat("en-US", {
    timeZone,
    timeZoneName: "shortOffset",
    hour: "2-digit",
  }).formatToParts(new Date()).find((item) => item.type === "timeZoneName");
  const match = (part ? part.value : "GMT").match(/GMT([+-])(\d{1,2})(?::(\d{2}))?/);
  if (!match) return 0;
  const sign = match[1] === "-" ? -1 : 1;
  const minutes = sign * (Number(match[2]) * 60 + Number(match[3] || 0));
  return Math.max(-12, Math.min(14, Math.round(minutes / 60)));
}

const params = new URLSearchParams(location.search);
const view = "month";
let cursor = validDate(params.get("date")) || todayISO();

const gridHost = document.getElementById("grid");
const inspector = document.getElementById("inspector");
const bestList = document.getElementById("best-list");
const showing = document.getElementById("showing");
const joinHint = document.getElementById("join-hint");
const cursorInput = document.getElementById("cursor");

let payload = { participant_count: 0, me: [], slots: [] };
let placed = new Map();
let gesture = null;

document.getElementById("prev").addEventListener("click", () => move(-1));
document.getElementById("next").addEventListener("click", () => move(1));
cursorInput.addEventListener("change", () => {
  cursor = validDate(cursorInput.value) || todayISO();
  render();
});

document.getElementById("copy-link").addEventListener("click", async () => {
  const url = document.getElementById("share-url").textContent.trim();
  const button = document.getElementById("copy-link");
  try {
    await navigator.clipboard.writeText(url);
    button.textContent = "Copied";
  } catch {
    button.textContent = "Select the link";
  }
  setTimeout(() => {
    button.textContent = "Copy link";
  }, 1600);
});

document.querySelectorAll("form.keep-place").forEach((form) => {
  form.addEventListener("submit", () => {
    const viewInput = form.querySelector("[name=view]");
    const cursorField = form.querySelector("[name=cursor]");
    if (viewInput) viewInput.value = view;
    if (cursorField) cursorField.value = cursor;
  });
});

gridHost.addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  gesture = {
    x: event.clientX,
    y: event.clientY,
    cell: event.target.closest("[data-slot]"),
    mode: null,
    paintMode: null,
    slots: new Set(),
  };
});

window.addEventListener("pointermove", (event) => {
  if (!gesture || gesture.mode === "ignore") return;
  const dx = event.clientX - gesture.x;
  const dy = event.clientY - gesture.y;
  if (!gesture.mode) {
    if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return;
    if (Math.abs(dx) > Math.abs(dy) + 4) {
      gesture.mode = "slide";
      gridHost.style.transition = "none";
    } else if (!gesture.cell || !boot.joined) {
      if (!boot.joined && gesture.cell) joinHint.hidden = false;
      gesture.mode = "ignore";
      return;
    } else {
      gesture.mode = "paint";
      gesture.paintMode = gesture.cell.classList.contains("mine") ? "clear" : "select";
      paintCell(gesture.cell, gesture.paintMode, gesture.slots);
    }
  }
  if (gesture.mode === "slide") {
    gridHost.style.transform = `translateX(${Math.max(-96, Math.min(96, dx))}px)`;
    return;
  }
  if (gesture.mode !== "paint") return;
  const target = document.elementFromPoint(event.clientX, event.clientY);
  const cell = target && target.closest("[data-slot]");
  if (cell) paintCell(cell, gesture.paintMode, gesture.slots);
});

window.addEventListener("pointerup", async (event) => {
  if (!gesture) return;
  const current = gesture;
  gesture = null;
  const dx = event.clientX - current.x;
  gridHost.style.transition = "transform 180ms ease";
  gridHost.style.transform = "";
  if (current.mode === "slide") {
    if (dx <= -64) move(1);
    else if (dx >= 64) move(-1);
    return;
  }
  if (current.mode === "paint") {
    await commit({ mode: current.paintMode, slots: current.slots });
    return;
  }
  if (!current.cell || Math.abs(dx) >= 8) return;
  showSlot(slotFromButton(current.cell));
  if (!boot.joined) {
    joinHint.hidden = false;
    return;
  }
  const mode = current.cell.classList.contains("mine") ? "clear" : "select";
  paintCell(current.cell, mode, current.slots);
  await commit({ mode, slots: current.slots });
});

render();

function move(delta) {
  cursor = addMonths(`${cursor.slice(0, 7)}-01`, delta);
  render();
}

async function render() {
  cursorInput.value = cursor;
  document.getElementById("month-label").textContent = monthTitle(cursor);
  document.getElementById("prev").disabled = false;
  document.getElementById("next").disabled = false;
  const url = new URL(location.href);
  url.searchParams.set("view", view);
  url.searchParams.set("date", cursor);
  history.replaceState(null, "", url);
  const zoneName = boot.viewerTimezoneLabel || zoneLabel(viewerTimezone);
  showing.textContent = `Times shown in ${zoneName}. Swipe sideways for another month.`;
  await load();
  draw();
}

async function load() {
  const range = fetchRange();
  const response = await fetch(`/e/${boot.id}/slots?start=${encodeURIComponent(range.start)}&end=${encodeURIComponent(range.end)}`);
  if (!response.ok) {
    gridHost.textContent = "The calendar could not be loaded.";
    return;
  }
  payload = await response.json();
  placed = new Map();
  for (const slot of payload.slots) {
    const place = formatInZone(slot.slot_start_utc, viewerTimezone);
    const key = `${place.date}|${place.minutes}`;
    const list = placed.get(key) || [];
    list.push({ ...slot, offset: place.offset, place });
    placed.set(key, list);
  }
  const people = document.getElementById("people-count");
  if (people) {
    const count = payload.participant_count;
    people.textContent = `${count} ${count === 1 ? "person" : "people"} on this event`;
  }
}

function draw() {
  gridHost.replaceChildren();
  drawMonthHours();
  drawBest();
}

function drawMonthHours() {
  const dates = monthDates(cursor);
  const rows = hourRows(dates);
  const grid = document.createElement("div");
  grid.className = "grid month-hours";
  grid.style.setProperty("--days", String(dates.length));
  grid.appendChild(sticky("", "colhead corner"));
  for (const date of dates) {
    const head = document.createElement("div");
    head.className = "colhead";
    const dow = document.createElement("span");
    dow.className = "dow";
    dow.textContent = weekdayName(date);
    const dom = document.createElement("span");
    dom.className = "dom";
    dom.textContent = String(Number(date.slice(8, 10)));
    head.append(dow, dom);
    grid.appendChild(head);
  }
  for (const minutes of rows) {
    grid.appendChild(sticky(formatClock(minutes), "time"));
    for (const date of dates) {
      const slots = placed.get(`${date}|${minutes}`) || [];
      if (!slots.length) {
        const outside = document.createElement("div");
        outside.className = "cell outside";
        grid.appendChild(outside);
      } else if (slots.length === 1) {
        grid.appendChild(slotButton(slots[0], false));
      } else {
        const stack = document.createElement("div");
        stack.className = "stack";
        for (const slot of slots) stack.appendChild(slotButton(slot, true));
        grid.appendChild(stack);
      }
    }
  }
  gridHost.appendChild(grid);
}

function hourRows() {
  const rows = [];
  for (let minutes = 0; minutes < 24 * 60; minutes += 30) rows.push(minutes);
  return rows;
}

function drawClock() {
  const dates = view === "day" ? [cursor] : weekDates(cursor);
  const grid = document.createElement("div");
  grid.className = `grid ${view}`;
  grid.appendChild(sticky(""));
  for (const date of dates) {
    const head = sticky(labelDay(date), "colhead");
    grid.appendChild(head);
  }
  for (let minutes = 0; minutes < 24 * 60; minutes += 30) {
    grid.appendChild(Object.assign(sticky(formatClock(minutes), "time")));
    for (const date of dates) {
      const slots = placed.get(`${date}|${minutes}`) || [];
      if (!slots.length) {
        const outside = document.createElement("div");
        outside.className = "cell outside";
        grid.appendChild(outside);
      } else if (slots.length === 1) {
        grid.appendChild(slotButton(slots[0], false));
      } else {
        const stack = document.createElement("div");
        stack.className = "stack";
        for (const slot of slots) stack.appendChild(slotButton(slot, true));
        grid.appendChild(stack);
      }
    }
  }
  gridHost.appendChild(grid);
  const firstOpen = grid.querySelector("button.cell");
  if (firstOpen) {
    const top = firstOpen.getBoundingClientRect().top - gridHost.getBoundingClientRect().top;
    gridHost.scrollTop += top - 36;
  }
}

function drawMonth() {
  const [year, month] = cursor.split("-").map(Number);
  const first = `${year}-${String(month).padStart(2, "0")}-01`;
  const grid = document.createElement("div");
  grid.className = "grid month";
  for (const name of ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]) {
    grid.appendChild(sticky(name, "dow"));
  }
  for (const date of monthCells(first)) {
    const inMonth = Number(date.slice(5, 7)) === month;
    const summary = summarizeDates(new Set([date]));
    const button = document.createElement("button");
    button.type = "button";
    button.className = "daycell" + (inMonth && summary.any ? "" : " outside");
    button.disabled = !(inMonth && (summary.any || withinEvent(date)));
    const style = summary.any ? heat(summary.max, payload.participant_count) : null;
    if (style && inMonth) {
      button.style.background = style.background;
      button.style.color = style.color;
    }
    const num = document.createElement("span");
    num.className = "num";
    num.textContent = String(Number(date.slice(8, 10)));
    button.appendChild(num);
    if (inMonth && summary.any) {
      const count = document.createElement("span");
      count.className = "count";
      count.textContent = String(summary.max);
      button.appendChild(count);
      button.addEventListener("click", () => {
        view = "day";
        cursor = clampDate(date);
        render();
      });
      button.addEventListener("pointerenter", () => {
        if (summary.best) showSlot(summary.best);
      });
    }
    grid.appendChild(button);
  }
  gridHost.appendChild(grid);
}

function drawYear() {
  const year = Number(cursor.slice(0, 4));
  const grid = document.createElement("div");
  grid.className = "grid year";
  const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  names.forEach((name, index) => {
    const month = index + 1;
    const prefix = `${year}-${String(month).padStart(2, "0")}`;
    const dates = new Set(payload.slots.map((slot) => formatInZone(slot.slot_start_utc, viewerTimezone).date).filter((date) => date.startsWith(prefix)));
    const summary = summarizeDates(dates);
    const button = document.createElement("button");
    button.type = "button";
    button.className = "monthcell" + (summary.any ? "" : " outside");
    const style = summary.any ? heat(summary.max, payload.participant_count) : null;
    if (style) {
      button.style.background = style.background;
      button.style.color = style.color;
    }
    const title = document.createElement("span");
    title.className = "name";
    title.textContent = `${name} ${year}`;
    button.appendChild(title);
    if (summary.any) {
      const count = document.createElement("span");
      count.className = "count";
      count.textContent = String(summary.max);
      button.appendChild(count);
    }
    const monthDate = `${prefix}-01`;
    button.addEventListener("click", () => {
      cursor = monthDate;
      render();
    });
    grid.appendChild(button);
  });
  gridHost.appendChild(grid);
}

function drawBest() {
  bestList.replaceChildren();
  const groups = bestGroups(slotsInView()).slice(0, 8);
  if (!groups.length) {
    const item = document.createElement("li");
    item.className = "muted";
    item.textContent = "No one has marked a time in this view.";
    bestList.appendChild(item);
    return;
  }
  for (const group of groups) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${rangeLabel(group)} · ${group.count} · ${group.usernames.join(", ")}`;
    button.addEventListener("click", () => showSlot(group.start));
    item.appendChild(button);
    bestList.appendChild(item);
  }
}

function slotButton(slot, showOffset) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "cell" + (payload.me.includes(slot.slot_start_utc) ? " mine" : "");
  button.dataset.slot = slot.slot_start_utc;
  const style = heat(slot.count, payload.participant_count);
  button.style.background = style.background;
  button.style.color = style.color;
  const count = document.createElement("span");
  count.className = "count";
  count.textContent = String(slot.count);
  button.appendChild(count);
  if (showOffset) {
    const offset = document.createElement("span");
    offset.className = "offset";
    offset.textContent = slot.offset;
    button.appendChild(offset);
  }
  button.addEventListener("pointerenter", () => showSlot(slot));
  return button;
}

function paintCell(button, mode, bucket) {
  const slot = button.dataset.slot;
  if (!slot || bucket.has(slot)) return;
  bucket.add(slot);
  button.classList.toggle("mine", mode === "select");
}

function slotFromButton(button) {
  return payload.slots.find((slot) => slot.slot_start_utc === button.dataset.slot);
}

async function commit(pending) {
  if (!pending.slots.size) return;
  const focus = [...pending.slots][0];
  const response = await fetch(`/e/${boot.id}/slots`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slots: [...pending.slots], selected: pending.mode === "select" }),
  });
  if (!response.ok && response.status === 401) joinHint.hidden = false;
  await load();
  draw();
  const updated = payload.slots.find((slot) => slot.slot_start_utc === focus);
  if (updated) showSlot(updated);
}

function showSlot(slot) {
  if (!slot) return;
  const place = formatInZone(slot.slot_start_utc, viewerTimezone);
  inspector.replaceChildren();
  const when = document.createElement("p");
  when.className = "when";
  when.textContent = `${labelDay(place.date)} ${formatClock(place.minutes)} ${place.offset}`.trim();
  const tally = document.createElement("p");
  tally.className = "tally";
  tally.textContent = slot.count === 0 ? "0 people" : `${slot.count} of ${payload.participant_count}`;
  inspector.appendChild(when);
  inspector.appendChild(tally);
  const list = document.createElement("ul");
  list.id = "name-list";
  if (!slot.usernames.length) {
    const item = document.createElement("li");
    item.className = "muted";
    item.textContent = "No one yet";
    list.appendChild(item);
  } else {
    for (const name of slot.usernames) {
      const item = document.createElement("li");
      item.textContent = name;
      list.appendChild(item);
    }
  }
  inspector.appendChild(list);
}

function slotsInView() {
  if (view === "day") return summarizeList(new Set([cursor]));
  if (view === "week") return summarizeList(new Set(weekDates(cursor)));
  if (view === "month") {
    const month = cursor.slice(0, 7);
    return payload.slots.filter((slot) => formatInZone(slot.slot_start_utc, viewerTimezone).date.startsWith(month));
  }
  const year = cursor.slice(0, 4);
  return payload.slots.filter((slot) => formatInZone(slot.slot_start_utc, viewerTimezone).date.startsWith(year));
}

function summarizeList(dates) {
  return payload.slots.filter((slot) => dates.has(formatInZone(slot.slot_start_utc, viewerTimezone).date));
}

function summarizeDates(dates) {
  let max = 0;
  let any = false;
  let best = null;
  for (const slot of payload.slots) {
    const place = formatInZone(slot.slot_start_utc, viewerTimezone);
    if (!dates.has(place.date)) continue;
    any = true;
    if (best === null || slot.count > max) {
      max = slot.count;
      best = slot;
    }
  }
  return { any, max, best };
}

function bestGroups(slots) {
  const sorted = slots.filter((slot) => slot.count > 0).sort((a, b) => a.slot_start_utc.localeCompare(b.slot_start_utc));
  const groups = [];
  for (const slot of sorted) {
    const namesKey = slot.usernames.join("\0");
    const last = groups[groups.length - 1];
    const follows = last && last.endMs + 30 * 60 * 1000 === Date.parse(slot.slot_start_utc);
    if (last && follows && last.count === slot.count && last.namesKey === namesKey) {
      last.end = slot;
      last.endMs = Date.parse(slot.slot_start_utc);
    } else {
      groups.push({
        count: slot.count,
        namesKey,
        usernames: slot.usernames,
        start: slot,
        end: slot,
        endMs: Date.parse(slot.slot_start_utc),
      });
    }
  }
  groups.sort((a, b) => b.count - a.count || a.start.slot_start_utc.localeCompare(b.start.slot_start_utc));
  return groups;
}

function rangeLabel(group) {
  const start = formatInZone(group.start.slot_start_utc, viewerTimezone);
  const endMoment = new Date(Date.parse(group.end.slot_start_utc) + 30 * 60 * 1000);
  const end = formatInZone(endMoment.toISOString().replace(".000Z", "Z"), viewerTimezone);
  if (start.date === end.date) {
    return `${labelDay(start.date)} ${formatClock(start.minutes)}–${formatClock(end.minutes)}`;
  }
  return `${labelDay(start.date)} ${formatClock(start.minutes)} – ${labelDay(end.date)} ${formatClock(end.minutes)}`;
}

function fetchRange() {
  const dates = monthDates(cursor);
  return {
    start: zonedStamp(addDays(dates[0], -2), viewerTimezone),
    end: zonedStamp(addDays(dates[dates.length - 1], 3), viewerTimezone),
  };
}

function sticky(text, className) {
  const node = document.createElement("div");
  node.className = className || "colhead";
  node.textContent = text;
  return node;
}

function heat(count, total) {
  const t = total > 0 ? count / total : 0;
  const from = [239, 234, 225];
  const to = [14, 107, 82];
  const rgb = from.map((value, index) => Math.round(value + (to[index] - value) * t));
  return {
    background: `rgb(${rgb.join(",")})`,
    color: t > 0.62 ? "#f7fbf8" : "#1c1915",
  };
}

function validDate(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value || "") ? value : "";
}

function clampDate(value) {
  return validDate(value) || todayISO();
}

function withinEvent() {
  return true;
}

function todayISO() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function monthOverlaps() {
  return true;
}

function monthDates(iso) {
  const [year, month] = iso.split("-").map(Number);
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const prefix = `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}`;
  return Array.from({ length: last }, (_, index) => `${prefix}-${String(index + 1).padStart(2, "0")}`);
}

function monthTitle(iso) {
  const [year, month] = iso.split("-").map(Number);
  const name = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][month - 1];
  return `${name} ${year}`;
}

function weekdayName(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][new Date(Date.UTC(year, month - 1, day)).getUTCDay()];
}

function addDays(iso, days) {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

function addMonths(iso, count) {
  const [year, month] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1 + count, 1));
  return date.toISOString().slice(0, 10);
}

function addYears(iso, count) {
  const year = Number(iso.slice(0, 4)) + count;
  return clampDate(`${year}${iso.slice(4)}`);
}

function weekDates(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  const offset = (date.getUTCDay() + 6) % 7;
  const start = addDays(iso, -offset);
  return Array.from({ length: 7 }, (_, index) => addDays(start, index));
}

function monthCells(firstOfMonth) {
  const start = weekDates(firstOfMonth)[0];
  const month = firstOfMonth.slice(0, 7);
  const cells = [];
  for (let index = 0; index < 42; index += 1) {
    const date = addDays(start, index);
    cells.push(date);
    const finishedWeek = (index + 1) % 7 === 0;
    const next = addDays(date, 1);
    if (finishedWeek && next.slice(0, 7) > month) break;
  }
  return cells;
}

function labelDay(iso) {
  const [year, month, day] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  const weekday = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][date.getUTCDay()];
  const monthName = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][month - 1];
  return `${weekday} ${monthName} ${day}`;
}

function formatClock(minutes) {
  const hours = Math.floor(minutes / 60);
  const mins = minutes % 60;
  return `${String(hours).padStart(2, "0")}:${String(mins).padStart(2, "0")}`;
}

function formatInZone(utcISO, timeZone) {
  const date = new Date(utcISO);
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "shortOffset",
  });
  const parts = Object.fromEntries(formatter.formatToParts(date).map((part) => [part.type, part.value]));
  let hour = parts.hour;
  if (hour === "24") hour = "00";
  return {
    date: `${parts.year}-${parts.month}-${parts.day}`,
    minutes: Number(hour) * 60 + Number(parts.minute),
    offset: parts.timeZoneName || "",
  };
}

function zonedStamp(isoDate, timeZone) {
  const [year, month, day] = isoDate.split("-").map(Number);
  let utc = Date.UTC(year, month - 1, day, 0, 0, 0);
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  for (let attempt = 0; attempt < 4; attempt += 1) {
    const parts = Object.fromEntries(formatter.formatToParts(new Date(utc)).map((part) => [part.type, part.value]));
    const hour = parts.hour === "24" ? 0 : Number(parts.hour);
    const asUTC = Date.UTC(Number(parts.year), Number(parts.month) - 1, Number(parts.day), hour, Number(parts.minute), Number(parts.second));
    const target = Date.UTC(year, month - 1, day, 0, 0, 0);
    const diff = asUTC - target;
    if (diff === 0) break;
    utc -= diff;
  }
  return new Date(utc).toISOString().replace(".000Z", "Z");
}

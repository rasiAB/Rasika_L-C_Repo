"use strict";

const TOKEN_KEY = "cargomatch.token";
const TAB_KEY = "cargomatch.tab";
const REFRESH_MS = 15000;
const TOAST_MS = 4000;
const PROGRESS = [
  ["confirmed", "Confirmed"],
  ["accepted", "Accepted"],
  ["picked_up", "Picked up"],
  ["delivered", "Delivered"],
];
const BADGES = {
  shipper: { "My bookings": "bookings", Alerts: "alerts" },
  provider: { Vehicles: "vehicles", Drivers: "drivers", Trips: "trips", Bookings: "bookings", Alerts: "alerts" },
  driver: { Requests: "requests", "Current job": "jobs", Profile: "alerts" },
};

const screen = document.getElementById("screen");
const messageBox = document.getElementById("message");
const account = document.getElementById("account");
const accountName = document.getElementById("account-name");

const state = {
  user: null, options: {}, panel: null, render: 0, fields: 0, wizard: null, busy: 0, timer: 0, toast: 0,
};

// DOM helpers

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") {
      node.textContent = value;
    } else if (key === "className") {
      node.className = value;
    } else if (key.startsWith("on")) {
      node.addEventListener(key.slice(2), value);
    } else {
      node.setAttribute(key, value);
    }
  }
  node.append(...children.filter(Boolean));
  return node;
}

function button(label, onClick, className = "") {
  const node = el("button", { type: "button", className, text: label });
  node.addEventListener("click", () => guarded(node, onClick));
  return node;
}

async function guarded(control, action) {
  clearMessage();
  control.disabled = true;
  state.busy += 1;
  try {
    await action();
  } catch (error) {
    showError(error);
  } finally {
    control.disabled = false;
    state.busy -= 1;
  }
}

function statusLabel(status) {
  return el("span", { className: `status ${status}`, text: status.replaceAll("_", " ") });
}

function empty(text) {
  return el("p", { className: "empty", text });
}

function details(text) {
  return el("p", { className: "details", text });
}

function reasons(items) {
  return el("ul", { className: "reasons" }, items.map((item) => el("li", { text: item })));
}

function row(title, status, lines = [], actions = []) {
  const extra = el("div", { className: "extra" });
  const node = el("div", { className: "row" }, [
    el("div", { className: "row-head" }, [
      el("h3", { text: title }),
      status ? statusLabel(status) : null,
    ]),
    ...lines.map((line) => (typeof line === "string" ? details(line) : line)),
    actions.length ? el("div", { className: "actions" }, actions) : null,
    extra,
  ]);
  node.extra = extra;
  return node;
}

function rows(items, build, emptyText) {
  if (!items.length) {
    return empty(emptyText);
  }
  return el("div", { className: "rows" }, items.map(build));
}

function fold(title, content) {
  return el("details", {}, [el("summary", { text: title }), content]);
}

// Forms

function field(spec) {
  let control;
  if (spec.options) {
    control = select(spec.name, spec.options);
  } else if (spec.type === "hidden") {
    control = el("input", { name: spec.name, type: "hidden", value: spec.value || "" });
  } else {
    control = el("input", { name: spec.name, type: spec.type || "text" });
    for (const key of ["min", "step", "maxlength", "inputmode", "autocomplete", "pattern"]) {
      if (spec[key] !== undefined) {
        control.setAttribute(key, spec[key]);
      }
    }
  }
  control.required = spec.type !== "hidden" && !spec.optional;
  if (spec.key) {
    control.dataset.key = spec.key;
  }
  if (spec.type === "hidden") {
    return control;
  }
  return labelled(spec.label, control);
}

function labelled(text, control, className = "") {
  state.fields += 1;
  control.id = `field-${state.fields}`;
  return el("div", { className: `field ${className}`.trim() }, [
    el("label", { for: control.id, text }),
    control,
  ]);
}

function select(name, options) {
  const node = el("select", { name });
  for (const option of options) {
    const [value, label] = Array.isArray(option) ? option : [option, option];
    node.append(el("option", { value: String(value), text: label }));
  }
  return node;
}

function form(specs, submitLabel, onSubmit, className = "stack") {
  const submit = el("button", { type: "submit", text: submitLabel });
  const node = el("form", { className }, [...specs.map(field), submit]);
  node.addEventListener("submit", (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(node));
    guarded(submit, () => onSubmit(values, node));
  });
  return node;
}

function createForm(specs, submitLabel, path) {
  return form(specs, submitLabel, (values) => act(path, values));
}

const phoneField = (name, label) => ({
  name, label, type: "tel", inputmode: "numeric", maxlength: "10", pattern: "[0-9]{10}",
});
const weightField = (name, label) => ({ name, label, type: "number", min: "0.01", step: "any" });
const locationField = (name, label) => ({
  name, label, options: [["", "Choose a location"], ...state.options.locations],
});
const momentField = (name, label) => ({ name, label, type: "datetime-local" });
const dateField = (name, label) => ({ name, label, type: "date" });

function keyed(prefix, specs) {
  return specs.map((spec) => ({ ...spec, key: `${prefix}-${spec.name}` }));
}

// Messages and requests

function showMessage(text, kind) {
  messageBox.textContent = text;
  messageBox.className = `message ${kind}`;
  messageBox.hidden = false;
  clearTimeout(state.toast);
  state.toast = setTimeout(clearMessage, TOAST_MS);
}

function clearMessage() {
  messageBox.textContent = "";
  messageBox.hidden = true;
}

function showError(error) {
  showMessage(error.message || "Something went wrong", "error");
}

async function api(path, body = {}) {
  const headers = { "Content-Type": "application/json" };
  const token = sessionStorage.getItem(TOKEN_KEY);
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  let response;
  try {
    response = await fetch(path, { method: "POST", headers, body: JSON.stringify(body) });
  } catch {
    throw new Error("Cannot reach the CargoMatch server");
  }
  const data = await response.json();
  if (response.status === 401 && token && path !== "/api/login") {
    signOut();
  }
  if (!response.ok) {
    throw new Error(data.error || "Request failed");
  }
  return data;
}

async function act(path, body, refresh = true) {
  const data = await api(path, body);
  if (data.message) {
    showMessage(data.message, "success");
  }
  if (refresh) {
    await renderTab();
  }
  return data;
}

// Sign in

function signIn(data) {
  sessionStorage.setItem(TOKEN_KEY, data.token);
  sessionStorage.removeItem(TAB_KEY);
  showMessage(data.message, "success");
  return openDashboard(data.user);
}

function signOut() {
  stopRefresh();
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(TAB_KEY);
  state.user = null;
  state.panel = null;
  state.wizard = null;
  account.hidden = true;
  showAuth("Log in");
}

function showAuth(choice) {
  const tabs = ["Log in", "Register"].map((name) =>
    button(name, () => {
      showAuth(name);
    }, name === choice ? "tab active" : "tab"),
  );
  const content = choice === "Log in" ? loginForm() : registerForm();
  screen.replaceChildren(el("section", { className: "auth" }, [
    el("nav", { className: "tabs" }, tabs),
    el("div", { className: "panel" }, [el("h2", { text: choice }), content]),
  ]));
}

function loginForm() {
  return form([
    { ...phoneField("phone", "Phone"), autocomplete: "username" },
    { name: "password", label: "Password", type: "password", autocomplete: "current-password" },
  ], "Log in", async (values) => signIn(await api("/api/login", values)), "stack single");
}

function registerForm() {
  const node = form([
    {
      name: "role",
      label: "Register as",
      options: [["shipper", "Shipper"], ["provider", "Provider"], ["driver", "Driver"]],
    },
    { name: "name", label: "Name" },
    { name: "business_name", label: "Business name" },
    phoneField("phone", "Phone"),
    { name: "password", label: "Password", type: "password", autocomplete: "new-password" },
  ], "Register", async (values) => signIn(await api("/api/register", values)), "stack single");
  const role = node.elements.role;
  const business = node.elements.business_name;
  const sync = () => {
    const driver = role.value === "driver";
    business.required = !driver;
    business.closest(".field").hidden = driver;
  };
  role.addEventListener("change", sync);
  sync();
  return node;
}

// Dashboard

async function openDashboard(user) {
  state.user = user;
  state.options = await api("/api/options");
  accountName.textContent = `${user.name} (${user.role})`;
  account.hidden = false;
  const names = Object.keys(DASHBOARDS[user.role]);
  if (!names.includes(sessionStorage.getItem(TAB_KEY))) {
    sessionStorage.setItem(TAB_KEY, names[0]);
  }
  const nav = el("nav", { className: "tabs" }, names.map((name) => {
    const tab = button(name, () => {
      state.wizard = null;
      return switchTab(name);
    }, "tab");
    tab.dataset.tab = name;
    tab.append(el("span", { className: "badge", hidden: "" }));
    return tab;
  }));
  state.nav = nav;
  state.panel = el("section", { className: "panel" });
  screen.replaceChildren(nav, state.panel);
  window.scrollTo(0, 0);
  await renderTab();
  startRefresh();
}

async function switchTab(name) {
  sessionStorage.setItem(TAB_KEY, name);
  await renderTab();
}

async function renderTab(saved) {
  if (!state.user) {
    return;
  }
  const name = sessionStorage.getItem(TAB_KEY);
  for (const tab of state.nav.children) {
    tab.classList.toggle("active", tab.dataset.tab === name);
  }
  const ticket = ++state.render;
  const heading = el("h2", { text: name });
  if (!saved) {
    state.panel.replaceChildren(heading, empty("Loading..."));
  }
  try {
    state.fields = 0;
    const content = await DASHBOARDS[state.user.role][name]();
    if (ticket === state.render && state.panel) {
      state.panel.replaceChildren(el("h2", { text: name }), content);
      restore(saved);
      await refreshCounts();
    }
  } catch (error) {
    if (ticket === state.render && state.panel && !saved) {
      state.panel.replaceChildren(heading, empty("This section could not be loaded."));
    }
    if (!saved) {
      showError(error);
    }
  }
}

function startRefresh() {
  stopRefresh();
  state.timer = setInterval(refreshView, REFRESH_MS);
}

function stopRefresh() {
  clearInterval(state.timer);
  state.timer = 0;
}

async function refreshView() {
  if (!state.user || !state.panel || state.busy) {
    return;
  }
  await renderTab(snapshot());
}

function snapshot() {
  const root = state.panel;
  const fields = {};
  for (const node of root.querySelectorAll("input, select, textarea")) {
    const key = node.dataset.key || node.name;
    if (key) {
      fields[key] = node.value;
    }
  }
  const active = document.activeElement;
  const focusKey = active && root.contains(active) ? active.dataset.key || active.name : "";
  return {
    fields,
    open: [...root.querySelectorAll("details")].map((item) => item.open),
    focusKey,
    start: focusKey && "selectionStart" in active ? active.selectionStart : null,
    end: focusKey && "selectionEnd" in active ? active.selectionEnd : null,
  };
}

function restore(saved) {
  if (!saved || !state.panel) {
    return;
  }
  const nodes = [...state.panel.querySelectorAll("input, select, textarea")];
  for (const node of nodes) {
    const key = node.dataset.key || node.name;
    if (key && Object.prototype.hasOwnProperty.call(saved.fields, key)) {
      node.value = saved.fields[key];
    }
  }
  const detailsNodes = [...state.panel.querySelectorAll("details")];
  saved.open.forEach((open, index) => {
    if (detailsNodes[index]) {
      detailsNodes[index].open = open;
    }
  });
  if (!saved.focusKey) {
    return;
  }
  const focused = nodes.find((node) => (node.dataset.key || node.name) === saved.focusKey);
  if (!focused) {
    return;
  }
  focused.focus();
  if (saved.start !== null && focused.setSelectionRange) {
    try {
      focused.setSelectionRange(saved.start, saved.end);
    } catch {
      // Some input types do not support a text selection.
    }
  }
}

async function refreshCounts() {
  if (!state.nav || !state.user) {
    return;
  }
  const { counts } = await api("/api/counts");
  const map = BADGES[state.user.role] || {};
  for (const tab of state.nav.children) {
    const badge = tab.querySelector(".badge");
    const value = counts[map[tab.dataset.tab]] || 0;
    badge.textContent = String(value);
    badge.hidden = !value;
  }
}

function preferred(items, id) {
  const chosen = items.find((item) => item.id === id);
  return chosen ? [chosen, ...items.filter((item) => item !== chosen)] : items;
}

// Shared sections

const bookingTitle = (b) => `Booking ${b.id}: ${b.shipment.goods}`;
const PRICE_PARTS = [
  ["base", "Base"],
  ["distance", "Distance"],
  ["weight", "Weight"],
  ["vehicle_type", "Vehicle type"],
  ["outskirts", "Outskirts"],
  ["exact_time_surcharge", "Exact-time surcharge"],
];

function breakdown(price) {
  const line = (label, value, className = "") => el("tr", { className }, [
    el("th", { scope: "row", text: label }),
    el("td", { text: value }),
  ]);
  return el("table", { className: "breakdown" }, [
    el("tbody", {}, [
      ...PRICE_PARTS.map(([key, label]) => line(label, price[key])),
      line("Total", price.total, "total"),
    ]),
  ]);
}

function facts(pairs) {
  return el("dl", { className: "facts" }, pairs.map(([label, value]) => el("div", {}, [
    el("dt", { text: label }),
    el("dd", { text: value }),
  ])));
}

function section(title, children) {
  return el("div", { className: "section" }, [el("h4", { text: title }), ...children]);
}

function warning(text) {
  return el("p", { className: "warning", text });
}

function eventList(events) {
  if (!events.length) {
    return details("No tracking history.");
  }
  return el("ul", { className: "reasons" }, events.map((e) => el("li", {
    text: `${e.created_at} ${e.event_type.replaceAll("_", " ")}: ${e.detail}`.trim(),
  })));
}

function progressLine(step) {
  const index = PROGRESS.findIndex(([key]) => key === step);
  if (index < 0) {
    return null;
  }
  return el("ol", { className: "progress" }, PROGRESS.map(([, label], i) => el("li", {
    className: i === index ? "current" : i < index ? "past" : "",
    text: label,
  })));
}

function bookingFacts(b) {
  const s = b.shipment;
  return facts([
    ["Route", s.route],
    ["Goods", `${s.goods}, ${s.weight_kg} kg`],
    ["Vehicle", `${b.vehicle} (${b.vehicle_type})`],
    ["Driver", b.driver_name],
    ["Pickup", `${b.earliest_pickup} (${b.pickup_label})`],
    ["Price", b.estimated_cost],
  ]);
}

function ratingControl(b, label) {
  if (b.rating) {
    return details(`You rated this booking ${b.rating} out of 5.`);
  }
  const score = select("score", ["5", "4", "3", "2", "1"]);
  score.dataset.key = `score-${b.id}`;
  score.setAttribute("aria-label", "Score");
  return el("div", { className: "actions" }, [
    score,
    button(label, () => act("/api/rate", { booking_id: b.id, score: score.value })),
  ]);
}

async function alertsTab() {
  const { notifications } = await api("/api/notifications");
  await api("/api/read-notifications");
  return rows(
    notifications,
    (n) => row(n.message, n.is_read ? null : "pending", [n.created_at]),
    "No alerts.",
  );
}

// Shipper

const STEPS = ["Details", "Choose truck", "Confirm"];

function stepBar(current) {
  return el("ol", { className: "steps" }, STEPS.map((name, index) => el("li", {
    className: index === current ? "current" : index < current ? "past" : "",
    text: `${index + 1}. ${name}`,
  })));
}

async function goToStep(wizard) {
  state.wizard = wizard;
  await renderTab();
  window.scrollTo(0, 0);
}

async function newBookingTab() {
  const wizard = state.wizard || { step: 0 };
  const builders = [detailsStep, truckStep, confirmStep];
  const content = await builders[wizard.step](wizard);
  return el("div", {}, [stepBar(wizard.step), content]);
}

function detailsStep() {
  return form([
    { name: "goods", label: "Goods" },
    weightField("weight_kg", "Weight in kg"),
    { name: "handling_type", label: "Handling type", options: state.options.handling_types },
    locationField("pickup_location", "Pickup location"),
    locationField("drop_location", "Drop location"),
    momentField("pickup_window_start", "Pickup window start"),
    momentField("pickup_window_end", "Pickup window end"),
    { ...momentField("preferred_pickup", "Preferred exact pickup time (optional)"), optional: true },
  ], "Find trucks", async (values) => {
    const { shipment } = await api("/api/shipper/post-shipment", values);
    await goToStep({ step: 1, shipmentId: shipment.id, preferred: values.preferred_pickup });
  });
}

async function truckStep(wizard) {
  const { shipment, matches } = await api("/api/shipper/matches", {
    shipment_id: wizard.shipmentId,
    preferred_pickup: wizard.preferred,
  });
  return el("div", {}, [
    details(`${shipment.goods}, ${shipment.weight_kg} kg, ${shipment.route}`),
    details(`Pickup window ${shipment.pickup_window_start} to ${shipment.pickup_window_end}`),
    preferredForm(wizard, shipment),
    rows(matches, (m) => truckCard(m, wizard), "No matching trucks for this shipment. It stays in My bookings."),
  ]);
}

function preferredForm(wizard, shipment) {
  const node = form([
    { ...momentField("preferred_pickup", "Preferred exact pickup time (optional)"), optional: true },
  ], "Update choices", async (values) => {
    const preferred = values.preferred_pickup;
    await api("/api/shipper/matches", { shipment_id: wizard.shipmentId, preferred_pickup: preferred });
    await goToStep({ ...wizard, preferred });
  }, "stack inline");
  const input = node.elements.preferred_pickup;
  input.value = wizard.preferred;
  input.min = shipment.pickup_window_start.replace(" ", "T");
  input.max = shipment.pickup_window_end.replace(" ", "T");
  return node;
}

function truckCard(match) {
  const options = [optionBox(match, match.standard,
    `Includes a ${state.options.buffer_minutes} minute delay buffer.`)];
  if (match.exact) {
    options.push(optionBox(match, match.exact,
      `Includes a ${state.options.exact_time_surcharge_percent}% surcharge.`, match.exact_note));
  }
  return row(`${match.vehicle} (${match.vehicle_type})`, null, [
    facts([
      ["Driver", match.driver_name],
      ["Price from", match.estimated_cost],
      ["Detour", `${match.detour_km} km`],
    ]),
    el("div", { className: "options" }, options),
    !match.exact && match.exact_note ? warning(match.exact_note) : null,
    el("details", {}, [el("summary", { text: "Why this truck" }), reasons(match.reasons)]),
  ]);
}

function optionBox(match, option, note, alert) {
  const hold = button(`Hold ${option.label}`, async () => {
    const { booking } = await act("/api/shipper/hold", {
      shipment_id: match.shipment_id,
      trip_id: match.trip_id,
      pickup_option: option.kind,
      preferred_pickup: option.kind === "exact" ? option.pickup_time : "",
    }, false);
    await goToStep({ step: 2, booking, match, option, alert });
  });
  return el("div", { className: `option ${option.kind}` }, [
    el("h4", { text: option.label }),
    el("p", { className: "option-time", text: option.pickup_time }),
    details(note),
    alert ? warning(alert) : null,
    breakdown(option.price),
    hold,
  ]);
}

function confirmStep({ booking, match, option, alert }) {
  return el("div", { className: "rows" }, [
    row(`Booking ${booking.id}: ${match.goods}`, booking.status, [
      facts([
        ["Route", match.route],
        ["Vehicle", `${match.vehicle} (${match.vehicle_type})`],
        ["Driver", match.driver_name],
        ["Pickup option", booking.pickup_label],
        ["Pickup time", booking.earliest_pickup],
        ["Price", booking.estimated_cost],
      ]),
      alert ? warning(alert) : null,
      breakdown(option.price),
      `Hold expires ${booking.hold_expires_at}.`,
    ], [
      button("Confirm", async () => {
        const data = await act("/api/shipper/confirm", { booking_id: booking.id }, false);
        state.wizard = null;
        await switchTab("My bookings");
        showMessage(data.message, "success");
      }),
    ]),
  ]);
}

async function myBookingsTab() {
  const { waiting, bookings: items } = await api("/api/shipper/bookings");
  if (!waiting.length && !items.length) {
    return empty("No bookings yet. Start with New booking.");
  }
  return el("div", { className: "rows" }, [
    ...waiting.map(waitingCard),
    ...items.map(shipperBookingCard),
  ]);
}

function waitingCard(shipment) {
  return row(`Shipment ${shipment.id}: ${shipment.goods}`, shipment.status, [
    facts([
      ["Route", shipment.route],
      ["Goods", `${shipment.goods}, ${shipment.weight_kg} kg`],
      ["Pickup window", `${shipment.pickup_window_start} to ${shipment.pickup_window_end}`],
    ]),
  ], [
    button("Choose truck", () => {
      state.wizard = { step: 1, shipmentId: shipment.id, preferred: "" };
      return switchTab("New booking");
    }),
  ]);
}

function shipperBookingCard(b) {
  const lines = [bookingFacts(b), progressLine(b.progress)];
  const actions = [];
  if (b.status === "held") {
    lines.push(`Hold expires ${b.hold_expires_at}.`);
    actions.push(button("Confirm", () => act("/api/shipper/confirm", { booking_id: b.id })));
  }
  if (b.status === "confirmed" && !b.contacts) {
    lines.push(warning(`Waiting for the driver. Answer by ${b.response_due_at}.`));
  }
  if (b.contacts) {
    lines.push(section("Contacts", [
      details(`Driver ${b.contacts.driver_name}, ${b.contacts.driver_phone}`),
    ]));
    lines.push(section("OTPs", [
      el("p", {}, ["Pickup: ", el("strong", { className: "otp", text: b.pickup_otp })]),
      el("p", {}, ["Delivery: ", el("strong", { className: "otp", text: b.delivery_otp })]),
    ]));
  }
  if (b.status !== "held") {
    lines.push(section("Tracking", [eventList(b.events)]));
  }
  if (b.status === "completed") {
    lines.push(section("Rating", [ratingControl(b, "Rate provider")]));
  }
  return row(bookingTitle(b), b.shipment.status, lines, actions);
}

const shipperTabs = {
  "New booking": newBookingTab,
  "My bookings": myBookingsTab,
  Alerts: alertsTab,
};

// Provider

async function vehicles() {
  return (await api("/api/provider/vehicles")).vehicles;
}

async function drivers() {
  return api("/api/provider/drivers");
}

async function providerTrips() {
  return (await api("/api/provider/trips")).trips;
}

const vehicleOptions = (items) => items.map((v) => v.registration_number);
const driverOptions = (items) => items.map((d) => [d.phone, `${d.name} (${d.phone})`]);

function paperLine(text, status) {
  return el("p", { className: "details" }, [`${text} `, statusLabel(status)]);
}

async function vehiclesTab() {
  const items = await vehicles();
  return el("div", {}, [
    details("Your vehicles: the trucks and other vehicles you own."),
    fold("Add a vehicle", createForm([
      { name: "registration_number", label: "Registration number" },
      { name: "vehicle_type", label: "Vehicle type", options: state.options.vehicle_types },
      weightField("capacity_kg", "Capacity in kg"),
    ], "Add vehicle", "/api/provider/add-vehicle")),
    rows(items, vehicleCard, "No vehicles yet."),
  ]);
}

function vehicleCard(vehicle) {
  const docs = vehicle.documents.length
    ? vehicle.documents.map((d) => paperLine(
      `${d.document_type} ${d.document_number}, expires ${d.expiry_date}`,
      d.status,
    ))
    : [details("No documents stored.")];
  return row(vehicle.registration_number, null, [
    `${vehicle.vehicle_type}, ${vehicle.capacity_kg} kg`,
    ...docs,
    fold("Save a document", createForm(keyed(vehicle.registration_number, [
      { name: "registration_number", type: "hidden", value: vehicle.registration_number },
      { name: "document_type", label: "Document type", options: state.options.document_types },
      { name: "document_number", label: "Document number" },
      dateField("expiry_date", "Expiry date"),
    ]), "Save document", "/api/provider/store-document")),
  ]);
}

async function driversTab() {
  const { drivers: items, invites } = await drivers();
  return el("div", {}, [
    fold("Invite a driver", createForm([
      phoneField("phone", "Driver phone"),
    ], "Send join request", "/api/provider/invite-driver")),
    invites.length ? section("Waiting for a reply", invites.map(inviteCard)) : null,
    rows(items, driverCard, "No drivers yet. Invite a registered driver by phone."),
  ]);
}

function inviteCard(invite) {
  return row(invite.driver_name, "pending", [
    `${invite.driver_phone}`,
    "Waiting for the driver to accept or decline.",
  ]);
}

function driverCard(driver) {
  const licence = driver.licence
    ? paperLine(
      `Licence ${driver.licence.licence_number} (${driver.licence.licence_type}), expires ${driver.licence.expiry_date}`,
      driver.licence.status,
    )
    : details("No licence saved yet.");
  const jobs = driver.current_jobs.length
    ? driver.current_jobs.map((job) => details(
      `Current job ${job.id}: ${job.shipment.goods}, ${job.shipment.route}, ${job.progress || job.status}`,
    ))
    : [details("No current job.")];
  return row(driver.name, driver.licence ? driver.licence.status : null, [
    driver.phone,
    licence,
    ...jobs,
  ]);
}

async function tripsTab() {
  const [items, fleet, staff] = await Promise.all([providerTrips(), vehicles(), drivers()]);
  const canPost = fleet.length && staff.drivers.length;
  return el("div", {}, [
    canPost ? fold("Post a trip", createForm([
      { name: "registration_number", label: "Vehicle", options: vehicleOptions(fleet) },
      { name: "driver_phone", label: "Driver", options: driverOptions(staff.drivers) },
      locationField("origin", "Origin"),
      locationField("drop_point", "Drop point"),
      momentField("arrival_time", "Arrival time"),
      { name: "unload_minutes", label: "Unload minutes", type: "number", min: "0", step: "1" },
    ], "Post trip", "/api/provider/post-trip")) : details("Add a vehicle and a joined driver before posting a trip."),
    rows(items, tripCard, "No trips yet."),
  ]);
}

function tripCard(trip) {
  const actions = trip.status === "completed" ? [] : [
    button("Return loads", async () => {
      const { matches } = await api("/api/provider/return-loads", { trip_id: trip.id });
      tripCardNode(trip).extra.replaceChildren(rows(matches, (m) => matchRow(m), "No return loads for this trip."));
    }, "secondary"),
    button("Consolidate", async () => {
      const plan = await api("/api/provider/consolidate", { trip_id: trip.id });
      const card = tripCardNode(trip);
      if (!plan.shipments.length) {
        card.extra.replaceChildren(empty("No shipments can be combined on this trip."));
        return;
      }
      card.extra.replaceChildren(
        details(`Total weight ${plan.total_weight_kg} kg`),
        reasons(plan.reasons),
        rows(plan.shipments, (s) => row(`Shipment ${s.id}: ${s.goods}`, s.status, [
          `${s.weight_kg} kg, ${s.route}`,
        ]), ""),
      );
    }, "secondary"),
  ];
  const node = row(`Trip ${trip.id}: ${trip.route}`, trip.status, [
    `Arrives ${trip.arrival_time}, unload ${trip.unload_minutes} min, delay ${trip.delay_minutes} min`,
    `Vehicle ${trip.vehicle}, driver ${trip.driver}`,
  ], actions);
  node.dataset.trip = String(trip.id);
  return node;
}

function tripCardNode(trip) {
  return state.panel.querySelector(`[data-trip="${trip.id}"]`);
}

function matchRow(match) {
  return row(`Trip ${match.trip_id}: ${match.vehicle}`, null, [
    `Shipment ${match.shipment_id}: ${match.goods}, ${match.weight_kg} kg, ${match.route}`,
    `${match.vehicle_type} vehicle, driver ${match.driver_name}`,
    `Price ${match.estimated_cost}, earliest pickup ${match.earliest_pickup}`,
    `Detour ${match.detour_km} km, utilisation ${Math.round(Number(match.utilisation) * 100)}%`,
  ]);
}

async function providerBookingsTab() {
  const data = await api("/api/provider/bookings");
  const p = data.performance;
  const stat = (label, value) => el("div", { className: "stat" }, [
    el("strong", { text: String(value) }),
    el("span", { text: label }),
  ]);
  return el("div", {}, [
    el("div", { className: "stats" }, [
      stat("Average rating", p.average_rating),
      stat("Ratings received", p.rating_count),
      stat("Completed trips", p.completed_trips),
    ]),
    rows(data.bookings, providerBookingCard, "No bookings yet."),
  ]);
}

function providerBookingCard(b) {
  const lines = [bookingFacts(b), progressLine(b.progress)];
  if (b.status === "confirmed" && !b.contacts) {
    lines.push(warning(`Waiting for the driver. Answer by ${b.response_due_at}.`));
  }
  if (b.contacts) {
    lines.push(section("Contacts", [
      details(`Shipper ${b.contacts.shipper_name}, ${b.contacts.shipper_phone}`),
      details(`Driver ${b.contacts.driver_name}, ${b.contacts.driver_phone}`),
    ]));
  }
  if (b.status === "completed") {
    lines.push(section("Rating", [ratingControl(b, "Rate shipper")]));
  }
  return row(bookingTitle(b), b.status, lines);
}

const providerTabs = {
  Vehicles: vehiclesTab,
  Drivers: driversTab,
  Trips: tripsTab,
  Bookings: providerBookingsTab,
  Alerts: alertsTab,
};

// Driver

function inlineInput(label, props) {
  return el("input", { "aria-label": label, placeholder: label, ...props });
}

function otpControl(job) {
  const pickingUp = job.shipment.status === "booked";
  const label = pickingUp ? "Pickup OTP" : "Delivery OTP";
  const path = pickingUp ? "/api/driver/pickup" : "/api/driver/delivery";
  const otp = inlineInput(label, { inputmode: "numeric", maxlength: "4", autocomplete: "off" });
  otp.dataset.key = `otp-${job.id}`;
  const canAct = pickingUp || job.shipment.status === "picked_up";
  if (!canAct) {
    return null;
  }
  return el("div", { className: "actions" }, [
    otp,
    button(pickingUp ? "Record pickup" : "Record delivery", () => act(path, { booking_id: job.id, otp: otp.value })),
  ]);
}

function delayControl(tripId) {
  const minutes = inlineInput("Delay minutes", { type: "number", min: "1", step: "1" });
  minutes.dataset.key = `delay-${tripId}`;
  return el("div", { className: "actions" }, [
    minutes,
    button("Report delay", () => act("/api/driver/delay", { trip_id: tripId, delay_minutes: minutes.value }), "secondary"),
  ]);
}

async function requestsTab() {
  const { invites, deliveries } = await api("/api/driver/requests");
  if (!invites.length && !deliveries.length) {
    return empty("No requests right now.");
  }
  return el("div", { className: "rows" }, [
    ...invites.map(joinCard),
    ...deliveries.map(deliveryCard),
  ]);
}

function joinCard(invite) {
  return row(`${invite.business_name} wants you to join`, "pending", [
    `From ${invite.provider_name}`,
  ], [
    button("Accept", () => act("/api/driver/accept-invite", { request_id: invite.id })),
    button("Decline", () => act("/api/driver/decline-invite", { request_id: invite.id }), "secondary"),
  ]);
}

function deliveryCard(job) {
  const s = job.shipment;
  return row(`Delivery ${job.id}: ${s.goods}`, "pending", [
    facts([
      ["Pickup", s.pickup_location],
      ["Drop", s.drop_location],
      ["Goods", s.goods],
      ["Weight", `${s.weight_kg} kg`],
      ["Time", `${job.earliest_pickup} (${job.pickup_label})`],
      ["Answer by", job.response_due_at],
    ]),
  ], [
    button("Accept", () => act("/api/driver/accept", { booking_id: job.id })),
    button("Reject", () => act("/api/driver/reject", { booking_id: job.id }), "danger"),
  ]);
}

async function currentJobTab() {
  const { jobs } = await api("/api/driver/jobs");
  return rows(jobs, jobCard, "No current job.");
}

function jobCard(job) {
  const s = job.shipment;
  const otp = otpControl(job);
  return row(`Job ${job.id}: ${s.goods}`, s.status, [
    progressLine(job.progress),
    facts([
      ["Pickup", s.pickup_location],
      ["Drop", s.drop_location],
      ["Goods", `${s.goods}, ${s.weight_kg} kg, ${s.handling_type}`],
      ["Contact", `${job.contacts.shipper_name}, ${job.contacts.shipper_phone}`],
      ["Pickup time", `${job.earliest_pickup} (${job.pickup_label})`],
      ["Delay", `${job.trip.delay_minutes} min`],
    ]),
    job.pickup_option === "exact" ? warning("Exact time pickup has no delay buffer.") : null,
    otp ? section("Ask the shipper for the OTP", [otp]) : null,
    section("Running late?", [delayControl(job.trip_id)]),
  ]);
}

async function historyTab() {
  const { jobs } = await api("/api/driver/history");
  return rows(jobs, (job) => {
    const status = job.status === "completed" ? job.shipment.status : job.driver_response;
    return row(`Job ${job.id}: ${job.shipment.goods}`, status, [
      progressLine(job.progress),
      bookingFacts(job),
      section("Tracking", [eventList(job.events)]),
    ]);
  }, "No past jobs.");
}

async function profileTab() {
  const profile = await api("/api/driver/licence");
  const { notifications } = await api("/api/notifications");
  await api("/api/read-notifications");
  const licence = profile.licence
    ? row(`Licence ${profile.licence.licence_number}`, profile.licence.status, [
      `${profile.licence.licence_type}, expires ${profile.licence.expiry_date}`,
    ])
    : empty("No licence saved yet.");
  return el("div", {}, [
    details(profile.employer ? `You work with ${profile.employer}.` : "You are not linked to a provider yet."),
    licence,
    fold("Save my licence", createForm([
      { name: "licence_number", label: "Licence number" },
      { name: "licence_type", label: "Licence type", options: state.options.licence_types },
      dateField("expiry_date", "Expiry date"),
    ], "Save licence", "/api/driver/save-licence")),
    section("Alerts", [
      rows(notifications, (n) => row(n.message, n.is_read ? null : "pending", [n.created_at]), "No alerts."),
    ]),
  ]);
}

const driverTabs = {
  Requests: requestsTab,
  "Current job": currentJobTab,
  History: historyTab,
  Profile: profileTab,
};

// Admin

function documentRow(d, actions) {
  return row(`${d.registration_number}: ${d.document_type}`, d.status, [
    `Document ${d.document_number}, expires ${d.expiry_date}`,
  ], actions.map((name) => documentAction(name, d.id)));
}

function licenceRow(l, actions) {
  return row(`Driver ${l.driver_phone}: ${l.licence_type} licence`, l.status, [
    `Licence ${l.licence_number}, expires ${l.expiry_date}`,
  ], actions.map((name) => licenceAction(name, l.id)));
}

function documentAction(name, id) {
  return button(name, () => act(`/api/admin/${name.toLowerCase()}-document`, { document_id: id }),
    name === "Reject" ? "danger" : "");
}

function licenceAction(name, id) {
  return button(name, () => act(`/api/admin/${name.toLowerCase()}-licence`, { licence_id: id }),
    name === "Reject" ? "danger" : "");
}

async function documentsTab(action) {
  const { documents } = await api("/api/admin/pending");
  return rows(documents, (d) => documentRow(d, [action]), "No pending vehicle documents.");
}

async function licencesTab(action) {
  const { licences } = await api("/api/admin/pending");
  return rows(licences, (l) => licenceRow(l, [action]), "No pending driver licences.");
}

const adminTabs = {
  "List pending documents": async () => {
    const { documents, licences } = await api("/api/admin/pending");
    const items = [
      ...documents.map((d) => documentRow(d, ["Verify", "Reject"])),
      ...licences.map((l) => licenceRow(l, ["Verify", "Reject"])),
    ];
    return rows(items, (item) => item, "No pending documents.");
  },
  "Verify vehicle document": () => documentsTab("Verify"),
  "Reject vehicle document": () => documentsTab("Reject"),
  "Verify driver licence": () => licencesTab("Verify"),
  "Reject driver licence": () => licencesTab("Reject"),
  "Send expiry alerts": () => {
    const output = el("div");
    return el("div", {}, [
      button("Send expiry alerts", async () => {
        const data = await act("/api/admin/expiry-alerts", {}, false);
        output.replaceChildren(rows(data.alerts, (text) => row(text, null), "No documents are close to expiry."));
      }),
      output,
    ]);
  },
};

const DASHBOARDS = {
  shipper: shipperTabs,
  provider: providerTabs,
  driver: driverTabs,
  admin: adminTabs,
};

// Start

document.getElementById("logout").addEventListener("click", async () => {
  try {
    await api("/api/logout");
  } catch {
    // The local session is cleared either way.
  }
  signOut();
  showMessage("Logged out", "success");
});

async function start() {
  if (!sessionStorage.getItem(TOKEN_KEY)) {
    showAuth("Log in");
    return;
  }
  try {
    const { user } = await api("/api/session");
    await openDashboard(user);
  } catch (error) {
    signOut();
    showError(error);
  }
}

start();

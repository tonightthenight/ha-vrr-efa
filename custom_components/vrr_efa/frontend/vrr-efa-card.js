/**
 * VRR Abfahrtstafel – Lovelace card shipped with the vrr_efa integration.
 *
 *   type: custom:vrr-efa-card
 *   entity: sensor.essen_hauptbahnhof_nachste_abfahrt   # or a "Nächste Verbindung" sensor
 *
 * Plain custom element without external imports. All texts coming from the
 * API are set with textContent, never as HTML.
 */

const CARD_VERSION = "0.2.0";
const DOMAIN = "vrr_efa";

const TEXTS = {
  de: {
    now: "jetzt",
    in: (m) => `in ${m} min`,
    min: "min",
    cancelled: "Ausfall",
    platform: "Gl.",
    changes: (n) => (n === 0 ? "direkt" : n === 1 ? "1 Umstieg" : `${n} Umstiege`),
    leaveIn: (m) => (m <= 0 ? "Jetzt losgehen" : `Losgehen in ${m} min`),
    noData: "Keine Abfahrten",
    noEntity: "Entität nicht gefunden",
    messages: (n) => (n === 1 ? "1 Störungsmeldung" : `${n} Störungsmeldungen`),
    walk: "Fußweg",
  },
  en: {
    now: "now",
    in: (m) => `in ${m} min`,
    min: "min",
    cancelled: "Cancelled",
    platform: "Pl.",
    changes: (n) => (n === 0 ? "direct" : n === 1 ? "1 change" : `${n} changes`),
    leaveIn: (m) => (m <= 0 ? "Leave now" : `Leave in ${m} min`),
    noData: "No departures",
    noEntity: "Entity not found",
    messages: (n) => (n === 1 ? "1 notice" : `${n} notices`),
    walk: "walk",
  },
};

const STYLE = `
  :host { display: block; }
  ha-card { overflow: hidden; }
  .header { display: flex; align-items: center; justify-content: space-between;
    gap: 8px; padding: 16px 16px 8px; }
  .title { font-size: 1.25em; font-weight: 500; line-height: 1.3;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .leave { flex: none; display: inline-flex; align-items: center; gap: 4px;
    padding: 4px 10px; border-radius: 999px; font-size: 0.9em; font-weight: 500;
    background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .leave.urgent { background: var(--error-color, #db4437); }
  .leave ha-icon { --mdc-icon-size: 18px; }
  .rows { padding: 0 8px 8px; }
  .row { display: grid; grid-template-columns: 3.2em auto 1fr auto; align-items: center;
    gap: 10px; padding: 6px 8px; border-top: 1px solid var(--divider-color); }
  .row:first-child { border-top: none; }
  .row.cancelled .direction, .row.cancelled .time .main { text-decoration: line-through;
    opacity: 0.6; }
  .time { display: flex; flex-direction: column; line-height: 1.15; }
  .time .main { font-weight: 500; font-variant-numeric: tabular-nums; }
  .delay { font-size: 0.8em; font-weight: 500; color: var(--success-color, #43a047); }
  .delay.late { color: var(--error-color, #db4437); }
  .lines { display: flex; gap: 4px; flex-wrap: wrap; }
  .badge { display: inline-block; min-width: 2.4em; padding: 2px 6px; border-radius: 6px;
    text-align: center; font-size: 0.85em; font-weight: 700; color: #fff;
    background: #607d8b; white-space: nowrap; }
  .badge.train { background: #d32f2f; }
  .badge.suburban { background: #2e7d32; }
  .badge.subway { background: #1565c0; }
  .badge.tram { background: #e64a19; }
  .badge.bus { background: #7b1fa2; }
  .badge.other { background: #00838f; }
  .mid { min-width: 0; }
  .direction { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .sub { font-size: 0.8em; color: var(--secondary-text-color); overflow: hidden;
    text-overflow: ellipsis; white-space: nowrap; }
  .right { text-align: right; line-height: 1.15; white-space: nowrap; }
  .countdown { font-weight: 500; }
  .platform { font-size: 0.8em; color: var(--secondary-text-color); }
  .platform.changed { color: var(--warning-color, #ffa600); font-weight: 500; }
  .cancel-label { color: var(--error-color, #db4437); font-weight: 500; }
  .empty { padding: 8px 16px 16px; color: var(--secondary-text-color); }
  details { margin: 0 16px 12px; border-radius: 8px;
    background: rgba(var(--rgb-warning-color, 255, 166, 0), 0.12); }
  summary { cursor: pointer; padding: 8px 12px; font-weight: 500; list-style: none;
    display: flex; align-items: center; gap: 6px; }
  summary::-webkit-details-marker { display: none; }
  summary ha-icon { --mdc-icon-size: 18px; color: var(--warning-color, #ffa600); }
  .msg { padding: 6px 12px 10px; border-top: 1px solid var(--divider-color); }
  .msg .msg-title { font-weight: 500; }
  .msg .msg-text { font-size: 0.85em; color: var(--secondary-text-color);
    white-space: pre-line; margin-top: 2px; }
  .footer { padding: 0 16px 10px; font-size: 0.7em; color: var(--secondary-text-color); }
`;

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function minutesUntil(iso, now) {
  return Math.floor((new Date(iso).getTime() - now) / 60000);
}

function hhmm(iso, locale) {
  return new Date(iso).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
}

/** Find a sibling entity of the same vrr_efa device by its translation key. */
function sibling(hass, entityId, key) {
  const entities = hass.entities || {};
  const own = entities[entityId];
  if (own && own.device_id) {
    for (const entry of Object.values(entities)) {
      if (entry.device_id === own.device_id && entry.translation_key === key) {
        return entry.entity_id;
      }
    }
  }
  return undefined;
}

class VrrEfaCard extends HTMLElement {
  static getConfigForm() {
    return {
      schema: [
        {
          name: "entity",
          required: true,
          selector: { entity: { filter: { integration: DOMAIN, domain: "sensor" } } },
        },
        { name: "title", selector: { text: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            { name: "max_rows", selector: { number: { min: 1, max: 40, mode: "box" } } },
            { name: "show_platform", selector: { boolean: {} } },
            { name: "show_leave", selector: { boolean: {} } },
            { name: "show_messages", selector: { boolean: {} } },
          ],
        },
      ],
      computeLabel: (schema) =>
        ({
          entity: "Entität (Nächste Abfahrt / Nächste Verbindung)",
          title: "Titel",
          max_rows: "Max. Zeilen",
          show_platform: "Gleis/Steig anzeigen",
          show_leave: "„Losgehen in“ anzeigen",
          show_messages: "Störungsmeldungen anzeigen",
        })[schema.name],
    };
  }

  static getStubConfig(hass) {
    const entities = Object.values(hass.entities || {});
    const match =
      entities.find((e) => e.platform === DOMAIN && e.translation_key === "next_departure") ||
      entities.find((e) => e.platform === DOMAIN && e.translation_key === "next_connection");
    return { entity: match ? match.entity_id : "" };
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("entity is required");
    }
    this._config = {
      max_rows: 8,
      show_platform: true,
      show_leave: true,
      show_messages: true,
      ...config,
    };
    this._signature = undefined;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const sig = this._watched()
      .map((id) => {
        const st = hass.states[id];
        return st ? `${id}:${st.last_updated}:${st.state}` : id;
      })
      .join("|");
    if (sig !== this._signature) {
      this._signature = sig;
      this._render();
    }
  }

  connectedCallback() {
    // Re-render twice a minute so the countdowns stay current.
    this._timer = setInterval(() => this._render(), 30000);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  getCardSize() {
    return 2 + Math.min(this._config?.max_rows ?? 8, 10);
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _watched() {
    if (!this._config || !this._hass) return [];
    const ids = [this._config.entity];
    const leave = this._config.leave_entity || sibling(this._hass, this._config.entity, "leave_in");
    const msgs =
      this._config.disruptions_entity || sibling(this._hass, this._config.entity, "disruptions");
    if (leave) ids.push(leave);
    if (msgs) ids.push(msgs);
    this._leaveId = leave;
    this._messagesId = msgs;
    return ids;
  }

  _t() {
    const lang = (this._hass?.locale?.language || this._hass?.language || "de").slice(0, 2);
    return TEXTS[lang] || TEXTS.en;
  }

  _render() {
    if (!this._config || !this._hass) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const root = this.shadowRoot;
    root.textContent = "";
    root.appendChild(el("style", null, STYLE));

    const t = this._t();
    const locale = this._hass.locale?.language || this._hass.language || "de";
    const card = document.createElement("ha-card");
    root.appendChild(card);

    const stateObj = this._hass.states[this._config.entity];
    const header = el("div", "header");
    const title =
      this._config.title ||
      stateObj?.attributes?.friendly_name?.replace(/ (Nächste Abfahrt|Nächste Verbindung|Next departure|Next connection)$/, "") ||
      "VRR";
    header.appendChild(el("div", "title", title));
    card.appendChild(header);

    if (!stateObj) {
      card.appendChild(el("div", "empty", `${t.noEntity}: ${this._config.entity}`));
      return;
    }

    if (this._config.show_leave && this._leaveId) {
      const leave = this._hass.states[this._leaveId];
      const minutes = leave ? Number.parseInt(leave.state, 10) : NaN;
      if (Number.isFinite(minutes)) {
        const chip = el("div", minutes <= 2 ? "leave urgent" : "leave");
        const icon = document.createElement("ha-icon");
        icon.setAttribute("icon", "mdi:walk");
        chip.appendChild(icon);
        chip.appendChild(el("span", null, t.leaveIn(minutes)));
        chip.title = `${t.walk}: ${leave.attributes.walk_time ?? "?"} ${t.min}`;
        header.appendChild(chip);
      }
    }

    const now = Date.now();
    const rows = el("div", "rows");
    const departures = stateObj.attributes.departures;
    const connections = stateObj.attributes.connections;
    const max = Number(this._config.max_rows) || 8;
    if (Array.isArray(departures)) {
      departures.slice(0, max).forEach((d) => rows.appendChild(this._departureRow(d, now, t, locale)));
    } else if (Array.isArray(connections)) {
      connections.slice(0, max).forEach((c) => rows.appendChild(this._connectionRow(c, now, t, locale)));
    }
    if (rows.childElementCount) {
      card.appendChild(rows);
    } else {
      card.appendChild(el("div", "empty", t.noData));
    }

    if (this._config.show_messages && this._messagesId) {
      const msgState = this._hass.states[this._messagesId];
      const messages = msgState?.attributes?.messages || [];
      if (messages.length) card.appendChild(this._messages(messages, t));
    }

    if (stateObj.attributes.attribution) {
      card.appendChild(el("div", "footer", stateObj.attributes.attribution));
    }
  }

  _timeCell(planned, estimated, delay, locale) {
    const cell = el("div", "time");
    cell.appendChild(el("span", "main", hhmm(planned, locale)));
    if (delay !== null && delay !== undefined && estimated) {
      cell.appendChild(el("span", delay > 0 ? "delay late" : "delay", delay > 0 ? `+${delay}` : "+0"));
    }
    return cell;
  }

  _badge(line, group) {
    return el("span", `badge ${group || "other"}`, line);
  }

  _departureRow(d, now, t, locale) {
    const row = el("div", d.cancelled ? "row cancelled" : "row");
    row.appendChild(this._timeCell(d.planned, d.estimated, d.delay, locale));
    row.appendChild(this._badge(d.line, d.product_group));
    const mid = el("div", "mid");
    mid.appendChild(el("div", "direction", d.direction));
    if (d.infos && d.infos.length) mid.appendChild(el("div", "sub", d.infos[0]));
    row.appendChild(mid);

    const right = el("div", "right");
    if (d.cancelled) {
      right.appendChild(el("div", "cancel-label", t.cancelled));
    } else {
      const m = minutesUntil(d.estimated || d.planned, now);
      right.appendChild(el("div", "countdown", m <= 0 ? t.now : t.in(m)));
    }
    if (this._config.show_platform && d.platform) {
      right.appendChild(
        el("div", d.platform_changed ? "platform changed" : "platform", `${t.platform} ${String(d.platform).replace(/^Gleis /, "")}`),
      );
    }
    row.appendChild(right);
    return row;
  }

  _connectionRow(c, now, t, locale) {
    const row = el("div", c.cancelled ? "row cancelled" : "row");
    row.appendChild(this._timeCell(c.departure_planned, c.departure, c.departure_delay, locale));
    const lines = el("div", "lines");
    (c.legs || [])
      .filter((leg) => !leg.footpath && leg.line)
      .forEach((leg) => lines.appendChild(this._badge(leg.line, leg.product_group)));
    row.appendChild(lines);

    const mid = el("div", "mid");
    const arrival = c.arrival ? hhmm(c.arrival, locale) : "?";
    const late = c.arrival_delay ? ` (+${c.arrival_delay})` : "";
    mid.appendChild(el("div", "direction", `→ ${arrival}${late} · ${c.duration ?? "?"} ${t.min}`));
    const firstLeg = (c.legs || []).find((leg) => !leg.footpath);
    const platform =
      this._config.show_platform && firstLeg?.departure_platform
        ? ` · ${t.platform} ${String(firstLeg.departure_platform).replace(/^Gleis /, "")}`
        : "";
    mid.appendChild(el("div", "sub", `${t.changes(c.interchanges ?? 0)}${platform}`));
    row.appendChild(mid);

    const right = el("div", "right");
    if (c.cancelled) {
      right.appendChild(el("div", "cancel-label", t.cancelled));
    } else {
      const m = minutesUntil(c.departure || c.departure_planned, now);
      right.appendChild(el("div", "countdown", m <= 0 ? t.now : t.in(m)));
    }
    row.appendChild(right);
    return row;
  }

  _messages(messages, t) {
    const box = document.createElement("details");
    const summary = el("summary");
    const icon = document.createElement("ha-icon");
    icon.setAttribute("icon", "mdi:alert-circle-outline");
    summary.appendChild(icon);
    summary.appendChild(el("span", null, t.messages(messages.length)));
    box.appendChild(summary);
    for (const m of messages) {
      const item = el("div", "msg");
      const prefix = m.lines && m.lines.length ? `${m.lines.join(", ")}: ` : "";
      item.appendChild(el("div", "msg-title", `${prefix}${m.title}`));
      if (m.text && m.text !== m.title) item.appendChild(el("div", "msg-text", m.text));
      box.appendChild(item);
    }
    return box;
  }
}

if (!customElements.get("vrr-efa-card")) {
  customElements.define("vrr-efa-card", VrrEfaCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "vrr-efa-card",
    name: "VRR Abfahrtstafel",
    description: "Abfahrten oder Pendlerverbindungen der VRR-Integration mit Echtzeit, Losgeh-Hinweis und Störungsmeldungen.",
    preview: true,
    documentationURL: "https://github.com/tonightthenight/ha-vrr-efa",
  });
  console.info(`%c VRR-EFA-CARD %c ${CARD_VERSION} `, "color:#fff;background:#1565c0", "");
}

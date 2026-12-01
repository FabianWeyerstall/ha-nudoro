// Nudoro panel: open findings, the log to rate them, hidden findings and the
// detectors. Plain web component, no build step. Talks to the integration
// through the nudoro/* WebSocket commands (admins only).

const STRINGS = {
  en: {
    title: "Nudoro",
    subtitle: "Only what's notable",
    refresh: "Refresh",
    shadowOn: "Shadow mode is on",
    shadowOnText:
      "Nudoro notifies nobody yet. Rate the findings below: would they have helped or annoyed you?",
    shadowOff: "Live",
    tileOpen: "Open",
    tileWeek: "Last 7 days",
    tileUnrated: "Unrated",
    tileDetectors: "Detectors",
    tabOpen: "Open",
    tabLog: "Log",
    tabHidden: "Hidden",
    tabDetectors: "Detectors",
    helpful: "Helpful",
    annoying: "Annoying",
    acknowledge: "Got it",
    later: "Later",
    restore: "Show again",
    onlyUnrated: "Only unrated",
    emptyOpen: "Nothing open. The house is quiet.",
    emptyLog: "No findings in the last 7 days.",
    emptyHidden: "Nothing hidden.",
    emptyUnrated: "Everything rated. Thank you!",
    since: "since",
    endedAfter: "ended after",
    stillOpen: "still open",
    acknowledged: "acknowledged",
    snoozedUntil: "hidden until",
    enabled: "on",
    disabled: "off",
    findings: "findings",
    editDetectors: "Change in the integration options",
    lastRun: "Last check",
    rainIn: "Rain expected in",
    noRain: "No rain expected",
    noWeather: "No weather entity selected",
    notLoaded: "Nudoro is not set up or not loaded.",
    shadow: "shadow",
    min: "min",
    liveText: "Nudoro notifies:",
    noRecipients:
      "No recipient yet: nobody gets notified. Add one on the integration page (Add recipient).",
    shadowHowTo: "Switch off shadow mode with the switch on the Nudoro device or in the options.",
    delivery: "Delivery",
    recipients: "Recipients",
    admin: "admin",
    sentToday: "pushes today",
    quietHours: "Quiet hours",
    digestAt: "Daily brief at",
    budget: "Interruptions per day",
    lastDigest: "Last brief",
    sendDigest: "Send daily brief now",
    digestSent: "Daily briefs sent:",
    pushed: "pushed",
    inDigest: "in the brief",
    baselineWatched: "sensors watched",
    baselineReady: "ready",
    baselineLearning: "still learning",
    baselineNoRecorder: "Needs the recorder with long-term statistics.",
    addRecipient: "Add recipient",
    coverageTitle: "Watched automatically",
    coverageText: "No labels or rules needed. Nudoro found in your home:",
    cov_alarms: "water, smoke and gas detectors",
    cov_motion: "motion sensors",
    cov_openings: "windows, doors and gates",
    cov_batteries: "batteries",
    cov_availability: "devices checked for silence",
    cov_consumption: "consumption sensors with normal values",
    cov_climate: "indoor climate sensors with normal values",
    cov_thermostats: "thermostats",
    cov_appliances: "appliances (done)",
    cov_daily_runs: "daily runs",
    cov_cooling: "fridges and freezers",
    outdoorFound: "Outdoor thermometer:",
    outdoorSuggested: "Suggested outdoor thermometer:",
    outdoorConfirmed: "confirmed",
    outdoorMissing: "No outdoor thermometer found. Pick one so consumption can be checked against the weather:",
    confirm: "Confirm",
    chooseOther: "Choose another …",
    noOutdoor: "None",
    ignore: "Ignore device",
    ignoreConfirm: "Really never look at it again?",
    ignoredTitle: "Ignored:",
    watchAgain: "watch again",
    weatherSensitive: "Follow the weather:",
    thermostatsNoArea: "thermostats without an area: assign areas so open windows can be matched",
  },
  de: {
    title: "Nudoro",
    subtitle: "Nur, was zählt",
    refresh: "Aktualisieren",
    shadowOn: "Schattenmodus aktiv",
    shadowOnText:
      "Nudoro benachrichtigt noch niemanden. Bewerte die Befunde: Hätten sie dir geholfen oder dich genervt?",
    shadowOff: "Live",
    tileOpen: "Offen",
    tileWeek: "Letzte 7 Tage",
    tileUnrated: "Unbewertet",
    tileDetectors: "Detektoren",
    tabOpen: "Offen",
    tabLog: "Protokoll",
    tabHidden: "Ausgeblendet",
    tabDetectors: "Detektoren",
    helpful: "Hilfreich",
    annoying: "Nervt",
    acknowledge: "Abhaken",
    later: "Später",
    restore: "Wieder anzeigen",
    onlyUnrated: "Nur unbewertete",
    emptyOpen: "Nichts offen. Im Haus ist alles ruhig.",
    emptyLog: "Keine Befunde in den letzten 7 Tagen.",
    emptyHidden: "Nichts ausgeblendet.",
    emptyUnrated: "Alles bewertet. Danke!",
    since: "seit",
    endedAfter: "beendet nach",
    stillOpen: "noch offen",
    acknowledged: "abgehakt",
    snoozedUntil: "ausgeblendet bis",
    enabled: "an",
    disabled: "aus",
    findings: "Befunde",
    editDetectors: "In den Optionen der Integration ändern",
    lastRun: "Letzte Prüfung",
    rainIn: "Regen erwartet in",
    noRain: "Kein Regen erwartet",
    noWeather: "Keine Wetter-Entität gewählt",
    notLoaded: "Nudoro ist nicht eingerichtet oder nicht geladen.",
    shadow: "Schatten",
    min: "min",
    liveText: "Nudoro benachrichtigt:",
    noRecipients:
      "Noch kein Empfänger: Niemand wird benachrichtigt. Füge einen auf der Seite der Integration hinzu (Empfänger hinzufügen).",
    shadowHowTo: "Den Schattenmodus schaltest du mit dem Schalter am Nudoro-Gerät oder in den Optionen ab.",
    delivery: "Zustellung",
    recipients: "Empfänger",
    admin: "Admin",
    sentToday: "Pushes heute",
    quietHours: "Ruhezeit",
    digestAt: "Tagesbrief um",
    budget: "Unterbrechungen pro Tag",
    lastDigest: "Letzter Brief",
    sendDigest: "Tagesbrief jetzt senden",
    digestSent: "Tagesbriefe gesendet:",
    pushed: "gepusht",
    inDigest: "im Brief",
    baselineWatched: "Sensoren beobachtet",
    baselineReady: "bereit",
    baselineLearning: "lernen noch",
    baselineNoRecorder: "Braucht den Recorder mit Langzeitstatistik.",
    addRecipient: "Empfänger hinzufügen",
    coverageTitle: "Automatisch beobachtet",
    coverageText: "Ohne Labels und Regeln. Das hat Nudoro bei dir gefunden:",
    cov_alarms: "Wasser-, Rauch- und Gasmelder",
    cov_motion: "Bewegungsmelder",
    cov_openings: "Fenster, Türen und Tore",
    cov_batteries: "Batterien",
    cov_availability: "Geräte, die sich melden müssen",
    cov_consumption: "Verbrauchssensoren mit Normalwerten",
    cov_climate: "Raumklima-Sensoren mit Normalwerten",
    cov_thermostats: "Thermostate",
    cov_appliances: "Geräte mit „fertig“",
    cov_daily_runs: "tägliche Läufe",
    cov_cooling: "Kühl- und Gefriergeräte",
    outdoorFound: "Außenthermometer:",
    outdoorSuggested: "Vorschlag Außenthermometer:",
    outdoorConfirmed: "bestätigt",
    outdoorMissing: "Kein Außenthermometer gefunden. Wähle eines, damit Verbräuche wetterbereinigt geprüft werden:",
    confirm: "Bestätigen",
    chooseOther: "Anderes wählen …",
    noOutdoor: "Keins",
    ignore: "Gerät ignorieren",
    ignoreConfirm: "Wirklich nie mehr beachten?",
    ignoredTitle: "Ignoriert:",
    watchAgain: "wieder beobachten",
    weatherSensitive: "Folgen dem Wetter:",
    thermostatsNoArea: "Thermostate ohne Bereich: Bereiche zuweisen, damit offene Fenster zugeordnet werden",
  },
};

const CATEGORIES = {
  en: {
    security: "Security",
    weather_building: "Weather and building",
    energy: "Energy",
    household: "Household",
    device_health: "Device health",
    comfort: "Comfort",
  },
  de: {
    security: "Sicherheit",
    weather_building: "Wetter und Gebäude",
    energy: "Energie",
    household: "Haushalt",
    device_health: "Gerätezustand",
    comfort: "Komfort",
  },
};

const TIERS = {
  en: {
    immediate: "Immediately",
    next_moment: "Next good moment",
    digest: "Daily brief",
    pull_only: "On request",
    discard: "Dropped",
  },
  de: {
    immediate: "Sofort",
    next_moment: "Nächster passender Moment",
    digest: "Tagesbrief",
    pull_only: "Nur auf Abruf",
    discard: "Verworfen",
  },
};

const DETECTORS = {
  en: {
    window_rain: ["Window and rain", "An open window while rain is on its way"],
    open_too_long: ["Open too long", "Window 2 h, door or garage door 15 min"],
    nobody_home_open: ["Nobody home", "Everybody away, something still open"],
    battery_low: ["Battery low", "Replaceable batteries below 15 %"],
    unavailable: ["Not reporting", "Watched devices silent for 6 h"],
    baseline: [
      "Far from normal",
      "Consumption and indoor climate: 3 h, a day, a week or the night base load far off the usual",
    ],
    appliance_done: ["Appliance done", "Washing machine, dryer or dishwasher finished (power sensor)"],
    expected_run_missing: ["Daily run missing", "Entities labelled nudoro_daily_run that stayed off for 26 h"],
    stale: ["Sensor stuck", "Battery temperature or humidity sensors that send nothing for 12 h"],
    heating_window: ["Heating, window open", "A thermostat heats while a window in its area has been open 10 min"],
    heating_ineffective: ["Heating without effect", "A thermostat heats for 2 h and the room does not get warmer"],
    safety_alarm: ["Safety alarm", "Water, smoke, gas, carbon monoxide or heat sensor on – always critical"],
    motion_away: ["Motion while away", "Indoor motion while every person is away"],
    cooling_continuous: ["Cooling non-stop", "Fridge or freezer compressor runs three times as long as usual"],
  },
  de: {
    window_rain: ["Fenster und Regen", "Fenster offen, Regen im Anmarsch"],
    open_too_long: ["Zu lange offen", "Fenster 2 h, Tür oder Garagentor 15 min"],
    nobody_home_open: ["Niemand zu Hause", "Alle weg, aber etwas offen"],
    battery_low: ["Batterie schwach", "Wechselbatterien unter 15 %"],
    unavailable: ["Meldet sich nicht", "Überwachte Geräte seit 6 h still"],
    baseline: [
      "Abweichung vom Normalwert",
      "Verbrauch und Raumklima: 3 h, ein Tag, eine Woche oder die Grundlast nachts weit weg vom Üblichen",
    ],
    appliance_done: ["Gerät fertig", "Waschmaschine, Trockner oder Spülmaschine ist durch (Leistungssensor)"],
    expected_run_missing: ["Täglicher Lauf blieb aus", "Mit nudoro_daily_run markiert und seit 26 h aus"],
    stale: ["Sensor hängt", "Batterie-Temperatur- oder Feuchtesensoren, die 12 h nichts senden"],
    heating_window: ["Heizen bei offenem Fenster", "Thermostat heizt, ein Fenster im selben Bereich ist seit 10 min offen"],
    heating_ineffective: ["Heizung ohne Wirkung", "Thermostat heizt seit 2 h, der Raum wird nicht wärmer"],
    safety_alarm: ["Sicherheitsalarm", "Wasser-, Rauch-, Gas-, CO- oder Hitzemelder an – immer kritisch"],
    motion_away: ["Bewegung bei Abwesenheit", "Bewegung im Haus, während alle weg sind"],
    cooling_continuous: ["Kühlt ohne Pause", "Kompressor von Kühl- oder Gefriergerät läuft dreimal so lang wie sonst"],
  },
};

function num(value, lang) {
  if (typeof value !== "number") {
    return String(value ?? "");
  }
  return value.toLocaleString(lang === "de" ? "de-DE" : "en-GB", { maximumFractionDigits: 3 });
}

const REASONS = {
  en: {
    window_rain: (d) => `Rain in about ${d.minutes} min and ${d.entity} is open`,
    open_too_long: (d) => `${d.entity} has been open for ${d.minutes} min`,
    nobody_home_open: (d) => `Nobody is home and ${d.entity} is open`,
    battery_low: (d) =>
      d.level === undefined
        ? `${d.entity}: battery low`
        : `${d.entity}: battery at ${d.level} %`,
    unavailable: (d) => `${d.entity} has not reported for ${d.hours} h`,
    baseline_high: (d) =>
      `${d.entity}: ${d.hours} h well above normal (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_low: (d) =>
      `${d.entity}: ${d.hours} h well below normal (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_day_high: (d) =>
      `${d.entity}: yesterday well above normal (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_day_low: (d) =>
      `${d.entity}: yesterday well below normal (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_night_high: (d) =>
      `${d.entity}: base load last night higher than usual (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    stale: (d) => `${d.entity} has sent no new value for ${d.hours} h`,
    baseline_season_high: (d) =>
      `${d.entity}: last 7 days more than usual for this time of year (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_season_low: (d) =>
      `${d.entity}: last 7 days less than usual for this time of year (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_weather_high: (d) =>
      `${d.entity}: last 7 days more than usual for this weather (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    baseline_weather_low: (d) =>
      `${d.entity}: last 7 days less than usual for this weather (${num(d.value, "en")} ${d.unit} instead of about ${num(d.expected, "en")} ${d.unit})`,
    safety_alarm: (d) => `Alarm: ${d.entity} (${({ moisture: "water", carbon_monoxide: "carbon monoxide" })[d.kind] || d.kind})`,
    motion_away: (d) => `Nobody is home, but ${d.entity} saw motion`,
    cooling_continuous: (d) => `${d.entity} has been cooling non-stop for ${d.minutes} min`,
    heating_window: (d) => `${d.area}: heating while ${d.window} has been open for ${d.minutes} min`,
    heating_ineffective: (d) =>
      `${d.entity}: heating for ${d.hours} h, but the room stays at ${num(d.current, "en")} °C`,
    appliance_done: (d) => `${d.entity} is done`,
    expected_run_missing: (d) => `${d.entity} has not run for ${d.hours} h, it should daily`,
  },
  de: {
    window_rain: (d) => `Regen in etwa ${d.minutes} min und ${d.entity} ist offen`,
    open_too_long: (d) => `${d.entity} ist seit ${d.minutes} min offen`,
    nobody_home_open: (d) => `Niemand ist zu Hause und ${d.entity} ist offen`,
    battery_low: (d) =>
      d.level === undefined
        ? `${d.entity}: Batterie schwach`
        : `${d.entity}: Batterie bei ${d.level} %`,
    unavailable: (d) => `${d.entity} meldet sich seit ${d.hours} h nicht`,
    baseline_high: (d) =>
      `${d.entity}: seit ${d.hours} h deutlich über normal (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_low: (d) =>
      `${d.entity}: seit ${d.hours} h deutlich unter normal (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_day_high: (d) =>
      `${d.entity}: gestern deutlich über normal (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_day_low: (d) =>
      `${d.entity}: gestern deutlich unter normal (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_night_high: (d) =>
      `${d.entity}: Grundlast letzte Nacht höher als sonst (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    stale: (d) => `${d.entity} sendet seit ${d.hours} h keinen neuen Wert`,
    baseline_season_high: (d) =>
      `${d.entity}: letzte 7 Tage mehr als für diese Jahreszeit üblich (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_season_low: (d) =>
      `${d.entity}: letzte 7 Tage weniger als für diese Jahreszeit üblich (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_weather_high: (d) =>
      `${d.entity}: letzte 7 Tage mehr als für dieses Wetter üblich (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    baseline_weather_low: (d) =>
      `${d.entity}: letzte 7 Tage weniger als für dieses Wetter üblich (${num(d.value, "de")} ${d.unit} statt etwa ${num(d.expected, "de")} ${d.unit})`,
    safety_alarm: (d) =>
      `Alarm: ${d.entity} (${({ moisture: "Wasser", smoke: "Rauch", gas: "Gas", carbon_monoxide: "Kohlenmonoxid", heat: "Hitze", safety: "Sicherheit" })[d.kind] || d.kind})`,
    motion_away: (d) => `Niemand ist zu Hause, aber ${d.entity} meldet Bewegung`,
    cooling_continuous: (d) => `${d.entity} kühlt seit ${d.minutes} min ohne Pause, Tür offen?`,
    heating_window: (d) => `${d.area}: Heizung läuft, ${d.window} ist seit ${d.minutes} min offen`,
    heating_ineffective: (d) =>
      `${d.entity}: Heizung läuft seit ${d.hours} h, der Raum bleibt bei ${num(d.current, "de")} °C`,
    appliance_done: (d) => `${d.entity} ist fertig`,
    expected_run_missing: (d) => `${d.entity} lief seit ${d.hours} h nicht, sollte täglich`,
  },
};

const ICONS = {
  security: "mdi:shield-home-outline",
  weather_building: "mdi:weather-pouring",
  energy: "mdi:flash-outline",
  household: "mdi:washing-machine",
  device_health: "mdi:battery-alert-variant-outline",
  comfort: "mdi:sofa-outline",
};

const REFRESH_MS = 30000;
const ICON_URL = "/nudoro_static/nudoro-icon.svg";

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

class NudoroPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "open";
    this._onlyUnrated = false;
    this._data = null;
    this._error = null;
    this._busy = new Set();
    this.shadowRoot.addEventListener("click", (event) => this._onClick(event));
    this.shadowRoot.addEventListener("change", (event) => this._onChange(event));
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = hass;
    }
    if (first) {
      this._render();
      this._load();
    }
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.narrow = narrow;
    }
  }

  connectedCallback() {
    this._timer = setInterval(() => this._load(), REFRESH_MS);
  }

  disconnectedCallback() {
    clearInterval(this._timer);
  }

  get _lang() {
    const language = this._hass?.locale?.language || this._hass?.language || "en";
    return language.startsWith("de") ? "de" : "en";
  }

  _t(key) {
    return STRINGS[this._lang][key] ?? STRINGS.en[key] ?? key;
  }

  async _load() {
    if (!this._hass) {
      return;
    }
    try {
      this._data = await this._hass.callWS({ type: "nudoro/overview" });
      this._error = null;
    } catch (err) {
      this._error = err?.code === "not_loaded" ? this._t("notLoaded") : err?.message || String(err);
    }
    this._render();
  }

  async _act(type, findingId, extra = {}) {
    this._busy.add(findingId);
    this._render();
    try {
      await this._hass.callWS({ type, finding_id: findingId, ...extra });
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy.delete(findingId);
      await this._load();
    }
  }

  async _sendDigest() {
    try {
      const result = await this._hass.callWS({ type: "nudoro/send_digest" });
      this._notice = `${this._t("digestSent")} ${result.sent}`;
    } catch (err) {
      this._error = err?.message || String(err);
    }
    await this._load();
  }

  async _setOption(type, payload) {
    try {
      await this._hass.callWS({ type, ...payload });
    } catch (err) {
      this._error = err?.message || String(err);
    }
    // The integration reloads; give it a moment before reading again.
    setTimeout(() => this._load(), 1500);
  }

  _onChange(event) {
    const target = event.target.closest("[data-change]");
    if (target?.dataset.change === "outdoor" && target.value !== "") {
      this._setOption("nudoro/set_outdoor", {
        entity_id: target.value === "-" ? null : target.value,
      });
    }
  }

  _onClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target) {
      return;
    }
    const { action, id, value } = target.dataset;
    if (action === "tab") {
      this._tab = value === "log-unrated" ? "log" : value;
      if (value === "log-unrated") {
        this._onlyUnrated = true;
      }
      this._render();
    } else if (action === "refresh") {
      this._load();
    } else if (action === "only-unrated") {
      this._onlyUnrated = !this._onlyUnrated;
      this._render();
    } else if (action === "rate") {
      const finding = this._find(id);
      const next = finding && finding.feedback === value ? null : value;
      this._act("nudoro/feedback", id, { feedback: next });
    } else if (action === "acknowledge") {
      this._act("nudoro/acknowledge", id);
    } else if (action === "later") {
      this._act("nudoro/snooze", id, { minutes: 60 });
    } else if (action === "restore") {
      this._act("nudoro/restore", id);
    } else if (action === "ignore") {
      if (this._confirmIgnore !== id) {
        this._confirmIgnore = id;
        this._render();
        return;
      }
      this._confirmIgnore = null;
      this._setOption("nudoro/ignore", { entity_id: value });
    } else if (action === "unignore") {
      this._setOption("nudoro/ignore", { entity_id: value, ignore: false });
    } else if (action === "confirm-outdoor") {
      this._setOption("nudoro/set_outdoor", { entity_id: value });
    } else if (action === "send-digest") {
      this._sendDigest();
    } else if (action === "options") {
      history.pushState(null, "", "/config/integrations/integration/nudoro");
      window.dispatchEvent(new CustomEvent("location-changed"));
    }
  }

  _find(uid) {
    const data = this._data;
    if (!data) {
      return undefined;
    }
    return [...data.open, ...data.hidden, ...data.log].find((f) => f.uid === uid);
  }

  _reason(finding) {
    const build = REASONS[this._lang][finding.reason_key];
    if (build) {
      try {
        return build(finding.reason_data || {});
      } catch (err) {
        // Fall back to the English text the integration stored.
      }
    }
    return finding.reason;
  }

  _duration(fromIso, toIso) {
    const minutes = Math.max(0, Math.round((new Date(toIso) - new Date(fromIso)) / 60000));
    if (minutes < 60) {
      return `${minutes} min`;
    }
    const hours = Math.floor(minutes / 60);
    if (hours < 48) {
      return `${hours} h`;
    }
    return `${Math.floor(hours / 24)} d`;
  }

  _time(iso) {
    return new Date(iso).toLocaleString(this._lang === "de" ? "de-DE" : "en-GB", {
      weekday: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  _render() {
    const data = this._data;
    this.shadowRoot.innerHTML = `
      <style>${STYLES}</style>
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <img class="logo" src="${ICON_URL}" alt="">
        <div class="main-title">${escapeHtml(this._t("title"))}
          <span class="subtitle">${escapeHtml(this._t("subtitle"))}</span></div>
        <button class="icon-button" data-action="refresh" title="${escapeHtml(this._t("refresh"))}">
          <ha-icon icon="mdi:refresh"></ha-icon></button>
      </div>
      <div class="content">
        ${this._error ? `<div class="banner error">${escapeHtml(this._error)}</div>` : ""}
        ${this._notice ? `<div class="banner live">${escapeHtml(this._notice)}</div>` : ""}
        ${data ? this._renderBody(data) : `<div class="loading">…</div>`}
      </div>`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
  }

  _renderBody(data) {
    if (this._notice && this._noticeShown && Date.now() - this._noticeShown > 8000) {
      this._notice = null;
    }
    if (this._notice && !this._noticeShown) {
      this._noticeShown = Date.now();
    } else if (!this._notice) {
      this._noticeShown = null;
    }
    const unrated = data.log.filter((f) => !f.feedback).length;
    const enabled = data.detectors.filter((d) => d.enabled).length;
    const recipients = data.delivery?.recipients || [];
    let banner;
    if (data.shadow_mode) {
      banner = `<div class="banner shadow"><ha-icon icon="mdi:eye-outline"></ha-icon>
           <div><b>${escapeHtml(this._t("shadowOn"))}</b><br>${escapeHtml(this._t("shadowOnText"))}
           <br><span class="hint">${escapeHtml(this._t("shadowHowTo"))}</span></div></div>`;
    } else if (!recipients.length) {
      banner = `<div class="banner shadow"><ha-icon icon="mdi:bell-off-outline"></ha-icon>
           <div><b>${escapeHtml(this._t("shadowOff"))}</b><br>${escapeHtml(this._t("noRecipients"))}
           <br><button class="link inline" data-action="options">${escapeHtml(this._t("addRecipient"))}</button></div></div>`;
    } else {
      banner = `<div class="banner live"><ha-icon icon="mdi:bell-ring-outline"></ha-icon>
           <div><b>${escapeHtml(this._t("shadowOff"))}</b><br>${escapeHtml(this._t("liveText"))}
           ${escapeHtml(recipients.map((r) => r.name).join(", "))}</div></div>`;
    }
    const tiles = [
      ["tileOpen", data.open.length, "open"],
      ["tileWeek", data.log.length, "log"],
      ["tileUnrated", unrated, "log-unrated"],
      ["tileDetectors", `${enabled}/${data.detectors.length}`, "detectors"],
    ]
      .map(
        ([label, value, tab]) => `
        <button class="tile" data-action="tab" data-value="${tab}">
          <span class="tile-value">${escapeHtml(value)}</span>
          <span class="tile-label">${escapeHtml(this._t(label))}</span>
        </button>`
      )
      .join("");
    const tabs = [
      ["open", "tabOpen", data.open.length],
      ["log", "tabLog", data.log.length],
      ["hidden", "tabHidden", data.hidden.length],
      ["detectors", "tabDetectors", null],
    ]
      .map(
        ([id, label, count]) => `
        <button class="tab ${this._tab === id ? "active" : ""}" data-action="tab" data-value="${id}">
          ${escapeHtml(this._t(label))}${count === null ? "" : ` <span class="count">${count}</span>`}
        </button>`
      )
      .join("");
    let list;
    if (this._tab === "open") {
      list = this._renderList(data.open, "open", "emptyOpen");
    } else if (this._tab === "log") {
      const entries = this._onlyUnrated ? data.log.filter((f) => !f.feedback) : data.log;
      list = `
        <label class="filter">
          <input type="checkbox" data-action="only-unrated" ${this._onlyUnrated ? "checked" : ""}>
          ${escapeHtml(this._t("onlyUnrated"))}
        </label>
        ${this._renderList(entries, "log", this._onlyUnrated ? "emptyUnrated" : "emptyLog")}`;
    } else if (this._tab === "hidden") {
      list = this._renderList(data.hidden, "hidden", "emptyHidden");
    } else {
      list = this._renderDetectors(data);
    }
    return `${banner}<div class="tiles">${tiles}</div><div class="tabs">${tabs}</div>
      <div class="list">${list}</div>${this._renderFooter(data)}`;
  }

  _renderList(findings, mode, emptyKey) {
    if (!findings.length) {
      return `<div class="empty">${escapeHtml(this._t(emptyKey))}</div>`;
    }
    return findings.map((finding) => this._renderFinding(finding, mode)).join("");
  }

  _renderFinding(f, mode) {
    const lang = this._lang;
    const busy = this._busy.has(f.uid);
    const meta = [
      CATEGORIES[lang][f.category] || f.category,
      ...(f.areas || []),
      f.tier ? TIERS[lang][f.tier] || f.tier : null,
    ].filter(Boolean);
    let status;
    if (f.closed_at) {
      status = `${this._t("endedAfter")} ${this._duration(f.detected_at, f.closed_at)}`;
    } else if (f.acknowledged_at) {
      status = this._t("acknowledged");
    } else if (f.snoozed_until && new Date(f.snoozed_until) > new Date()) {
      status = `${this._t("snoozedUntil")} ${this._time(f.snoozed_until)}`;
    } else {
      status = `${this._t("since")} ${this._duration(f.detected_at, this._data.now)}`;
    }
    const rate = (value, icon, label) => `
      <button class="chip ${f.feedback === value ? `selected ${value}` : ""}" data-action="rate"
        data-id="${escapeHtml(f.uid)}" data-value="${value}" ${busy ? "disabled" : ""}>
        <ha-icon icon="${icon}"></ha-icon>${escapeHtml(this._t(label))}</button>`;
    const action = (name, icon, label) => `
      <button class="chip" data-action="${name}" data-id="${escapeHtml(f.uid)}" ${busy ? "disabled" : ""}>
        <ha-icon icon="${icon}"></ha-icon>${escapeHtml(this._t(label))}</button>`;
    let actions = rate("helpful", "mdi:thumb-up-outline", "helpful") +
      rate("annoying", "mdi:thumb-down-outline", "annoying");
    if (mode === "open") {
      actions += action("acknowledge", "mdi:check", "acknowledge") +
        action("later", "mdi:clock-outline", "later");
    } else if (mode === "hidden") {
      actions += action("restore", "mdi:eye-outline", "restore");
    }
    const target = (f.entity_ids || [])[0];
    if (target && mode !== "hidden") {
      const asking = this._confirmIgnore === f.uid;
      actions += `<button class="chip ${asking ? "selected annoying" : ""}" data-action="ignore"
        data-id="${escapeHtml(f.uid)}" data-value="${escapeHtml(target)}">
        <ha-icon icon="mdi:eye-off-outline"></ha-icon>${escapeHtml(this._t(asking ? "ignoreConfirm" : "ignore"))}</button>`;
    }
    const score = f.score === null || f.score === undefined ? "" : Math.round(f.score * 100);
    return `
      <div class="card ${f.severity === "critical" ? "critical" : ""}">
        <div class="card-head">
          <ha-icon class="cat ${escapeHtml(f.category)}" icon="${ICONS[f.category] || "mdi:information-outline"}"></ha-icon>
          <div class="card-text">
            <div class="reason">${escapeHtml(this._reason(f))}</div>
            <div class="meta">${meta.map(escapeHtml).join(" · ")}</div>
            <div class="meta">${escapeHtml(status)} · ${escapeHtml(this._time(f.detected_at))}${f.shadow ? ` · <span class="tag">${escapeHtml(this._t("shadow"))}</span>` : ""}${f.delivered ? ` · <span class="tag on">${escapeHtml(this._t("pushed"))}</span>` : ""}${f.in_digest ? ` · <span class="tag on">${escapeHtml(this._t("inDigest"))}</span>` : ""}</div>
          </div>
          <div class="score" title="Score">${score}</div>
        </div>
        <div class="actions">${actions}</div>
      </div>`;
  }

  _renderDetectors(data) {
    const lang = this._lang;
    const cards = data.detectors
      .map((d) => {
        const [name, description] = DETECTORS[lang][d.id] || [d.id, ""];
        const rated = d.helpful + d.annoying;
        const helpfulShare = rated ? Math.round((d.helpful / rated) * 100) : 0;
        return `
          <div class="card ${d.enabled ? "" : "off"}">
            <div class="card-head">
              <div class="card-text">
                <div class="reason">${escapeHtml(name)}
                  <span class="tag ${d.enabled ? "on" : ""}">${escapeHtml(this._t(d.enabled ? "enabled" : "disabled"))}</span></div>
                <div class="meta">${escapeHtml(description)}</div>
              </div>
            </div>
            <div class="stats">
              <span><b>${d.total}</b> ${escapeHtml(this._t("findings"))}</span>
              <span><ha-icon icon="mdi:thumb-up-outline"></ha-icon> ${d.helpful}</span>
              <span><ha-icon icon="mdi:thumb-down-outline"></ha-icon> ${d.annoying}</span>
              <span>${escapeHtml(this._t("tileUnrated"))}: ${d.unrated}</span>
            </div>
            ${d.id === "baseline" && d.enabled ? this._renderBaseline(data.baseline) : ""}
            ${rated ? `<div class="bar"><div class="bar-fill" style="width:${helpfulShare}%"></div></div>` : ""}
          </div>`;
      })
      .join("");
    return `${this._renderCoverage(data.coverage)}${cards}<button class="link" data-action="options">${escapeHtml(this._t("editDetectors"))}</button>
      ${this._renderDelivery(data)}`;
  }

  _renderCoverage(cov) {
    if (!cov) {
      return "";
    }
    const keys = ["alarms", "motion", "openings", "batteries", "availability", "consumption", "climate", "thermostats", "appliances", "cooling", "daily_runs"];
    const items = keys
      .filter((k) => cov[k])
      .map((k) => `<span class="cov"><b>${cov[k]}</b> ${escapeHtml(this._t(`cov_${k}`))}</span>`)
      .join("");
    const notes = [this._renderOutdoor(cov)];
    if (cov.weather_sensitive?.length) {
      notes.push(`${escapeHtml(this._t("weatherSensitive"))} ${escapeHtml(cov.weather_sensitive.join(", "))}`);
    }
    const noArea = cov.thermostats - cov.thermostats_with_area;
    if (noArea > 0) {
      notes.push(`${noArea} ${escapeHtml(this._t("thermostatsNoArea"))}`);
    }
    if (cov.ignored?.length) {
      const names = cov.ignored
        .map(
          (id) => `${escapeHtml(this._hass?.states?.[id]?.attributes?.friendly_name || id)}
            <button class="link inline" data-action="unignore" data-value="${escapeHtml(id)}">${escapeHtml(this._t("watchAgain"))}</button>`,
        )
        .join(" · ");
      notes.push(`${escapeHtml(this._t("ignoredTitle"))} ${names}`);
    }
    return `<div class="card coverage"><div class="card-title">${escapeHtml(this._t("coverageTitle"))}</div>
      <div class="meta">${escapeHtml(this._t("coverageText"))}</div>
      <div class="covs">${items}</div>
      ${notes.map((n) => `<div class="meta">${n}</div>`).join("")}</div>`;
  }

  _renderOutdoor(cov) {
    const candidates = cov.outdoor_candidates || [];
    const options = [`<option value="">${escapeHtml(this._t("chooseOther"))}</option>`]
      .concat(
        candidates
          .filter((c) => c.entity_id !== cov.outdoor_entity)
          .map((c) => `<option value="${escapeHtml(c.entity_id)}">${escapeHtml(c.name)}</option>`),
      )
      .concat(cov.outdoor_confirmed ? [`<option value="-">${escapeHtml(this._t("noOutdoor"))}</option>`] : [])
      .join("");
    const select = candidates.length ? `<select class="pick" data-change="outdoor">${options}</select>` : "";
    if (!cov.outdoor_entity) {
      return `${escapeHtml(this._t("outdoorMissing"))} ${select}`;
    }
    const name = `<b>${escapeHtml(cov.outdoor || cov.outdoor_entity)}</b>`;
    if (cov.outdoor_confirmed) {
      return `${escapeHtml(this._t("outdoorFound"))} ${name} <span class="tag on">${escapeHtml(this._t("outdoorConfirmed"))}</span> ${select}`;
    }
    return `${escapeHtml(this._t("outdoorSuggested"))} ${name}
      <button class="chip" data-action="confirm-outdoor" data-value="${escapeHtml(cov.outdoor_entity)}">
      <ha-icon icon="mdi:check"></ha-icon>${escapeHtml(this._t("confirm"))}</button> ${select}`;
  }

  _renderBaseline(baseline) {
    if (!baseline) {
      return "";
    }
    if (!baseline.available) {
      return `<div class="meta">${escapeHtml(this._t("baselineNoRecorder"))}</div>`;
    }
    return `<div class="stats">
        <span><b>${baseline.watched}</b> ${escapeHtml(this._t("baselineWatched"))}</span>
        <span>${baseline.ready} ${escapeHtml(this._t("baselineReady"))}</span>
        <span>${baseline.learning} ${escapeHtml(this._t("baselineLearning"))}</span>
      </div>`;
  }

  _renderDelivery(data) {
    const delivery = data.delivery;
    if (!delivery) {
      return "";
    }
    const people = delivery.recipients.length
      ? delivery.recipients
          .map(
            (r) => `<div class="row"><ha-icon icon="mdi:cellphone"></ha-icon>
              <span class="grow">${escapeHtml(r.name)}${r.admin ? ` <span class="tag on">${escapeHtml(this._t("admin"))}</span>` : ""}
              <span class="meta">${escapeHtml(r.admin ? "" : r.categories.map((c) => CATEGORIES[this._lang][c] || c).join(", "))}</span></span>
              <span class="meta">${r.sent_today} ${escapeHtml(this._t("sentToday"))}</span></div>`,
          )
          .join("")
      : `<div class="meta">${escapeHtml(this._t("noRecipients"))}</div>`;
    const facts = [
      `${this._t("quietHours")}: ${delivery.quiet_start}–${delivery.quiet_end}`,
      `${this._t("digestAt")} ${delivery.digest_time}`,
      `${this._t("budget")}: ${delivery.daily_budget}`,
    ];
    if (delivery.last_digest) {
      facts.push(`${this._t("lastDigest")}: ${this._time(delivery.last_digest)}`);
    }
    const canSend = !delivery.shadow_mode && delivery.recipients.length;
    return `<h3 class="section">${escapeHtml(this._t("delivery"))}</h3>
      <div class="card">${people}
        <div class="meta facts">${facts.map(escapeHtml).join(" · ")}</div>
        ${canSend ? `<div class="actions"><button class="chip" data-action="send-digest">
          <ha-icon icon="mdi:email-fast-outline"></ha-icon>${escapeHtml(this._t("sendDigest"))}</button></div>` : ""}
      </div>`;
  }

  _renderFooter(data) {
    const parts = [];
    if (data.last_run) {
      parts.push(`${this._t("lastRun")}: ${this._time(data.last_run)}`);
    }
    if (!data.weather_entity) {
      parts.push(this._t("noWeather"));
    } else if (data.rain_expected_in_minutes === null) {
      parts.push(this._t("noRain"));
    } else {
      parts.push(`${this._t("rainIn")} ${data.rain_expected_in_minutes} ${this._t("min")}`);
    }
    return `<div class="footer">${parts.map(escapeHtml).join(" · ")}</div>`;
  }
}

const STYLES = `
  :host {
    display: block;
    min-height: 100vh;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--ha-font-family-body, Roboto, Noto, sans-serif);
  }
  .toolbar {
    display: flex;
    align-items: center;
    height: var(--header-height, 56px);
    padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, var(--text-primary-color, #fff));
    border-bottom: var(--app-header-border-bottom, none);
    position: sticky;
    top: 0;
    z-index: 2;
  }
  .main-title { flex: 1; font-size: 20px; margin-left: 8px; }
  .logo { width: 28px; height: 28px; margin-left: 4px; border-radius: 7px; }
  .hint { font-size: 13px; opacity: 0.85; }
  .section { font-size: 16px; font-weight: 500; margin: 24px 4px 8px; }
  .row { display: flex; align-items: center; gap: 10px; padding: 6px 0; }
  .row .grow { flex: 1; }
  .facts { margin-top: 8px; }
  .coverage .card-title { font-weight: 500; margin-bottom: 4px; }
  .covs { display: flex; flex-wrap: wrap; gap: 6px 14px; margin: 10px 0; }
  .cov { font-size: 14px; }
  .coverage .meta { margin-top: 6px; line-height: 2; }
  .pick { font: inherit; padding: 4px 8px; border-radius: 8px; border: 1px solid var(--divider-color);
    background: var(--card-background-color); color: var(--primary-text-color); }
  .link.inline { padding: 4px 0; margin: 0; }
  .subtitle { font-size: 13px; opacity: 0.8; margin-left: 8px; }
  .icon-button {
    background: none; border: none; color: inherit; cursor: pointer;
    padding: 8px; border-radius: 50%;
  }
  .content { max-width: 880px; margin: 0 auto; padding: 16px; box-sizing: border-box; }
  .banner {
    display: flex; gap: 12px; align-items: flex-start;
    padding: 12px 16px; border-radius: 12px; margin-bottom: 16px; line-height: 1.4;
  }
  .banner.shadow {
    background: rgba(var(--rgb-warning-color, 255, 152, 0), 0.15);
    border: 1px solid var(--warning-color, #ff9800);
  }
  .banner.live {
    background: rgba(var(--rgb-success-color, 76, 175, 80), 0.15);
    border: 1px solid var(--success-color, #4caf50);
  }
  .banner.error {
    background: rgba(var(--rgb-error-color, 219, 68, 55), 0.15);
    border: 1px solid var(--error-color, #db4437);
  }
  .tiles { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 16px; }
  .tile {
    display: flex; flex-direction: column; align-items: flex-start; gap: 2px;
    padding: 12px; cursor: pointer; text-align: left; font: inherit;
    color: inherit;
    background: var(--ha-card-background, var(--card-background-color, #fff));
    border: 1px solid var(--divider-color, #e0e0e0);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .tile-value { font-size: 24px; font-weight: 500; }
  .tile-label { font-size: 12px; color: var(--secondary-text-color); }
  .tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--divider-color, #e0e0e0); margin-bottom: 12px; overflow-x: auto; }
  .tab {
    background: none; border: none; color: var(--secondary-text-color);
    padding: 10px 12px; cursor: pointer; font: inherit; white-space: nowrap;
    border-bottom: 2px solid transparent;
  }
  .tab.active { color: var(--primary-color); border-bottom-color: var(--primary-color); }
  .count {
    display: inline-block; min-width: 18px; padding: 0 6px; border-radius: 9px;
    background: var(--secondary-background-color, #eee); font-size: 12px; text-align: center;
  }
  .card {
    background: var(--ha-card-background, var(--card-background-color, #fff));
    border: 1px solid var(--divider-color, #e0e0e0);
    border-radius: var(--ha-card-border-radius, 12px);
    box-shadow: var(--ha-card-box-shadow, none);
    padding: 12px 16px; margin-bottom: 10px;
  }
  .card.critical { border-color: var(--error-color, #db4437); }
  .card.off { opacity: 0.6; }
  .card-head { display: flex; gap: 12px; align-items: flex-start; }
  .card-text { flex: 1; min-width: 0; }
  .reason { font-size: 15px; font-weight: 500; overflow-wrap: anywhere; }
  .meta { font-size: 13px; color: var(--secondary-text-color); margin-top: 2px; }
  .cat { color: var(--primary-color); margin-top: 2px; }
  .cat.security { color: var(--error-color, #db4437); }
  .cat.device_health { color: var(--warning-color, #ff9800); }
  .score {
    font-size: 13px; font-weight: 500; color: var(--secondary-text-color);
    border: 1px solid var(--divider-color, #e0e0e0); border-radius: 8px; padding: 2px 6px;
  }
  .tag {
    font-size: 11px; padding: 1px 6px; border-radius: 8px;
    background: var(--secondary-background-color, #eee); color: var(--secondary-text-color);
  }
  .tag.on { background: rgba(var(--rgb-success-color, 76, 175, 80), 0.2); color: var(--primary-text-color); }
  .actions { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; padding-left: 36px; }
  .chip {
    display: inline-flex; align-items: center; gap: 4px;
    padding: 4px 10px; border-radius: 16px; cursor: pointer; font: inherit; font-size: 13px;
    color: var(--primary-text-color);
    background: transparent;
    border: 1px solid var(--divider-color, #e0e0e0);
    --mdc-icon-size: 16px;
  }
  .chip:disabled { opacity: 0.5; cursor: default; }
  .chip.selected.helpful { background: rgba(var(--rgb-success-color, 76, 175, 80), 0.2); border-color: var(--success-color, #4caf50); }
  .chip.selected.annoying { background: rgba(var(--rgb-error-color, 219, 68, 55), 0.2); border-color: var(--error-color, #db4437); }
  .stats { display: flex; flex-wrap: wrap; gap: 16px; font-size: 13px; color: var(--secondary-text-color); margin-top: 8px; --mdc-icon-size: 16px; }
  .bar { height: 6px; border-radius: 3px; background: rgba(var(--rgb-error-color, 219, 68, 55), 0.35); margin-top: 8px; overflow: hidden; }
  .bar-fill { height: 100%; background: var(--success-color, #4caf50); }
  .filter { display: inline-flex; align-items: center; gap: 6px; font-size: 14px; margin-bottom: 10px; cursor: pointer; }
  .empty { padding: 32px 16px; text-align: center; color: var(--secondary-text-color); }
  .loading { padding: 32px; text-align: center; color: var(--secondary-text-color); }
  .link { background: none; border: none; color: var(--primary-color); cursor: pointer; font: inherit; padding: 8px 0; }
  .footer { font-size: 12px; color: var(--secondary-text-color); text-align: center; margin: 16px 0 32px; }
  @media (max-width: 600px) {
    .tiles { grid-template-columns: repeat(2, 1fr); }
    .tab { padding: 10px 8px; font-size: 14px; }
    .tab .count { display: none; }
    .content { padding: 12px; }
    .actions { padding-left: 0; }
    .subtitle { display: none; }
  }
`;

customElements.define("nudoro-panel", NudoroPanel);

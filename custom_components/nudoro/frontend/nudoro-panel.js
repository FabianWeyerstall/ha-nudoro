// Nudoro panel: what needs attention now, the history to rate it, hidden
// findings and what Nudoro watches. Plain web component, no build step. Talks to
// the integration through the nudoro/* WebSocket commands (admins only).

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

const STRINGS = {
  en: {
    title: "Nudoro",
    subtitle: "Only what's notable",
    refresh: "Refresh",
    calm: "All calm",
    calmSub: "Nothing needs your attention. Nudoro speaks up when something is notable.",
    oneThing: "1 thing deserves your attention",
    nThings: "{n} things deserve your attention",
    criticalOne: "Critical: act now",
    openSub: "Most important first. Tick off what you have seen.",
    shadowPill: "Shadow mode: nobody is notified",
    shadowHint:
      "Nudoro only records what it would have said. Rate the findings, then switch on real notifications under Settings.",
    livePill: "Live",
    liveTo: "notifies {names}",
    noRecipientPill: "Live, but no recipient",
    addRecipient: "Add recipient",
    statWeek: "in 7 days",
    statUnrated: "to rate",
    statDetectors: "detectors on",
    tabOpen: "Open",
    tabLog: "History",
    tabHidden: "Hidden",
    tabDetectors: "Settings",
    helpful: "Helpful",
    annoying: "Annoying",
    rateQuestion: "Should Nudoro tell you things like this?",
    rateQuestionShadow: "Should Nudoro have told you this?",
    rateHint: "Your answer decides what reaches you next time.",
    rateYes: "Yes, helpful",
    rateNo: "No, annoying",
    ratedHelpful: "Helpful: Nudoro rates things like this higher from now on.",
    ratedAnnoying: "Annoying: Nudoro rates things like this lower from now on, rather the daily brief than a push.",
    ratedAnnoyingCritical: "Annoying: noted. Critical alarms still always come through.",
    change: "Change",
    acknowledge: "Got it",
    later: "Later",
    restore: "Show again",
    more: "More",
    ignore: "Ignore this device",
    ignoreConfirm: "Tap again: never look at it again",
    onlyUnrated: "Only unrated",
    emptyOpen: "Nothing open. The house is quiet.",
    emptyLog: "No findings in the last 7 days.",
    emptyHidden: "Nothing hidden.",
    emptyUnrated: "Everything rated. Thank you!",
    today: "Today",
    yesterday: "Yesterday",
    since: "for",
    endedAfter: "ended after",
    acknowledged: "ticked off",
    snoozedUntil: "hidden until",
    pushed: "pushed",
    inDigest: "in the brief",
    shadow: "shadow",
    critical: "Critical",
    importance: "Importance",
    whyTitle: "Why this importance?",
    partUrgency: "Urgency",
    partImportance: "Significance",
    partCategory: "Category",
    partActionable: "You can do something",
    baseSum: "Sum",
    repeats: "Already reported {n}× in the last 24 h",
    ratings: "Your earlier ratings",
    criticalFloor: "Critical: never below {n}",
    result: "Result",
    otherFactors: "Repeats and ratings",
    thresholdsText:
      "From {immediate} a push comes at once, from {next_moment} at the next good moment, from {digest} in the daily brief, below that only here.",
    enabled: "on",
    disabled: "off",
    findingsN: "{n} findings",
    helpfulN: "{n} helpful",
    annoyingN: "{n} annoying",
    editDetectors: "Change in the integration options",
    lastRun: "Last check",
    rainIn: "Rain expected in",
    noRain: "No rain expected",
    noWeather: "No weather entity selected",
    notLoaded: "Nudoro is not set up or not loaded.",
    min: "min",
    coverageTitle: "Watched automatically",
    coverageText: "No labels, rules or YAML. This is what Nudoro found in your home.",
    cov_alarms: "safety detectors",
    cov_motion: "motion sensors",
    cov_openings: "windows, doors, gates",
    cov_batteries: "batteries",
    cov_availability: "devices that must report",
    cov_consumption: "meters with normal values",
    cov_climate: "room climate sensors",
    cov_thermostats: "thermostats",
    cov_appliances: "appliances",
    cov_cooling: "fridges and freezers",
    cov_daily_runs: "daily runs",
    outdoorTitle: "Outdoor thermometer",
    outdoorSuggested: "Suggestion",
    outdoorConfirmed: "confirmed",
    outdoorMissing: "None found. Pick one so consumption is checked against the weather.",
    confirm: "Confirm",
    chooseOther: "Choose another …",
    noOutdoor: "None",
    weatherSensitive: "Follow the weather",
    thermostatsNoArea: "Thermostats without an area: {n}. Assign one so open windows can be matched.",
    ignoredTitle: "Ignored",
    openEntity: "Show values, history and settings",
    howScored: "How is this scored?",
    newNormal: "New normal",
    newNormalHint: "The device has a new job: learn its normal values again from now on",
    editRecipient: "Edit recipient",
    recipientName: "Name",
    recipientTarget: "Send to",
    targetApp: "Companion App (with buttons)",
    targetEntity: "Notify entities",
    targetService: "Other services",
    noTargets: "No phone or notify entity found. Install the Companion App on a phone first.",
    recipientPerson: "Person",
    recipientPersonHint: "Optional: pushes for the next moment wait until this person is home.",
    nobody: "—",
    recipientAdmin: "Gets everything (admin)",
    recipientCategories: "Categories",
    save: "Save",
    cancel: "Cancel",
    remove: "Remove",
    removeConfirm: "Tap again to remove",
    edit: "Edit",
    devicesTitle: "Special devices",
    devicesText: "Nudoro finds most of this on its own. Add only what it does not recognise. Several per list.",
    list_daily_run_entities: "Must run daily",
    list_daily_run_entities_hint: "Pool pump & co.: a finding if it was off for 26 h.",
    list_appliance_entities: "Appliances with a finish",
    list_appliance_entities_hint: "Washer, dryer, dishwasher: a note when the programme is done.",
    list_cooling_entities: "Fridges and freezers",
    list_cooling_entities_hint: "A finding when the compressor no longer stops.",
    list_baseline_entities: "Also watch normal values",
    list_baseline_entities_hint: "Any other sensor with statistics, e.g. the freezer thermometer.",
    alreadyFound: "Found by itself: {names}",
    addDevice: "+ Add device…",
    suggested: "suggested",
    relearning: "Learning anew: {names}",
    watchAgain: "watch again",
    baselineWatched: "{n} sensors watched",
    baselineReady: "{n} ready",
    baselineLearning: "{n} still learning",
    baselineNoRecorder: "Needs the recorder with long-term statistics.",
    delivery: "Notifications",
    deliveryText: "Who gets which findings: on a phone with the Companion App, via Telegram or any other notify entity.",
    realPushes: "Send real notifications",
    realPushesOn: "On: findings reach the recipients below.",
    realPushesOff: "Off (shadow mode): Nudoro only records what it would have said.",
    realPushesNoRecipient: "Add a recipient first, otherwise nobody gets anything.",
    noRecipientsYet: "Nobody gets notifications yet",
    detectorsTitle: "Detectors",
    admin: "admin",
    sentToday: "{n} pushes today",
    quietHours: "Quiet hours",
    digestAt: "Daily brief",
    budget: "Interruptions per day",
    lastDigest: "Last brief",
    sendDigest: "Send daily brief now",
    digestSent: "Daily briefs sent:",
    noRecipients: "No recipient yet. Add one on the integration page.",
  },
  de: {
    title: "Nudoro",
    subtitle: "Nur, was zählt",
    refresh: "Aktualisieren",
    calm: "Alles ruhig",
    calmSub: "Gerade braucht nichts deine Aufmerksamkeit. Nudoro meldet sich, wenn etwas bemerkenswert ist.",
    oneThing: "1 Sache verdient deine Aufmerksamkeit",
    nThings: "{n} Sachen verdienen deine Aufmerksamkeit",
    criticalOne: "Kritisch: jetzt handeln",
    openSub: "Das Wichtigste zuerst. Hake ab, was du gesehen hast.",
    shadowPill: "Schattenmodus: niemand wird benachrichtigt",
    shadowHint:
      "Nudoro protokolliert nur, was es gesagt hätte. Bewerte die Befunde und schalte dann unter Einstellungen echte Benachrichtigungen ein.",
    livePill: "Live",
    liveTo: "benachrichtigt {names}",
    noRecipientPill: "Live, aber ohne Empfänger",
    addRecipient: "Empfänger hinzufügen",
    statWeek: "in 7 Tagen",
    statUnrated: "zu bewerten",
    statDetectors: "Detektoren an",
    tabOpen: "Offen",
    tabLog: "Verlauf",
    tabHidden: "Ausgeblendet",
    tabDetectors: "Einstellungen",
    helpful: "Hilfreich",
    annoying: "Nervt",
    rateQuestion: "Soll Nudoro dir so etwas melden?",
    rateQuestionShadow: "Hätte Nudoro dir das melden sollen?",
    rateHint: "Deine Antwort entscheidet, was künftig bei dir ankommt.",
    rateYes: "Ja, hilfreich",
    rateNo: "Nein, nervt",
    ratedHelpful: "Hilfreich: Nudoro stuft so etwas ab jetzt höher ein.",
    ratedAnnoying: "Nervt: Nudoro stuft so etwas ab jetzt niedriger ein, eher Tagesbrief als Push.",
    ratedAnnoyingCritical: "Nervt: vermerkt. Kritische Alarme kommen trotzdem immer durch.",
    change: "Ändern",
    acknowledge: "Abhaken",
    later: "Später",
    restore: "Wieder anzeigen",
    more: "Mehr",
    ignore: "Dieses Gerät ignorieren",
    ignoreConfirm: "Nochmal tippen: nie mehr beachten",
    onlyUnrated: "Nur unbewertete",
    emptyOpen: "Nichts offen. Im Haus ist es ruhig.",
    emptyLog: "Keine Befunde in den letzten 7 Tagen.",
    emptyHidden: "Nichts ausgeblendet.",
    emptyUnrated: "Alles bewertet. Danke!",
    today: "Heute",
    yesterday: "Gestern",
    since: "seit",
    endedAfter: "beendet nach",
    acknowledged: "abgehakt",
    snoozedUntil: "ausgeblendet bis",
    pushed: "gepusht",
    inDigest: "im Brief",
    shadow: "Schatten",
    critical: "Kritisch",
    importance: "Wichtigkeit",
    whyTitle: "Woher kommt die Wichtigkeit?",
    partUrgency: "Dringlichkeit",
    partImportance: "Bedeutung",
    partCategory: "Kategorie",
    partActionable: "Man kann etwas tun",
    baseSum: "Summe",
    repeats: "Schon {n}× in den letzten 24 h gemeldet",
    ratings: "Deine bisherigen Bewertungen",
    criticalFloor: "Kritisch: nie unter {n}",
    result: "Ergebnis",
    otherFactors: "Wiederholung und Bewertungen",
    thresholdsText:
      "Ab {immediate} kommt sofort ein Push, ab {next_moment} im nächsten passenden Moment, ab {digest} im Tagesbrief, darunter nur hier.",
    enabled: "an",
    disabled: "aus",
    findingsN: "{n} Befunde",
    helpfulN: "{n} hilfreich",
    annoyingN: "{n} nervt",
    editDetectors: "In den Optionen der Integration ändern",
    lastRun: "Letzte Prüfung",
    rainIn: "Regen erwartet in",
    noRain: "Kein Regen erwartet",
    noWeather: "Keine Wetter-Entität gewählt",
    notLoaded: "Nudoro ist nicht eingerichtet oder nicht geladen.",
    min: "min",
    coverageTitle: "Automatisch beobachtet",
    coverageText: "Ohne Labels, Regeln oder YAML. Das hat Nudoro bei dir gefunden.",
    cov_alarms: "Sicherheitsmelder",
    cov_motion: "Bewegungsmelder",
    cov_openings: "Fenster, Türen, Tore",
    cov_batteries: "Batterien",
    cov_availability: "Geräte, die sich melden",
    cov_consumption: "Zähler mit Normalwerten",
    cov_climate: "Raumklima-Sensoren",
    cov_thermostats: "Thermostate",
    cov_appliances: "Haushaltsgeräte",
    cov_cooling: "Kühl- und Gefriergeräte",
    cov_daily_runs: "tägliche Läufe",
    outdoorTitle: "Außenthermometer",
    outdoorSuggested: "Vorschlag",
    outdoorConfirmed: "bestätigt",
    outdoorMissing: "Keins gefunden. Wähle eines, damit Verbräuche wetterbereinigt geprüft werden.",
    confirm: "Bestätigen",
    chooseOther: "Anderes wählen …",
    noOutdoor: "Keins",
    weatherSensitive: "Folgen dem Wetter",
    thermostatsNoArea: "Thermostate ohne Bereich: {n}. Weise ihnen einen zu, damit offene Fenster zugeordnet werden.",
    ignoredTitle: "Ignoriert",
    openEntity: "Werte, Verlauf und Einstellungen zeigen",
    howScored: "Wie wird gewertet?",
    newNormal: "Neuer Normalwert",
    newNormalHint: "Das Gerät hat eine neue Aufgabe: Normalwerte ab jetzt neu lernen",
    editRecipient: "Empfänger bearbeiten",
    recipientName: "Name",
    recipientTarget: "Senden an",
    targetApp: "Companion App (mit Knöpfen)",
    targetEntity: "Benachrichtigungs-Entitäten",
    targetService: "Andere Dienste",
    noTargets: "Kein Handy und keine Benachrichtigungs-Entität gefunden. Installiere zuerst die Companion App auf einem Handy.",
    recipientPerson: "Person",
    recipientPersonHint: "Optional: Pushes für den nächsten Moment warten, bis die Person zu Hause ist.",
    nobody: "—",
    recipientAdmin: "Bekommt alles (Admin)",
    recipientCategories: "Kategorien",
    save: "Speichern",
    cancel: "Abbrechen",
    remove: "Entfernen",
    removeConfirm: "Nochmal tippen zum Entfernen",
    edit: "Bearbeiten",
    devicesTitle: "Besondere Geräte",
    devicesText: "Das meiste erkennt Nudoro selbst. Ergänze nur, was es nicht erkennt. Mehrere pro Liste.",
    list_daily_run_entities: "Muss täglich laufen",
    list_daily_run_entities_hint: "Poolpumpe & Co.: ein Befund, wenn sie 26 h aus war.",
    list_appliance_entities: "Geräte mit „fertig“-Meldung",
    list_appliance_entities_hint: "Waschmaschine, Trockner, Spülmaschine: Meldung, wenn das Programm fertig ist.",
    list_cooling_entities: "Kühl- und Gefriergeräte",
    list_cooling_entities_hint: "Ein Befund, wenn der Kompressor nicht mehr aufhört.",
    list_baseline_entities: "Normalwerte auch beobachten für",
    list_baseline_entities_hint: "Jeder andere Sensor mit Statistik, z. B. das Thermometer der Gefriertruhe.",
    alreadyFound: "Schon selbst erkannt: {names}",
    addDevice: "+ Gerät hinzufügen …",
    suggested: "Vorschlag",
    relearning: "Lernt neu: {names}",
    watchAgain: "wieder beobachten",
    baselineWatched: "{n} Sensoren beobachtet",
    baselineReady: "{n} bereit",
    baselineLearning: "{n} lernen noch",
    baselineNoRecorder: "Braucht den Recorder mit Langzeitstatistik.",
    delivery: "Benachrichtigungen",
    deliveryText: "Wer welche Befunde bekommt: aufs Handy mit Companion App, per Telegram oder an jede andere Benachrichtigungs-Entität.",
    realPushes: "Echte Benachrichtigungen senden",
    realPushesOn: "An: Befunde gehen an die Empfänger unten.",
    realPushesOff: "Aus (Schattenmodus): Nudoro protokolliert nur, was es gesagt hätte.",
    realPushesNoRecipient: "Füge zuerst einen Empfänger hinzu, sonst bekommt niemand etwas.",
    noRecipientsYet: "Noch bekommt niemand Benachrichtigungen",
    detectorsTitle: "Detektoren",
    admin: "Admin",
    sentToday: "{n} Pushes heute",
    quietHours: "Ruhezeit",
    digestAt: "Tagesbrief",
    budget: "Unterbrechungen pro Tag",
    lastDigest: "Letzter Brief",
    sendDigest: "Tagesbrief jetzt senden",
    digestSent: "Tagesbriefe gesendet:",
    noRecipients: "Noch kein Empfänger. Füge einen auf der Seite der Integration hinzu.",
  },
};

const CATEGORY_COLORS = {
  security: "#e5484d",
  weather_building: "#0b84f3",
  energy: "#f5a524",
  household: "#12a594",
  device_health: "#8e4ec6",
  comfort: "#46a758",
};

const TIER_STYLE = {
  critical: ["#e5484d", "mdi:alert-octagon"],
  immediate: ["#e5484d", "mdi:bell-alert-outline"],
  next_moment: ["#f76b15", "mdi:bell-ring-outline"],
  digest: ["#0b84f3", "mdi:email-outline"],
  pull_only: ["#8b8d98", "mdi:eye-outline"],
  discard: ["#8b8d98", "mdi:minus-circle-outline"],
};

const DETECTOR_ICONS = {
  window_rain: "mdi:weather-pouring",
  open_too_long: "mdi:window-open-variant",
  nobody_home_open: "mdi:home-export-outline",
  battery_low: "mdi:battery-low",
  unavailable: "mdi:lan-disconnect",
  baseline: "mdi:chart-bell-curve-cumulative",
  appliance_done: "mdi:washing-machine",
  expected_run_missing: "mdi:pump-off",
  stale: "mdi:thermometer-off",
  heating_window: "mdi:radiator",
  heating_ineffective: "mdi:radiator-off",
  safety_alarm: "mdi:alarm-light-outline",
  motion_away: "mdi:motion-sensor",
  cooling_continuous: "mdi:fridge-alert-outline",
};

const COVERAGE_ICONS = {
  alarms: "mdi:smoke-detector-variant",
  motion: "mdi:motion-sensor",
  openings: "mdi:window-closed-variant",
  batteries: "mdi:battery-outline",
  availability: "mdi:access-point-network",
  consumption: "mdi:lightning-bolt-outline",
  climate: "mdi:thermometer",
  thermostats: "mdi:thermostat",
  appliances: "mdi:washing-machine",
  cooling: "mdi:fridge-outline",
  daily_runs: "mdi:calendar-sync-outline",
};

function errorText(err) {
  if (!err) {
    return "";
  }
  if (typeof err === "string") {
    return err;
  }
  if (typeof err.message === "string" && err.message) {
    return err.message;
  }
  if (err.message && typeof err.message.message === "string") {
    return err.message.message;
  }
  if (typeof err.code === "string") {
    return err.code;
  }
  try {
    return JSON.stringify(err);
  } catch (_) {
    return String(err);
  }
}

function fill(text, values) {
  return String(text).replace(/\{(\w+)\}/g, (_, key) => (key in values ? values[key] : `{${key}}`));
}

const DOCS_URL = "https://github.com/FabianWeyerstall/ha-nudoro#";
const DOCS_SCORING_EN = `${DOCS_URL}how-findings-are-scored`;
const DOCS_SCORING_DE = `${DOCS_URL}wie-befunde-gewertet-werden`;

class NudoroPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tab = "open";
    this._onlyUnrated = false;
    this._data = null;
    this._error = null;
    this._notice = null;
    this._busy = new Set();
    this._explain = new Set();
    this._menu = null;
    this._confirmIgnore = null;
    this._setup = null;
    this._form = null;
    this._confirmRemove = null;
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

  _t(key, values) {
    const text = STRINGS[this._lang][key] ?? STRINGS.en[key] ?? key;
    return values ? fill(text, values) : text;
  }

  _e(key, values) {
    return escapeHtml(this._t(key, values));
  }

  async _load() {
    if (!this._hass) {
      return;
    }
    try {
      this._data = await this._hass.callWS({ type: "nudoro/overview" });
      this._error = null;
      this._failures = 0;
    } catch (err) {
      // Nudoro reloads after a change in the options; keep the last view and
      // try again quietly a few times before showing an error.
      this._failures = (this._failures || 0) + 1;
      if (this._data && this._failures <= 3) {
        setTimeout(() => this._load(), 2000);
        return;
      }
      this._error = err?.code === "not_loaded" ? this._t("notLoaded") : errorText(err);
    }
    if (this._tab === "detectors") {
      await this._loadSetup();
    }
    // Do not wipe what someone is typing into the recipient form.
    if (!this._form) {
      this._render();
    }
  }

  async _loadSetup() {
    try {
      const [recipients, devices] = await Promise.all([
        this._hass.callWS({ type: "nudoro/recipients" }),
        this._hass.callWS({ type: "nudoro/devices" }),
      ]);
      this._setup = { ...recipients, devices };
    } catch (_) {
      // Older backend or reloading: the cards simply stay as they were.
    }
  }

  async _saveRecipient() {
    const root = this.shadowRoot;
    const value = (name) => root.querySelector(`[name="${name}"]`);
    const payload = {
      recipient_id: this._form.id || null,
      name: value("r-name").value.trim(),
      target: value("r-target").value,
      admin: value("r-admin").checked,
      categories: [...root.querySelectorAll('[name="r-category"]:checked')].map((el) => el.value),
      person: value("r-person").value || null,
    };
    if (!payload.name || !payload.target) {
      value(payload.name ? "r-target" : "r-name").focus();
      return;
    }
    try {
      await this._hass.callWS({ type: "nudoro/save_recipient", ...payload });
      this._form = null;
      this._error = null;
    } catch (err) {
      this._error = errorText(err);
    }
    await this._load();
  }

  async _removeRecipient(id) {
    try {
      await this._hass.callWS({ type: "nudoro/remove_recipient", recipient_id: id });
      this._form = null;
    } catch (err) {
      this._error = errorText(err);
    }
    await this._load();
  }

  async _setList(key, entityIds) {
    const devices = this._setup?.devices;
    if (devices?.[key]) {
      // Show the change at once; the integration reloads in the background.
      const all = [...devices[key].selected, ...devices[key].candidates];
      devices[key].selected = entityIds.map((id) => all.find((e) => e.entity_id === id) || { entity_id: id, name: id });
      devices[key].candidates = devices[key].candidates.filter((e) => !entityIds.includes(e.entity_id));
      this._render();
    }
    await this._setOption("nudoro/set_list", { key, entity_ids: entityIds });
  }

  async _act(type, findingId, extra = {}) {
    this._busy.add(findingId);
    this._render();
    try {
      await this._hass.callWS({ type, finding_id: findingId, ...extra });
    } catch (err) {
      this._error = errorText(err);
    } finally {
      this._busy.delete(findingId);
      await this._load();
    }
  }

  async _sendDigest() {
    try {
      const result = await this._hass.callWS({ type: "nudoro/send_digest" });
      this._notice = `${this._t("digestSent")} ${result.sent}`;
      setTimeout(() => {
        this._notice = null;
        this._render();
      }, 8000);
    } catch (err) {
      this._error = errorText(err);
    }
    await this._load();
  }

  async _setOption(type, payload) {
    try {
      await this._hass.callWS({ type, ...payload });
    } catch (err) {
      this._error = errorText(err);
    }
    // The integration reloads; give it a moment before reading again.
    setTimeout(() => this._load(), 1500);
  }

  _onChange(event) {
    const target = event.target.closest("[data-change]");
    if (target?.dataset.change === "list-add" && target.value) {
      const key = target.dataset.key;
      const chosen = (this._setup?.devices?.[key]?.selected || []).map((e) => e.entity_id);
      this._setList(key, [...chosen, target.value]);
      return;
    }
    if (target?.dataset.change === "outdoor" && target.value !== "") {
      this._setOption("nudoro/set_outdoor", {
        entity_id: target.value === "-" ? null : target.value,
      });
    }
  }

  async _onClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target) {
      if (this._menu) {
        this._menu = null;
        this._confirmIgnore = null;
        this._render();
      }
      return;
    }
    const { action, id, value } = target.dataset;
    if (action !== "menu" && action !== "ignore") {
      this._menu = null;
      this._confirmIgnore = null;
    }
    if (action !== "remove-recipient") {
      this._confirmRemove = null;
    }
    if (action === "tab") {
      this._tab = value === "log-unrated" ? "log" : value;
      if (value === "log-unrated") {
        this._onlyUnrated = true;
      }
      this._render();
      if (this._tab === "detectors" && !this._setup) {
        this._loadSetup().then(() => this._render());
      }
    } else if (action === "refresh") {
      this._load();
    } else if (action === "only-unrated") {
      this._onlyUnrated = !this._onlyUnrated;
      this._render();
    } else if (action === "explain") {
      if (this._explain.has(id)) {
        this._explain.delete(id);
      } else {
        this._explain.add(id);
      }
      this._render();
    } else if (action === "menu") {
      this._menu = this._menu === id ? null : id;
      this._confirmIgnore = null;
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
      this._menu = null;
      this._setOption("nudoro/ignore", { entity_id: value });
    } else if (action === "unignore") {
      this._setOption("nudoro/ignore", { entity_id: value, ignore: false });
    } else if (action === "go-settings" || action === "go-add-recipient") {
      this._tab = "detectors";
      if (action === "go-add-recipient") {
        this._form = { id: null };
      }
      if (!this._setup) {
        await this._loadSetup();
      }
      this._render();
      this.shadowRoot.querySelector(".card.delivery")?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (action === "toggle-live") {
      this._setOption("nudoro/set_shadow", { enabled: !this._data.shadow_mode });
      this._data.shadow_mode = !this._data.shadow_mode;
      this._render();
    } else if (action === "open-entity") {
      this._openEntity(value);
    } else if (action === "new-normal") {
      this._act("nudoro/new_normal", id);
    } else if (action === "add-recipient") {
      this._form = { id: null };
      this._render();
      this.shadowRoot.querySelector('[name="r-name"]')?.focus();
    } else if (action === "edit-recipient") {
      this._form = { id };
      this._render();
    } else if (action === "cancel-recipient") {
      this._form = null;
      this._render();
    } else if (action === "save-recipient") {
      this._saveRecipient();
    } else if (action === "remove-recipient") {
      if (this._confirmRemove !== id) {
        this._confirmRemove = id;
        this._render();
        return;
      }
      this._confirmRemove = null;
      this._removeRecipient(id);
    } else if (action === "list-remove") {
      const key = target.dataset.key;
      const chosen = (this._setup?.devices?.[key]?.selected || []).map((e) => e.entity_id);
      this._setList(key, chosen.filter((entityId) => entityId !== value));
    } else if (action === "confirm-outdoor") {
      this._setOption("nudoro/set_outdoor", { entity_id: value });
    } else if (action === "send-digest") {
      this._sendDigest();
    } else if (action === "options") {
      history.pushState(null, "", "/config/integrations/integration/nudoro");
      window.dispatchEvent(new CustomEvent("location-changed"));
    } else {
      this._render();
    }
  }

  _openEntity(entityId) {
    // Home Assistant's own dialog: values, history, and the settings where
    // the entity can be renamed or moved to another area.
    this.dispatchEvent(
      new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId } }),
    );
  }

  _entityName(entityId) {
    return this._hass?.states?.[entityId]?.attributes?.friendly_name || entityId;
  }

  _renderEntities(entityIds) {
    const ids = (entityIds || []).slice(0, 3);
    if (!ids.length) {
      return "";
    }
    return `<div class="entities">${ids
      .map(
        (id) => `<button class="entity" data-action="open-entity" data-value="${escapeHtml(id)}" title="${this._e("openEntity")}">
          <ha-icon icon="mdi:chart-line"></ha-icon><span>${escapeHtml(this._entityName(id))}</span><ha-icon class="chev" icon="mdi:chevron-right"></ha-icon></button>`,
      )
      .join("")}</div>`;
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

  _locale() {
    return this._lang === "de" ? "de-DE" : "en-GB";
  }

  _time(iso) {
    return new Date(iso).toLocaleString(this._locale(), {
      weekday: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  _clock(iso) {
    return new Date(iso).toLocaleTimeString(this._locale(), { hour: "2-digit", minute: "2-digit" });
  }

  _dayLabel(iso) {
    const day = new Date(iso);
    const today = new Date(this._data?.now || Date.now());
    const start = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const diff = Math.round((start(today) - start(day)) / 86400000);
    if (diff === 0) {
      return this._t("today");
    }
    if (diff === 1) {
      return this._t("yesterday");
    }
    return day.toLocaleDateString(this._locale(), { weekday: "long", day: "numeric", month: "long" });
  }

  _render() {
    const data = this._data;
    this.shadowRoot.innerHTML = `
      <style>${STYLES}</style>
      <div class="toolbar">
        <ha-menu-button></ha-menu-button>
        <img class="logo" src="${ICON_URL}" alt="">
        <div class="main-title">${this._e("title")}<span class="subtitle">${this._e("subtitle")}</span></div>
        <button class="icon-button" data-action="refresh" title="${this._e("refresh")}" aria-label="${this._e("refresh")}">
          <ha-icon icon="mdi:refresh"></ha-icon></button>
      </div>
      <div class="content">
        ${this._error ? `<div class="banner error"><ha-icon icon="mdi:alert-circle-outline"></ha-icon>${escapeHtml(this._error)}</div>` : ""}
        ${this._notice ? `<div class="banner ok"><ha-icon icon="mdi:check-circle-outline"></ha-icon>${escapeHtml(this._notice)}</div>` : ""}
        ${data ? this._renderBody(data) : `<div class="loading"><img src="${ICON_URL}" alt=""></div>`}
      </div>`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) {
      menu.hass = this._hass;
      menu.narrow = this._narrow;
    }
  }

  _renderBody(data) {
    const unrated = data.log.filter((f) => !f.feedback).length;
    const tabs = [
      ["open", "tabOpen", data.open.length],
      ["log", "tabLog", data.log.length],
      ["hidden", "tabHidden", data.hidden.length],
      ["detectors", "tabDetectors", null],
    ]
      .map(
        ([id, key, count]) => `
        <button class="tab ${this._tab === id ? "active" : ""}" data-action="tab" data-value="${id}">
          ${this._e(key)}${count ? `<span class="count">${count}</span>` : ""}</button>`,
      )
      .join("");
    let body;
    if (this._tab === "log") {
      body = this._renderLog(data);
    } else if (this._tab === "hidden") {
      body = this._renderList(data.hidden, "hidden", "emptyHidden");
    } else if (this._tab === "detectors") {
      body = this._renderDetectors(data);
    } else {
      body = this._renderList(data.open, "open", "emptyOpen");
    }
    return `
      ${this._renderHero(data, unrated)}
      <nav class="tabs" role="tablist">${tabs}</nav>
      <section class="panel-body">${body}</section>
      ${this._renderFooter(data)}`;
  }

  _renderHero(data, unrated) {
    const open = data.open.length;
    const critical = data.open.some((f) => f.severity === "critical");
    const state = critical ? "alert" : open ? "attention" : "calm";
    const icon = critical ? "mdi:alert-octagon" : open ? "mdi:bell-badge-outline" : "mdi:home-heart";
    let headline;
    if (critical) {
      headline = this._t("criticalOne");
    } else if (open === 0) {
      headline = this._t("calm");
    } else if (open === 1) {
      headline = this._t("oneThing");
    } else {
      headline = this._t("nThings", { n: open });
    }
    const recipients = data.delivery?.recipients || [];
    let mode;
    if (!recipients.length) {
      mode = `<button class="pill amber" data-action="go-add-recipient"><ha-icon icon="mdi:bell-off-outline"></ha-icon>${this._e("noRecipientsYet")}<ha-icon icon="mdi:chevron-right"></ha-icon></button>`;
    } else if (data.shadow_mode) {
      mode = `<button class="pill amber" data-action="go-settings"><ha-icon icon="mdi:eye-outline"></ha-icon>${this._e("shadowPill")}<ha-icon icon="mdi:chevron-right"></ha-icon></button>`;
    } else {
      mode = `<span class="pill green"><ha-icon icon="mdi:bell-ring-outline"></ha-icon>${this._e("livePill")} · ${this._e("liveTo", {
        names: recipients.map((r) => r.name).join(", "),
      })}</span>`;
    }
    const enabled = data.detectors.filter((d) => d.enabled).length;
    const stats = [
      `<button class="stat" data-action="tab" data-value="log"><b>${data.log.length}</b> ${this._e("statWeek")}</button>`,
      `<button class="stat ${unrated ? "highlight" : ""}" data-action="tab" data-value="log-unrated"><b>${unrated}</b> ${this._e("statUnrated")}</button>`,
      `<button class="stat" data-action="tab" data-value="detectors"><b>${enabled}/${data.detectors.length}</b> ${this._e("statDetectors")}</button>`,
    ].join("");
    return `
      <section class="hero ${state}">
        <div class="hero-icon"><ha-icon icon="${icon}"></ha-icon></div>
        <div class="hero-text">
          <h1>${escapeHtml(headline)}</h1>
          <p>${this._e(open ? "openSub" : "calmSub")}</p>
          <div class="hero-meta">${mode}</div>
          ${data.shadow_mode ? `<p class="hint">${this._e("shadowHint")}</p>` : ""}
          <div class="stats">${stats}</div>
        </div>
      </section>`;
  }

  _renderList(findings, mode, emptyKey) {
    if (!findings.length) {
      return this._empty(emptyKey);
    }
    return findings.map((f) => this._renderFinding(f, mode)).join("");
  }

  _renderLog(data) {
    const findings = this._onlyUnrated ? data.log.filter((f) => !f.feedback) : data.log;
    const filter = `
      <div class="filters">
        <button class="filter ${this._onlyUnrated ? "on" : ""}" data-action="only-unrated">
          <ha-icon icon="${this._onlyUnrated ? "mdi:checkbox-marked" : "mdi:checkbox-blank-outline"}"></ha-icon>${this._e("onlyUnrated")}</button>
      </div>`;
    if (!findings.length) {
      return filter + this._empty(this._onlyUnrated ? "emptyUnrated" : "emptyLog");
    }
    const groups = [];
    for (const finding of findings) {
      const label = this._dayLabel(finding.detected_at);
      const last = groups[groups.length - 1];
      if (last && last.label === label) {
        last.items.push(finding);
      } else {
        groups.push({ label, items: [finding] });
      }
    }
    return (
      filter +
      groups
        .map(
          (group) => `<h2 class="day">${escapeHtml(group.label)}</h2>
            ${group.items.map((f) => this._renderFinding(f, "log")).join("")}`,
        )
        .join("")
    );
  }

  _empty(key) {
    return `<div class="empty"><img src="${ICON_URL}" alt=""><p>${this._e(key)}</p></div>`;
  }

  _status(f) {
    if (f.closed_at) {
      return `${this._t("endedAfter")} ${this._duration(f.detected_at, f.closed_at)}`;
    }
    if (f.acknowledged_at) {
      return this._t("acknowledged");
    }
    if (f.snoozed_until && new Date(f.snoozed_until) > new Date()) {
      return `${this._t("snoozedUntil")} ${this._clock(f.snoozed_until)}`;
    }
    return `${this._t("since")} ${this._duration(f.detected_at, this._data.now)}`;
  }

  _renderFinding(f, mode) {
    const lang = this._lang;
    const busy = this._busy.has(f.uid) ? "disabled" : "";
    const uid = escapeHtml(f.uid);
    const color = CATEGORY_COLORS[f.category] || "#8b8d98";
    const tierKey = f.severity === "critical" ? "critical" : f.tier || "pull_only";
    const [tierColor, tierIcon] = TIER_STYLE[tierKey] || TIER_STYLE.pull_only;
    const tierLabel = tierKey === "critical" ? this._t("critical") : TIERS[lang][tierKey] || tierKey;
    const score = f.score === null || f.score === undefined ? null : Math.round(f.score * 100);
    const meta = [...(f.areas || []), this._status(f)].filter(Boolean).map(escapeHtml).join(" · ");
    const category = escapeHtml(CATEGORIES[lang][f.category] || f.category);
    const tags = [
      f.shadow ? `<span class="tag">${this._e("shadow")}</span>` : "",
      f.delivered ? `<span class="tag on">${this._e("pushed")}</span>` : "",
      f.in_digest ? `<span class="tag on">${this._e("inDigest")}</span>` : "",
    ].join("");
    const importance =
      score === null
        ? ""
        : `<button class="importance" data-action="explain" data-id="${uid}" aria-expanded="${this._explain.has(f.uid)}">
            <span class="meter" style="--tier:${tierColor}"><span style="width:${score}%"></span></span>
            <span>${this._e("importance")} <b>${score}</b></span>
            <ha-icon icon="${this._explain.has(f.uid) ? "mdi:chevron-up" : "mdi:information-outline"}"></ha-icon>
          </button>`;
    let primary = "";
    if (mode === "open") {
      primary = `
        <button class="btn primary" data-action="acknowledge" data-id="${uid}" ${busy}><ha-icon icon="mdi:check"></ha-icon>${this._e("acknowledge")}</button>
        <button class="btn" data-action="later" data-id="${uid}" ${busy}><ha-icon icon="mdi:clock-outline"></ha-icon>${this._e("later")}</button>`;
    } else if (mode === "hidden") {
      primary = `<button class="btn" data-action="restore" data-id="${uid}" ${busy}><ha-icon icon="mdi:eye-outline"></ha-icon>${this._e("restore")}</button>`;
    }
    const target = (f.entity_ids || [])[0];
    const menuOpen = this._menu === f.uid;
    const asking = this._confirmIgnore === f.uid;
    const more = target
      ? `<div class="more">
          <button class="icon-btn" data-action="menu" data-id="${uid}" title="${this._e("more")}" aria-label="${this._e("more")}" aria-expanded="${menuOpen}">
            <ha-icon icon="mdi:dots-vertical"></ha-icon></button>
          ${
            menuOpen
              ? `<div class="menu" role="menu">${
                  f.detector === "baseline" && mode === "open"
                    ? `<button class="menu-item" data-action="new-normal" data-id="${uid}"><ha-icon icon="mdi:restart"></ha-icon>
                        <span>${this._e("newNormal")}<small>${this._e("newNormalHint")}</small></span></button>`
                    : ""
                }<button class="menu-item ${asking ? "danger" : ""}" data-action="ignore" data-id="${uid}" data-value="${escapeHtml(target)}">
                  <ha-icon icon="mdi:eye-off-outline"></ha-icon>${this._e(asking ? "ignoreConfirm" : "ignore")}</button></div>`
              : ""
          }
        </div>`
      : "";
    return `
      <article class="card finding ${tierKey === "critical" ? "critical" : ""} ${f.closed_at ? "closed" : ""}" style="--cat:${color}">
        <div class="finding-head">
          <div class="cat-icon"><ha-icon icon="${ICONS[f.category] || "mdi:information-outline"}"></ha-icon></div>
          <div class="finding-text">
            <div class="eyebrow"><span class="tier" style="--tier:${tierColor}"><ha-icon icon="${tierIcon}"></ha-icon>${escapeHtml(tierLabel)}</span><span class="category">${category}</span></div>
            <div class="reason">${escapeHtml(this._reason(f))}</div>
            <div class="meta">${meta}${tags ? ` ${tags}` : ""}</div>
            ${this._renderEntities(f.entity_ids)}
          </div>
        </div>
        ${importance}
        ${this._explain.has(f.uid) ? this._renderExplanation(f, tierLabel) : ""}
        <div class="actions">
          <div class="primary-actions">${primary}</div>
          <div class="secondary-actions">
            ${more}
          </div>
        </div>
        ${this._renderRating(f, uid, busy)}
      </article>`;
  }

  _renderRating(f, uid, busy) {
    if (f.feedback) {
      const helpful = f.feedback === "helpful";
      const critical = f.severity === "critical";
      const text = helpful ? "ratedHelpful" : critical ? "ratedAnnoyingCritical" : "ratedAnnoying";
      return `
        <div class="rating done ${f.feedback}">
          <ha-icon icon="${helpful ? "mdi:thumb-up" : "mdi:thumb-down"}"></ha-icon>
          <span>${this._e(text)}</span>
          <button class="link inline" data-action="rate" data-id="${uid}" data-value="${f.feedback}" ${busy}>${this._e("change")}</button>
        </div>`;
    }
    return `
      <div class="rating ask">
        <div class="rating-text"><b>${this._e(f.shadow ? "rateQuestionShadow" : "rateQuestion")}</b>
          <span>${this._e("rateHint")}</span></div>
        <div class="rating-buttons">
          <button class="rate-btn yes" data-action="rate" data-id="${uid}" data-value="helpful" ${busy}><ha-icon icon="mdi:thumb-up-outline"></ha-icon>${this._e("rateYes")}</button>
          <button class="rate-btn no" data-action="rate" data-id="${uid}" data-value="annoying" ${busy}><ha-icon icon="mdi:thumb-down-outline"></ha-icon>${this._e("rateNo")}</button>
        </div>
      </div>`;
  }

  _renderExplanation(f, tierLabel) {
    const e = f.explanation;
    if (!e) {
      return "";
    }
    const lang = this._lang;
    const fmt = (value) => Number(value).toLocaleString(this._locale(), { maximumFractionDigits: 2 });
    const rows = [
      ["partUrgency", "urgency"],
      ["partImportance", "importance"],
      ["partCategory", "category"],
      ["partActionable", "actionable"],
    ]
      .map(([label, key]) => {
        const value = e.parts[key];
        const max = e.max[key] || 1;
        return `<div class="part"><span>${this._e(label)}</span>
          <span class="part-bar"><span style="width:${Math.round((value / max) * 100)}%"></span></span>
          <span class="part-value">${fmt(value)} / ${fmt(max)}</span></div>`;
      })
      .join("");
    const factors = [];
    if (e.repeats > 0) {
      factors.push(`<div class="factor"><span>${this._e("repeats", { n: e.repeats })}</span><b>× ${fmt(e.novelty)}</b></div>`);
    }
    if (e.feedback !== 1) {
      factors.push(`<div class="factor"><span>${this._e("ratings")}</span><b>× ${fmt(e.feedback)}</b></div>`);
    }
    const expected = e.base * e.novelty * e.feedback;
    if (!e.critical_floor && e.score !== null && Math.abs(expected - e.score) > 2 && expected > 0) {
      // Findings from before 0.7 did not store their factors.
      factors.push(`<div class="factor"><span>${this._e("otherFactors")}</span><b>× ${fmt(e.score / expected)}</b></div>`);
    }
    if (e.critical_floor) {
      factors.push(`<div class="factor"><span>${this._e("criticalFloor", { n: e.critical_floor })}</span><b>≥ ${e.critical_floor}</b></div>`);
    }
    const thresholds = this._data?.thresholds || { immediate: 75, next_moment: 55, digest: 35 };
    return `
      <div class="explain">
        <div class="explain-title">${this._e("whyTitle")}</div>
        ${rows}
        <div class="factor sum"><span>${this._e("baseSum")}</span><b>${fmt(e.base)}</b></div>
        ${factors.join("")}
        <div class="factor result"><span>${this._e("result")}</span><b>${e.score ?? "–"} → ${escapeHtml(tierLabel)}</b></div>
        <p class="explain-note">${this._e("thresholdsText", thresholds)}</p>
        <a class="link small" href="${lang === "de" ? DOCS_SCORING_DE : DOCS_SCORING_EN}" target="_blank" rel="noreferrer">
          <ha-icon icon="mdi:help-circle-outline"></ha-icon>${this._e("howScored")}</a>
      </div>`;
  }

  _renderDetectors(data) {
    const lang = this._lang;
    const rows = data.detectors
      .map((d) => {
        const [name, description] = DETECTORS[lang][d.id] || [d.id, ""];
        const stats = d.stats || {};
        const rated = (stats.helpful || 0) + (stats.annoying || 0);
        const share = rated ? Math.round((stats.helpful / rated) * 100) : 0;
        const counts = [
          this._t("findingsN", { n: stats.total || 0 }),
          stats.helpful ? this._t("helpfulN", { n: stats.helpful }) : null,
          stats.annoying ? this._t("annoyingN", { n: stats.annoying }) : null,
        ]
          .filter(Boolean)
          .map(escapeHtml)
          .join(" · ");
        return `
          <div class="detector ${d.enabled ? "" : "off"}">
            <div class="det-icon"><ha-icon icon="${DETECTOR_ICONS[d.id] || "mdi:radar"}"></ha-icon></div>
            <div class="det-text">
              <div class="det-name">${escapeHtml(name)}<span class="state ${d.enabled ? "on" : ""}">${this._e(d.enabled ? "enabled" : "disabled")}</span></div>
              <div class="meta">${escapeHtml(description)}</div>
              <div class="meta">${counts}</div>
              ${d.id === "baseline" && d.enabled ? this._renderBaseline(data.baseline) : ""}
              ${rated ? `<div class="ratio"><span style="width:${share}%"></span></div>` : ""}
            </div>
          </div>`;
      })
      .join("");
    return `
      ${this._renderDelivery(data)}
      ${this._renderCoverage(data.coverage)}
      ${this._renderDevices()}
      <div class="card list">
        <div class="card-title list-title"><ha-icon icon="mdi:radar"></ha-icon>${this._e("detectorsTitle")}</div>
        ${rows}</div>
      <button class="link" data-action="options"><ha-icon icon="mdi:cog-outline"></ha-icon>${this._e("editDetectors")}</button>`;
  }

  _renderCoverage(cov) {
    if (!cov) {
      return "";
    }
    const keys = ["alarms", "motion", "openings", "batteries", "availability", "consumption", "climate", "thermostats", "appliances", "cooling", "daily_runs"];
    const tiles = keys
      .filter((key) => cov[key])
      .map(
        (key) => `<div class="cov-tile"><ha-icon icon="${COVERAGE_ICONS[key]}"></ha-icon>
          <b>${cov[key]}</b><span>${this._e(`cov_${key}`)}</span></div>`,
      )
      .join("");
    const extra = [];
    const noArea = (cov.thermostats || 0) - (cov.thermostats_with_area || 0);
    if (cov.weather_sensitive?.length) {
      extra.push(`<div class="cov-row"><ha-icon icon="mdi:weather-snowy-rainy"></ha-icon><span>${this._e("weatherSensitive")}: ${escapeHtml(cov.weather_sensitive.join(", "))}</span></div>`);
    }
    if (noArea > 0) {
      extra.push(`<div class="cov-row warn"><ha-icon icon="mdi:map-marker-question-outline"></ha-icon><span>${this._e("thermostatsNoArea", { n: noArea })}</span></div>`);
    }
    if (cov.ignored?.length) {
      const names = cov.ignored
        .map(
          (id) => `<span class="ignored"><button class="link inline plain" data-action="open-entity" data-value="${escapeHtml(id)}">${escapeHtml(this._entityName(id))}</button>
            <button class="link inline" data-action="unignore" data-value="${escapeHtml(id)}">${this._e("watchAgain")}</button></span>`,
        )
        .join("");
      extra.push(`<div class="cov-row"><ha-icon icon="mdi:eye-off-outline"></ha-icon><span>${this._e("ignoredTitle")}: ${names}</span></div>`);
    }
    return `
      <div class="card coverage">
        <div class="card-title"><ha-icon icon="mdi:radar"></ha-icon>${this._e("coverageTitle")}</div>
        <p class="meta">${this._e("coverageText")}</p>
        <div class="cov-grid">${tiles}</div>
        ${this._renderOutdoor(cov)}
        ${extra.join("")}
      </div>`;
  }

  _renderOutdoor(cov) {
    const candidates = cov.outdoor_candidates || [];
    const options = [`<option value="">${this._e("chooseOther")}</option>`]
      .concat(
        candidates
          .filter((c) => c.entity_id !== cov.outdoor_entity)
          .map((c) => `<option value="${escapeHtml(c.entity_id)}">${escapeHtml(c.name)}</option>`),
      )
      .concat(cov.outdoor_confirmed ? [`<option value="-">${this._e("noOutdoor")}</option>`] : [])
      .join("");
    const select = candidates.length ? `<select class="pick" data-change="outdoor">${options}</select>` : "";
    let body;
    if (!cov.outdoor_entity) {
      body = `<span class="meta">${this._e("outdoorMissing")}</span>`;
    } else if (cov.outdoor_confirmed) {
      body = `<b>${escapeHtml(cov.outdoor || cov.outdoor_entity)}</b><span class="tag on">${this._e("outdoorConfirmed")}</span>`;
    } else {
      body = `<span class="tag amber">${this._e("outdoorSuggested")}</span><b>${escapeHtml(cov.outdoor || cov.outdoor_entity)}</b>
        <button class="btn primary small" data-action="confirm-outdoor" data-value="${escapeHtml(cov.outdoor_entity)}"><ha-icon icon="mdi:check"></ha-icon>${this._e("confirm")}</button>`;
    }
    return `
      <div class="outdoor">
        <div class="outdoor-title"><ha-icon icon="mdi:thermometer-lines"></ha-icon>${this._e("outdoorTitle")}</div>
        <div class="outdoor-body">${body}${select}</div>
      </div>`;
  }

  _renderBaseline(baseline) {
    if (!baseline) {
      return "";
    }
    if (!baseline.available) {
      return `<div class="meta">${this._e("baselineNoRecorder")}</div>`;
    }
    return `<div class="meta">${[
      this._t("baselineWatched", { n: baseline.watched }),
      this._t("baselineReady", { n: baseline.ready }),
      baseline.learning ? this._t("baselineLearning", { n: baseline.learning }) : null,
      baseline.relearning?.length
        ? this._t("relearning", {
            names: baseline.relearning.map((id) => this._hass?.states?.[id]?.attributes?.friendly_name || id).join(", "),
          })
        : null,
    ]
      .filter(Boolean)
      .map(escapeHtml)
      .join(" · ")}</div>`;
  }

  _renderDelivery(data) {
    const delivery = data.delivery;
    if (!delivery) {
      return "";
    }
    const editable = Boolean(this._setup?.targets);
    const people = delivery.recipients.length
      ? delivery.recipients
          .map((r) =>
            this._form && this._form.id === r.id
              ? this._renderRecipientForm()
              : `<div class="person"><div class="avatar">${escapeHtml((r.name || "?").slice(0, 1).toUpperCase())}</div>
              <div class="person-text"><div><b>${escapeHtml(r.name)}</b>${r.admin ? `<span class="tag on">${this._e("admin")}</span>` : ""}</div>
              <div class="meta">${escapeHtml(r.admin ? "" : r.categories.map((c) => CATEGORIES[this._lang][c] || c).join(", "))}</div></div>
              <span class="meta">${this._e("sentToday", { n: r.sent_today })}</span>
              ${editable ? `<button class="icon-btn" data-action="edit-recipient" data-id="${escapeHtml(r.id)}" title="${this._e("edit")}" aria-label="${this._e("edit")}"><ha-icon icon="mdi:pencil-outline"></ha-icon></button>` : ""}</div>`,
          )
          .join("")
      : `<p class="meta">${this._e("noRecipients")}</p>`;
    const adding = this._form && !this._form.id;
    const addButton = editable && !adding
      ? `<button class="btn" data-action="add-recipient"><ha-icon icon="mdi:account-plus-outline"></ha-icon>${this._e("addRecipient")}</button>`
      : "";
    const facts = [
      ["mdi:weather-night", this._t("quietHours"), `${delivery.quiet_start}–${delivery.quiet_end}`],
      ["mdi:email-outline", this._t("digestAt"), delivery.digest_time],
      ["mdi:bell-cog-outline", this._t("budget"), String(delivery.daily_budget)],
    ];
    if (delivery.last_digest) {
      facts.push(["mdi:history", this._t("lastDigest"), this._time(delivery.last_digest)]);
    }
    const canSend = !delivery.shadow_mode && delivery.recipients.length;
    return `
      <div class="card delivery">
        <div class="card-title"><ha-icon icon="mdi:bell-ring-outline"></ha-icon>${this._e("delivery")}</div>
        <p class="meta">${this._e("deliveryText")}</p>
        <div class="live-row">
          <div class="live-text"><b>${this._e("realPushes")}</b>
            <span class="meta ${!delivery.shadow_mode && !delivery.recipients.length ? "warn" : ""}">${this._e(
              delivery.shadow_mode ? "realPushesOff" : delivery.recipients.length ? "realPushesOn" : "realPushesNoRecipient",
            )}</span></div>
          <button class="switch ${delivery.shadow_mode ? "" : "on"}" role="switch" aria-checked="${!delivery.shadow_mode}"
            aria-label="${this._e("realPushes")}" data-action="toggle-live"><span></span></button>
        </div>
        ${people}
        ${adding ? this._renderRecipientForm() : ""}
        ${addButton ? `<div class="card-actions">${addButton}</div>` : ""}
        <div class="facts">${facts
          .map(([icon, label, value]) => `<div class="fact"><ha-icon icon="${icon}"></ha-icon><span>${escapeHtml(label)}</span><b>${escapeHtml(value)}</b></div>`)
          .join("")}</div>
        <div class="card-actions">
        ${canSend ? `<button class="btn" data-action="send-digest"><ha-icon icon="mdi:email-fast-outline"></ha-icon>${this._e("sendDigest")}</button>` : ""}</div>
      </div>`;
  }

  _renderRecipientForm() {
    const setup = this._setup;
    const current = (this._form.id && setup.recipients.find((r) => r.id === this._form.id)) || {
      name: "",
      target: "",
      admin: setup.recipients.length === 0,
      categories: [],
      person: null,
    };
    const groups = [
      ["app", "targetApp"],
      ["entity", "targetEntity"],
      ["service", "targetService"],
    ]
      .map(([kind, key]) => {
        const items = setup.targets.filter((t) => t.kind === kind);
        return items.length
          ? `<optgroup label="${this._e(key)}">${items
              .map((t) => `<option value="${escapeHtml(t.value)}" ${t.value === current.target ? "selected" : ""}>${escapeHtml(t.name)}</option>`)
              .join("")}</optgroup>`
          : "";
      })
      .join("");
    const known = setup.targets.some((t) => t.value === current.target);
    const orphan = current.target && !known ? `<option value="${escapeHtml(current.target)}" selected>${escapeHtml(current.target)}</option>` : "";
    const persons = [`<option value="">${this._e("nobody")}</option>`]
      .concat(
        setup.persons.map(
          (p) => `<option value="${escapeHtml(p.entity_id)}" ${p.entity_id === current.person ? "selected" : ""}>${escapeHtml(p.name)}</option>`,
        ),
      )
      .join("");
    const categories = setup.categories
      .map(
        (c) => `<label class="check"><input type="checkbox" name="r-category" value="${escapeHtml(c)}" ${current.categories.includes(c) ? "checked" : ""}>
          ${escapeHtml(CATEGORIES[this._lang][c] || c)}</label>`,
      )
      .join("");
    const id = this._form.id ? escapeHtml(this._form.id) : "";
    const removing = this._form.id && this._confirmRemove === this._form.id;
    return `
      <div class="form">
        <div class="form-title">${this._e(this._form.id ? "editRecipient" : "addRecipient")}</div>
        ${setup.targets.length || orphan ? "" : `<p class="meta warn">${this._e("noTargets")}</p>`}
        <label class="field"><span>${this._e("recipientName")}</span>
          <input name="r-name" maxlength="64" value="${escapeHtml(current.name)}"></label>
        <label class="field"><span>${this._e("recipientTarget")}</span>
          <select name="r-target">${orphan}${groups}</select></label>
        <label class="field"><span>${this._e("recipientPerson")}</span>
          <select name="r-person">${persons}</select><small>${this._e("recipientPersonHint")}</small></label>
        <label class="check"><input type="checkbox" name="r-admin" ${current.admin ? "checked" : ""}>${this._e("recipientAdmin")}</label>
        <div class="field"><span>${this._e("recipientCategories")}</span><div class="checks">${categories}</div></div>
        <div class="card-actions">
          <button class="btn primary" data-action="save-recipient"><ha-icon icon="mdi:check"></ha-icon>${this._e("save")}</button>
          <button class="btn" data-action="cancel-recipient">${this._e("cancel")}</button>
          ${
            this._form.id
              ? `<button class="btn ${removing ? "danger" : ""}" data-action="remove-recipient" data-id="${id}"><ha-icon icon="mdi:delete-outline"></ha-icon>${this._e(removing ? "removeConfirm" : "remove")}</button>`
              : ""
          }
        </div>
      </div>`;
  }

  _renderDevices() {
    const devices = this._setup?.devices;
    if (!devices) {
      return "";
    }
    const lists = ["daily_run_entities", "appliance_entities", "cooling_entities", "baseline_entities"]
      .filter((key) => devices[key])
      .map((key) => {
        const list = devices[key];
        const chips = list.selected
          .map(
            (e) => `<span class="chip"><button class="chip-name" data-action="open-entity" data-value="${escapeHtml(e.entity_id)}" title="${this._e("openEntity")}">${escapeHtml(e.name)}</button><button class="chip-x" data-action="list-remove" data-key="${key}" data-value="${escapeHtml(e.entity_id)}"
              aria-label="${this._e("remove")}"><ha-icon icon="mdi:close"></ha-icon></button></span>`,
          )
          .join("");
        const options = [`<option value="">${this._e("addDevice")}</option>`]
          .concat(
            list.candidates.map(
              (e) => `<option value="${escapeHtml(e.entity_id)}">${e.suggested ? "★ " : ""}${escapeHtml(e.name)}${e.suggested ? ` (${this._e("suggested")})` : ""}</option>`,
            ),
          )
          .join("");
        const auto = list.auto?.length ? `<div class="meta">${this._e("alreadyFound", { names: list.auto.join(", ") })}</div>` : "";
        return `
          <div class="device-list">
            <div class="det-name">${this._e(`list_${key}`)}</div>
            <div class="meta">${this._e(`list_${key}_hint`)}</div>
            ${auto}
            <div class="chips">${chips}
              ${list.candidates.length ? `<select class="pick" data-change="list-add" data-key="${key}">${options}</select>` : ""}</div>
          </div>`;
      })
      .join("");
    return `
      <div class="card devices">
        <div class="card-title"><ha-icon icon="mdi:tune-variant"></ha-icon>${this._e("devicesTitle")}</div>
        <p class="meta">${this._e("devicesText")}</p>
        ${lists}
      </div>`;
  }

  _renderFooter(data) {
    const parts = [];
    if (data.last_run) {
      parts.push(`${this._t("lastRun")}: ${this._time(data.last_run)}`);
    }
    if (!data.weather_entity) {
      parts.push(this._t("noWeather"));
    } else if (data.rain_expected_in_minutes !== null && data.rain_expected_in_minutes !== undefined) {
      parts.push(`${this._t("rainIn")} ${data.rain_expected_in_minutes} ${this._t("min")}`);
    } else {
      parts.push(this._t("noRain"));
    }
    return `<footer>${parts.map(escapeHtml).join(" · ")}</footer>`;
  }
}

const STYLES = `
  :host {
    display: block;
    min-height: 100vh;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--paper-font-body1_-_font-family, inherit);
    --radius: var(--ha-card-border-radius, 16px);
    --surface: var(--card-background-color, #fff);
    --muted: var(--secondary-text-color);
    --line: var(--divider-color, rgba(0, 0, 0, 0.12));
    --accent: var(--primary-color);
  }
  * { box-sizing: border-box; }
  ha-icon { --mdc-icon-size: 20px; flex: none; }
  button { font: inherit; color: inherit; }
  .toolbar {
    position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px;
    height: var(--header-height, 56px); padding: 0 12px;
    background: var(--app-header-background-color, var(--primary-color));
    color: var(--app-header-text-color, #fff);
    border-bottom: var(--app-header-border-bottom, none);
  }
  .logo { width: 30px; height: 30px; border-radius: 8px; }
  .main-title { flex: 1; font-size: 20px; font-weight: 400; display: flex; align-items: baseline; gap: 10px; }
  .subtitle { font-size: 13px; opacity: 0.75; }
  .icon-button { background: none; border: 0; cursor: pointer; padding: 8px; border-radius: 50%; color: inherit; }
  .icon-button:hover { background: rgba(255, 255, 255, 0.12); }
  .content { max-width: 880px; margin: 0 auto; padding: 20px 16px 40px; }

  .hero {
    display: flex; gap: 18px; padding: 24px; border-radius: calc(var(--radius) + 4px); margin-bottom: 20px;
    background: var(--surface); box-shadow: var(--ha-card-box-shadow, none); border: 1px solid var(--line);
    position: relative; overflow: hidden;
  }
  .hero::before {
    content: ""; position: absolute; inset: 0; opacity: 0.12; pointer-events: none;
    background: radial-gradient(120% 140% at 0% 0%, var(--hero) 0%, transparent 60%);
  }
  .hero.calm { --hero: #12a594; }
  .hero.attention { --hero: #f5a524; }
  .hero.alert { --hero: #e5484d; border-color: color-mix(in srgb, #e5484d 50%, transparent); }
  .hero-icon {
    width: 56px; height: 56px; border-radius: 18px; display: grid; place-items: center; flex: none;
    background: color-mix(in srgb, var(--hero) 18%, transparent); color: var(--hero);
  }
  .hero-icon ha-icon { --mdc-icon-size: 30px; }
  .hero-text { position: relative; flex: 1; min-width: 0; }
  .hero h1 { font-size: 24px; line-height: 1.25; font-weight: 600; margin: 2px 0 6px; letter-spacing: -0.01em; }
  .hero p { margin: 0 0 12px; color: var(--muted); line-height: 1.45; }
  .hero .hint { font-size: 13px; margin-top: 10px; }
  .hero-meta { display: flex; flex-wrap: wrap; gap: 8px; }
  .pill {
    display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px; font-size: 13px;
    border: 0; line-height: 1.2; text-align: left; font-family: inherit;
  }
  .pill ha-icon { --mdc-icon-size: 16px; flex: none; }
  button.pill { cursor: pointer; }
  .pill.amber { background: color-mix(in srgb, #f5a524 18%, transparent); color: color-mix(in srgb, #f5a524 70%, var(--primary-text-color)); }
  .pill.green { background: color-mix(in srgb, #46a758 18%, transparent); color: color-mix(in srgb, #46a758 70%, var(--primary-text-color)); }
  button.pill { cursor: pointer; }
  .stats { display: flex; flex-wrap: wrap; gap: 6px 18px; margin-top: 14px; }
  .stat { background: none; border: 0; padding: 0; cursor: pointer; color: var(--muted); font-size: 14px; }
  .stat b { color: var(--primary-text-color); font-size: 16px; margin-right: 2px; }
  .stat.highlight b { color: var(--accent); }
  .stat:hover { color: var(--primary-text-color); }

  .tabs {
    display: flex; gap: 4px; padding: 4px; margin-bottom: 16px; border-radius: 14px;
    background: color-mix(in srgb, var(--primary-text-color) 6%, transparent); overflow-x: auto;
  }
  .tab {
    flex: 1; white-space: nowrap; border: 0; background: none; cursor: pointer; padding: 9px 12px; border-radius: 10px;
    color: var(--muted); font-weight: 500; display: inline-flex; justify-content: center; align-items: center; gap: 6px;
  }
  .tab.active { background: var(--surface); color: var(--primary-text-color); box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12); }
  .count {
    min-width: 20px; padding: 1px 6px; border-radius: 999px; font-size: 12px;
    background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent);
  }

  .card {
    background: var(--surface); border-radius: var(--radius); border: 1px solid var(--line);
    box-shadow: var(--ha-card-box-shadow, none); padding: 16px; margin-bottom: 12px;
  }
  .card-title { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 16px; margin-bottom: 4px; }
  .meta { color: var(--muted); font-size: 13px; line-height: 1.5; }

  .finding { position: relative; padding: 16px 16px 10px 20px; overflow: visible; }
  .finding::before {
    content: ""; position: absolute; left: 0; top: 14px; bottom: 14px; width: 4px; border-radius: 0 4px 4px 0;
    background: var(--cat);
  }
  .finding.critical { border-color: color-mix(in srgb, #e5484d 55%, transparent); }
  .finding.closed { opacity: 0.8; }
  .finding-head { display: flex; gap: 12px; align-items: flex-start; }
  .cat-icon {
    width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center; flex: none;
    background: color-mix(in srgb, var(--cat) 16%, transparent); color: var(--cat);
  }
  .finding-text { flex: 1; min-width: 0; }
  .reason { font-size: 16px; font-weight: 500; line-height: 1.35; margin-bottom: 4px; overflow-wrap: anywhere; }
  .eyebrow { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 6px; }
  .category { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; font-weight: 600; }
  .tier {
    display: inline-flex; align-items: center; gap: 4px; white-space: nowrap; font-size: 12px; font-weight: 500;
    padding: 4px 9px; border-radius: 999px; color: var(--tier);
    background: color-mix(in srgb, var(--tier) 14%, transparent);
  }
  .tier ha-icon { --mdc-icon-size: 15px; }
  .tag {
    display: inline-block; font-size: 11px; padding: 1px 7px; border-radius: 999px; margin-left: 4px; vertical-align: 1px;
    background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); color: var(--muted);
  }
  .tag.on { background: color-mix(in srgb, #46a758 16%, transparent); color: color-mix(in srgb, #46a758 75%, var(--primary-text-color)); }
  .tag.amber { background: color-mix(in srgb, #f5a524 18%, transparent); color: color-mix(in srgb, #f5a524 70%, var(--primary-text-color)); margin: 0 6px 0 0; }

  .importance {
    display: flex; align-items: center; gap: 10px; margin: 12px 0 2px 52px; padding: 4px 0; background: none; border: 0;
    cursor: pointer; color: var(--muted); font-size: 13px;
  }
  .importance b { color: var(--primary-text-color); }
  .importance ha-icon { --mdc-icon-size: 16px; opacity: 0.7; }
  .meter { width: 72px; height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--primary-text-color) 10%, transparent); overflow: hidden; }
  .meter span { display: block; height: 100%; border-radius: 3px; background: var(--tier); }

  .explain {
    margin: 8px 0 4px 52px; padding: 12px 14px; border-radius: 12px;
    background: color-mix(in srgb, var(--primary-text-color) 4%, transparent); font-size: 13px;
  }
  .explain-title { font-weight: 600; margin-bottom: 8px; }
  .part { display: grid; grid-template-columns: minmax(110px, 1fr) 2fr auto; gap: 10px; align-items: center; padding: 3px 0; }
  .part-bar { height: 6px; border-radius: 3px; background: color-mix(in srgb, var(--primary-text-color) 10%, transparent); overflow: hidden; }
  .part-bar span { display: block; height: 100%; background: var(--accent); border-radius: 3px; }
  .part-value { color: var(--muted); font-variant-numeric: tabular-nums; }
  .factor { display: flex; justify-content: space-between; gap: 12px; padding: 4px 0; }
  .factor.sum { border-top: 1px solid var(--line); margin-top: 6px; padding-top: 8px; }
  .factor.result { border-top: 1px solid var(--line); margin-top: 4px; padding-top: 8px; font-size: 14px; }
  .explain-note { color: var(--muted); margin: 8px 0 0; line-height: 1.45; }

  .actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 10px; padding-left: 52px; flex-wrap: wrap; }
  .primary-actions, .secondary-actions { display: flex; gap: 6px; align-items: center; }
  .btn {
    display: inline-flex; align-items: center; gap: 6px; padding: 7px 14px; border-radius: 999px; cursor: pointer;
    border: 1px solid var(--line); background: var(--surface); font-weight: 500; font-size: 14px;
  }
  .btn ha-icon { --mdc-icon-size: 18px; }
  .btn:hover { background: color-mix(in srgb, var(--primary-text-color) 6%, var(--surface)); }
  .btn.primary { background: var(--accent); border-color: var(--accent); color: var(--text-primary-color, #fff); }
  .btn.primary:hover { filter: brightness(1.08); }
  .btn.small { padding: 4px 10px; font-size: 13px; margin-left: 8px; }
  .btn[disabled], .icon-btn[disabled] { opacity: 0.5; cursor: progress; }
  .icon-btn {
    width: 36px; height: 36px; border-radius: 50%; border: 0; background: none; cursor: pointer; color: var(--muted);
    display: grid; place-items: center;
  }
  .icon-btn:hover { background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); color: var(--primary-text-color); }
  .rating {
    margin: 12px 0 0 52px; padding: 10px 12px; border-radius: 12px; font-size: 13px;
    background: color-mix(in srgb, var(--accent) 8%, transparent);
  }
  .rating.ask { display: grid; gap: 10px; border: 1px dashed color-mix(in srgb, var(--accent) 45%, transparent); }
  .rating-text { display: grid; gap: 2px; }
  .rating-text b { font-size: 14px; font-weight: 600; }
  .rating-text span { color: var(--muted); }
  .rating-buttons { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .rate-btn {
    display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 9px 10px; border-radius: 999px;
    font: inherit; font-size: 14px; font-weight: 500; cursor: pointer; background: var(--surface);
  }
  .rate-btn ha-icon { --mdc-icon-size: 18px; }
  .rate-btn.yes { color: #2f8a46; border: 1px solid color-mix(in srgb, #46a758 55%, transparent); }
  .rate-btn.no { color: #d13438; border: 1px solid color-mix(in srgb, #e5484d 55%, transparent); }
  .rate-btn.yes:hover { background: color-mix(in srgb, #46a758 12%, var(--surface)); }
  .rate-btn.no:hover { background: color-mix(in srgb, #e5484d 12%, var(--surface)); }
  .rating.done { display: flex; align-items: center; gap: 8px; color: var(--muted); }
  .rating.done span { flex: 1; }
  .rating.done ha-icon { --mdc-icon-size: 18px; flex: none; }
  .rating.done.helpful { background: color-mix(in srgb, #46a758 10%, transparent); }
  .rating.done.helpful ha-icon { color: #46a758; }
  .rating.done.annoying { background: color-mix(in srgb, #e5484d 9%, transparent); }
  .rating.done.annoying ha-icon { color: #e5484d; }
  .icon-btn.rated.helpful { color: #46a758; background: color-mix(in srgb, #46a758 14%, transparent); }
  .icon-btn.rated.annoying { color: #e5484d; background: color-mix(in srgb, #e5484d 14%, transparent); }
  .more { position: relative; }
  .menu {
    position: absolute; right: 0; bottom: 42px; z-index: 3; min-width: 240px; padding: 6px; border-radius: 12px;
    background: var(--surface); border: 1px solid var(--line); box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
  }
  .menu-item {
    display: flex; align-items: center; gap: 10px; width: 100%; padding: 10px 12px; border: 0; background: none;
    border-radius: 8px; cursor: pointer; text-align: left;
  }
  .menu-item:hover { background: color-mix(in srgb, var(--primary-text-color) 6%, transparent); }
  .menu-item.danger { color: #e5484d; font-weight: 500; }
  .menu-item span { display: grid; gap: 2px; text-align: left; }
  .menu-item small { color: var(--muted); font-size: 12px; white-space: normal; }

  .filters { display: flex; gap: 8px; margin-bottom: 8px; }
  .filter {
    display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); background: var(--surface);
    border-radius: 999px; padding: 6px 12px; cursor: pointer; font-size: 14px;
  }
  .filter.on { border-color: var(--accent); color: var(--accent); }
  .day { font-size: 13px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); font-weight: 600; margin: 20px 4px 8px; }

  .empty { text-align: center; padding: 48px 16px; color: var(--muted); }
  .empty img { width: 64px; height: 64px; opacity: 0.35; filter: grayscale(0.3); border-radius: 16px; }
  .empty p { margin: 14px 0 0; font-size: 15px; }
  .loading { display: grid; place-items: center; padding: 80px 0; }
  .loading img { width: 56px; height: 56px; border-radius: 14px; opacity: 0.5; animation: pulse 1.2s ease-in-out infinite; }
  @keyframes pulse { 50% { opacity: 0.2; } }

  .coverage .card-title ha-icon, .delivery .card-title ha-icon { color: var(--accent); }
  .coverage p.meta { margin: 0 0 14px; }
  .cov-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
  .cov-tile {
    display: grid; grid-template-columns: auto 1fr; grid-template-rows: auto auto; column-gap: 10px; align-items: center;
    padding: 10px 12px; border-radius: 12px; background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
  }
  .cov-tile ha-icon { grid-row: span 2; color: var(--accent); }
  .cov-tile b { font-size: 18px; line-height: 1.1; }
  .cov-tile span { font-size: 12px; color: var(--muted); line-height: 1.3; }
  .outdoor { margin-top: 14px; padding: 12px; border-radius: 12px; border: 1px dashed var(--line); }
  .outdoor-title { display: flex; align-items: center; gap: 8px; font-weight: 600; font-size: 14px; margin-bottom: 8px; }
  .outdoor-body { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
  .outdoor-body b { margin-right: 4px; }
  .cov-row { display: flex; gap: 8px; align-items: flex-start; margin-top: 10px; font-size: 13px; color: var(--muted); line-height: 1.5; }
  .cov-row.warn { color: color-mix(in srgb, #f5a524 75%, var(--primary-text-color)); }
  .ignored { display: inline-flex; gap: 4px; align-items: baseline; margin-right: 10px; color: var(--primary-text-color); }
  .pick {
    font: inherit; font-size: 13px; padding: 6px 10px; border-radius: 999px; border: 1px solid var(--line);
    background: var(--surface); color: var(--primary-text-color); cursor: pointer;
  }

  .list { padding: 4px 16px; }
  .detector { display: flex; gap: 12px; padding: 14px 0; border-bottom: 1px solid var(--line); }
  .detector:last-child { border-bottom: 0; }
  .detector.off { opacity: 0.55; }
  .det-icon {
    width: 36px; height: 36px; border-radius: 10px; display: grid; place-items: center; flex: none;
    background: color-mix(in srgb, var(--accent) 12%, transparent); color: var(--accent);
  }
  .det-text { flex: 1; min-width: 0; }
  .det-name { font-weight: 500; display: flex; align-items: center; gap: 8px; margin-bottom: 2px; }
  .state { font-size: 11px; padding: 1px 7px; border-radius: 999px; background: color-mix(in srgb, var(--primary-text-color) 8%, transparent); color: var(--muted); font-weight: 500; }
  .state.on { background: color-mix(in srgb, #46a758 16%, transparent); color: color-mix(in srgb, #46a758 75%, var(--primary-text-color)); }
  .ratio { height: 4px; border-radius: 2px; margin-top: 8px; background: color-mix(in srgb, #e5484d 40%, transparent); overflow: hidden; }
  .ratio span { display: block; height: 100%; background: #46a758; }

  .person { display: flex; align-items: center; gap: 12px; padding: 10px 0; border-bottom: 1px solid var(--line); }
  .avatar {
    width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center; font-weight: 600; flex: none;
    background: color-mix(in srgb, var(--accent) 16%, transparent); color: var(--accent);
  }
  .person-text { flex: 1; min-width: 0; }
  .facts { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 8px; margin: 12px 0; }
  .live-row {
    display: flex; align-items: center; gap: 12px; padding: 12px 14px; margin: 10px 0 4px; border-radius: 12px;
    background: color-mix(in srgb, var(--accent) 8%, transparent);
  }
  .live-text { flex: 1; display: grid; gap: 2px; }
  .live-text b { font-weight: 600; }
  .switch {
    flex: none; width: 46px; height: 28px; border-radius: 999px; border: 0; padding: 3px; cursor: pointer;
    background: color-mix(in srgb, var(--primary-text-color) 22%, transparent); transition: background 0.15s;
  }
  .switch span { display: block; width: 22px; height: 22px; border-radius: 50%; background: #fff; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.3); transition: transform 0.15s; }
  .switch.on { background: #46a758; }
  .switch.on span { transform: translateX(18px); }
  .list-title { padding-top: 12px; }
  .card-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .btn.danger { color: #e5484d; border-color: color-mix(in srgb, #e5484d 50%, transparent); }
  .form { border: 1px solid var(--line); border-radius: 14px; padding: 14px; margin: 10px 0; display: grid; gap: 12px; }
  .form-title { font-weight: 600; }
  .field { display: grid; gap: 4px; font-size: 13px; color: var(--muted); }
  .field small { font-size: 12px; }
  .field input, .field select {
    font: inherit; font-size: 15px; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--line);
    background: var(--surface); color: var(--primary-text-color); width: 100%; box-sizing: border-box;
  }
  .check { display: inline-flex; align-items: center; gap: 8px; font-size: 14px; color: var(--primary-text-color); }
  .check input { width: 18px; height: 18px; accent-color: var(--accent); }
  .checks { display: flex; flex-wrap: wrap; gap: 6px 16px; }
  .meta.warn { color: color-mix(in srgb, #f5a524 75%, var(--primary-text-color)); }
  .device-list { padding: 12px 0; border-bottom: 1px solid var(--line); }
  .device-list:last-child { border-bottom: 0; padding-bottom: 0; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; align-items: center; }
  .chip {
    display: inline-flex; align-items: center; gap: 2px; padding: 4px 4px 4px 12px; border-radius: 999px; font-size: 13px;
    background: color-mix(in srgb, var(--accent) 12%, transparent); color: var(--primary-text-color);
  }
  .chip-name { background: none; border: 0; padding: 0; font: inherit; color: inherit; cursor: pointer; }
  .chip-name:hover { text-decoration: underline; }
  .entities { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .entity {
    display: inline-flex; align-items: center; gap: 6px; max-width: 100%; padding: 5px 6px 5px 10px; border-radius: 999px;
    border: 1px solid var(--line); background: var(--surface); color: var(--primary-text-color); font: inherit; font-size: 13px; cursor: pointer;
  }
  .entity span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .entity ha-icon { --mdc-icon-size: 16px; color: var(--accent); flex: none; }
  .entity ha-icon.chev { color: var(--muted); }
  .entity:hover { border-color: var(--accent); }
  .link.small { font-size: 13px; padding: 4px 0; margin: 4px 0 0; text-decoration: none; }
  .link.plain { color: var(--primary-text-color); padding: 0; margin: 0; }
  .chip-x { background: none; border: 0; padding: 2px; cursor: pointer; color: var(--muted); display: grid; place-items: center; border-radius: 50%; }
  .chip-x ha-icon { --mdc-icon-size: 16px; }
  .chip-x:hover { background: color-mix(in srgb, var(--primary-text-color) 10%, transparent); }
  .fact { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--muted); }
  .fact b { color: var(--primary-text-color); margin-left: auto; font-weight: 500; }

  .link {
    display: inline-flex; align-items: center; gap: 6px; background: none; border: 0; cursor: pointer;
    color: var(--accent); padding: 8px 4px; margin-bottom: 12px; font-size: 14px;
  }
  .link.inline { padding: 0; margin: 0; font-size: 13px; }
  .banner { display: flex; gap: 10px; align-items: center; padding: 12px 14px; border-radius: 12px; margin-bottom: 14px; font-size: 14px; }
  .banner.error { background: color-mix(in srgb, #e5484d 14%, transparent); }
  .banner.ok { background: color-mix(in srgb, #46a758 14%, transparent); }
  footer { text-align: center; color: var(--muted); font-size: 12px; margin-top: 24px; }

  @media (max-width: 600px) {
    .content { padding: 12px 10px 32px; }
    .subtitle { display: none; }
    .hero { padding: 16px; gap: 12px; }
    .hero-icon { width: 40px; height: 40px; border-radius: 12px; }
    .hero-icon ha-icon { --mdc-icon-size: 22px; }
    .hero h1 { font-size: 19px; margin-top: 6px; }
    .hero p { font-size: 14px; }
    .tab { padding: 8px 6px; font-size: 14px; }
    .finding { padding: 14px 12px 8px 16px; }
    .cat-icon { width: 34px; height: 34px; border-radius: 10px; }
    .cat-icon ha-icon { --mdc-icon-size: 18px; }
    .importance, .explain, .rating { margin-left: 0; }
    .actions { padding-left: 0; }
    .part { grid-template-columns: 1fr auto; }
    .part-bar { grid-column: 1 / -1; grid-row: 2; }
  }
`;

customElements.define("nudoro-panel", NudoroPanel);

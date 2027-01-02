/**
 * Tarjeta "Clima de la estación".
 *
 * Pide api/weather.php al cargar y cada 10 minutos (solo con la pestaña
 * visible) y dibuja la tarjeta. Todo texto externo entra por textContent,
 * nunca por innerHTML.
 *
 * Es independiente de dashboard.js y ptt-widget.js: si algo falla aquí, el
 * resto del dashboard sigue funcionando.
 */
(function () {
  "use strict";

  const REFRESH_MS = 10 * 60 * 1000;

  /** Última ubicación recibida; rellena el formulario al abrirlo. */
  let savedLocation = null;

  /** Crea un elemento con clase y texto opcionales. */
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function icon(name) {
    const node = el("i", `bi ${name}`);
    node.setAttribute("aria-hidden", "true");
    return node;
  }

  /** Número con coma decimal y unidad, o un guion si falta el dato. */
  function fmt(value, unit) {
    if (value === null || value === undefined) return "—";
    // Espacio duro: la unidad nunca queda sola en la línea siguiente.
    return `${String(value).replace(".", ",")}${unit.replace(" ", "\u00a0")}`;
  }

  function formatAge(seconds) {
    const minutes = Math.floor(seconds / 60);
    if (minutes < 1) return "recién actualizado";
    if (minutes < 60) return `hace ${minutes} min`;
    return `hace ${Math.floor(minutes / 60)} h`;
  }

  function tile(label, value, detail) {
    const box = el("div", "weather-tile");
    box.append(el("p", "text-muted small", label), el("p", "weather-value", value));
    if (detail) box.append(el("p", "text-muted small", detail));
    return box;
  }

  function section(title, className, children) {
    const grid = el("div", className);
    grid.append(...children);
    return [el("p", "weather-heading", title), grid];
  }

  function currentTiles(w) {
    const c = w.current;
    const stormText = { none: "Sin indicios", warning: "Posible", danger: "Prevista" };
    const tiles = [
      tile("Temperatura", fmt(c.temperature, " °C"), `${c.text} · sensación ${fmt(c.feels_like, " °C")}`),
      tile("Viento", `${fmt(c.wind, " km/h")}${c.wind_from ? ` ${c.wind_from}` : ""}`, `Ráfagas ${fmt(c.gust, " km/h")}`),
      tile("Lluvia, próximas 24 h", fmt(w.rain24.mm, " mm"), `Probabilidad ${fmt(w.rain24.probability, " %")}`),
      tile("Tormenta eléctrica", stormText[w.storm.level] || "—", "Próximas 24 h"),
    ];
    // Nieve y helada solo aparecen donde y cuando corresponde.
    if (w.snow48 !== null) tiles.push(tile("Nieve", fmt(w.snow48, " cm"), "Próximas 48 h"));
    if (w.frost48 !== null) tiles.push(tile("Helada", `Mín. ${fmt(w.frost48, " °C")}`, "Próximas 48 h"));
    return tiles;
  }

  function dayTile(day) {
    const box = el("div", "weather-tile weather-day");
    const symbol = el("p", "weather-icon");
    symbol.append(icon(day.icon));
    symbol.title = day.text;
    symbol.append(el("span", "visually-hidden", day.text));

    box.append(
      el("p", "text-muted small text-capitalize", day.name),
      symbol,
      el("p", "", `${fmt(day.max, "°")} / ${fmt(day.min, "°")}`),
      el("p", "text-muted small", `Ráfagas ${fmt(day.gust, " km/h")}`),
      el("p", "text-muted small", `${fmt(day.rain, " mm")} · ${fmt(day.probability, " %")}`)
    );
    if (day.snow > 0) box.append(el("p", "small", `Nieve ${fmt(day.snow, " cm")}`));
    return box;
  }

  function propagationTiles(p) {
    return [
      tile("Flujo solar (SFI)", fmt(p.sfi, "")),
      tile("Índice Kp", fmt(p.kp, ""), p.kp_time ? `Período desde ${p.kp_time} UTC` : ""),
      tile("Campo geomagnético", p.geomagnetic || "—"),
      tile("Condiciones HF", p.hf || "—", "Estimación general"),
    ];
  }

  function renderAlerts(container, alerts) {
    container.replaceChildren(
      ...alerts.map((alert) => {
        const level = alert.level === "danger" ? "danger" : "warning";
        const box = el("div", `weather-alert weather-alert-${level}`);
        box.append(icon(alert.icon), el("span", "", alert.text));
        return box;
      })
    );
  }

  /** Dibuja la respuesta completa de api/weather.php. */
  function render(report) {
    const body = document.getElementById("weather-body");
    const meta = document.getElementById("weather-meta");
    const isAdmin = body.dataset.admin === "1";
    const w = report.weather;
    const p = report.propagation;
    const parts = [];

    if (!report.configured) {
      parts.push(
        el("p", "mb-0", isAdmin
          ? "Falta configurar la ubicación. Usa el botón del mapa, arriba a la derecha."
          : "Un administrador debe configurar la ubicación de la estación.")
      );
    } else if (!w) {
      parts.push(el("p", "mb-0", "El clima no está disponible por ahora. Se reintentará automáticamente."));
    } else {
      parts.push(
        ...section("Ahora", "weather-grid", currentTiles(w)),
        ...section("Próximos días", "weather-days", w.days.map(dayTile))
      );
    }

    if (p) {
      const suffix = p.stale ? ` (dato de ${formatAge(p.age)})` : "";
      parts.push(...section(`Propagación HF${suffix}`, "weather-grid", propagationTiles(p)));
    }

    const loc = report.location;
    savedLocation = loc;
    const place = loc ? loc.label || `${loc.lat}, ${loc.lng}` : "";
    const age = w ? (w.stale ? `dato de ${formatAge(w.age)}` : formatAge(w.age)) : "";
    meta.textContent = [place, age].filter(Boolean).join(" · ");

    renderAlerts(document.getElementById("weather-alerts"), w ? w.alerts : []);
    body.replaceChildren(...parts);
  }

  async function load() {
    try {
      const response = await fetch(`${window.CHILEMON_BASE}api/weather.php`, { credentials: "same-origin" });
      // Sesión vencida: dashboard.js ya se encarga de redirigir al login.
      if (response.status === 401) return;
      const report = await response.json();
      if (!report.ok) throw new Error(report.error || `HTTP ${response.status}`);
      render(report);
    } catch (err) {
      console.debug("[weather]", err);
      const body = document.getElementById("weather-body");
      // Un fallo puntual no borra datos que ya estaban en pantalla.
      if (body && !body.querySelector(".weather-tile")) {
        body.replaceChildren(el("p", "mb-0", "No se pudo cargar el clima. Se reintentará automáticamente."));
      }
    }
  }

  // ---------------------------------------------------------------
  //  Ubicación (solo admin)
  // ---------------------------------------------------------------

  function initLocationModal() {
    const modal = document.getElementById("weatherLocationModal");
    if (!modal) return;

    const form = document.getElementById("weather-location-form");
    const lat = document.getElementById("weather-lat");
    const lng = document.getElementById("weather-lng");
    const label = document.getElementById("weather-label");
    const search = document.getElementById("weather-search");
    const searchBtn = document.getElementById("weather-search-btn");
    const saveBtn = document.getElementById("weather-save-btn");
    const feedback = document.getElementById("weather-location-feedback");
    let map = null;
    let marker = null;

    const say = (text) => { feedback.textContent = text; };

    function readInputs() {
      const a = parseFloat(lat.value.replace(",", "."));
      const b = parseFloat(lng.value.replace(",", "."));
      const valid = Math.abs(a) <= 90 && Math.abs(b) <= 180;
      return valid ? [a, b] : null;
    }

    function setPoint(a, b, zoom) {
      writeInputs(a, b);
      showPoint([a, b], zoom);
    }

    /** Cuatro decimales equivalen a unos 11 metros. */
    function writeInputs(a, b) {
      lat.value = a.toFixed(4);
      lng.value = b.toFixed(4);
    }

    function showPoint(point, zoom) {
      if (!map) return;
      if (marker) {
        marker.setLatLng(point);
      } else {
        marker = window.L.marker(point, { draggable: true, autoPan: true, title: "Arrastra para ajustar" }).addTo(map);
        // Al soltar solo se actualizan las coordenadas: el mapa no se mueve,
        // así se puede seguir ajustando sobre la misma vista.
        marker.on("dragend", () => {
          const moved = marker.getLatLng().wrap();
          writeInputs(moved.lat, moved.lng);
          say("Punto ajustado. Pulsa Guardar ubicación para conservarlo.");
        });
      }
      map.setView(point, zoom || map.getZoom());
    }

    async function findPlace() {
      const query = search.value.trim();
      if (query.length < 3) {
        say("Escribe al menos 3 letras.");
        return;
      }
      searchBtn.disabled = true;
      say("Buscando…");
      try {
        const url = "https://nominatim.openstreetmap.org/search?format=json&limit=1&accept-language=es&q=";
        const results = await (await fetch(url + encodeURIComponent(query))).json();
        if (!results.length) {
          say("No se encontró. Marca el punto en el mapa.");
          return;
        }
        setPoint(Number(results[0].lat), Number(results[0].lon), 16);
        label.value = results[0].display_name.split(",")[0].slice(0, 60);
        say(`${results[0].display_name}. Arrastra el marcador azul para ajustar.`);
      } catch (err) {
        console.debug("[weather]", err);
        say("No se pudo buscar. Marca el punto en el mapa o escribe las coordenadas.");
      } finally {
        searchBtn.disabled = false;
      }
    }

    // El mapa necesita el modal visible para calcular su tamaño.
    modal.addEventListener("shown.bs.modal", () => {
      // Sin internet Leaflet no carga: las coordenadas se escriben a mano.
      if (!map && window.L) {
        map = window.L.map("weather-map").setView([-33.45, -70.65], 4);
        window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
          maxZoom: 19,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a>',
        }).addTo(map);
        map.on("click", (event) => {
          const point = event.latlng.wrap();
          setPoint(point.lat, point.lng);
        });
      }
      const point = readInputs();
      if (point) showPoint(point, 16);
    });

    // Al abrir se muestran los valores guardados.
    modal.addEventListener("show.bs.modal", () => {
      say("");
      if (!savedLocation) return;
      lat.value = savedLocation.lat;
      lng.value = savedLocation.lng;
      label.value = savedLocation.label;
    });

    [lat, lng].forEach((input) => input.addEventListener("change", () => {
      const point = readInputs();
      if (point) showPoint(point);
    }));

    searchBtn.addEventListener("click", findPlace);
    search.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault(); // Enter busca; no guarda el formulario.
        findPlace();
      }
    });

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!readInputs()) {
        say("Revisa la latitud y la longitud.");
        return;
      }
      saveBtn.disabled = true;
      say("Guardando…");
      try {
        const data = new FormData(form);
        const csrf = document.querySelector('meta[name="csrf-token"]');
        data.append("csrf_token", csrf ? csrf.content : "");
        const response = await fetch(`${window.CHILEMON_BASE}api/weather.php`, {
          method: "POST",
          body: data,
          credentials: "same-origin",
        });
        const result = await response.json();
        if (!result.ok) throw new Error(result.error);
        window.bootstrap.Modal.getOrCreateInstance(modal).hide();
        await load();
      } catch (err) {
        say(err.message || "No se pudo guardar.");
      } finally {
        saveBtn.disabled = false;
      }
    });
  }

  function init() {
    if (!document.getElementById("weather-card")) return;
    initLocationModal();
    load();
    setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
  }

  // Expuesto para los tests de tests/js/weather.test.js.
  window.ChileMonWeather = { formatAge, fmt, render };

  init();
})();

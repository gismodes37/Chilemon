/**
 * EchoLink account modal. Uses getJson() and postForm() from dashboard.js.
 */
(function () {
  "use strict";

  const FIELDS = ["call", "node", "name", "qth", "email"];
  const RESTART = "Para terminar, reinicia Asterisk por SSH: sudo systemctl restart asterisk";
  const byId = (id) => document.getElementById(`echolink-${id}`);

  /** The EchoLink driver only takes plain ASCII: "Copiapó" becomes "Copiapo". */
  function plain(text) {
    return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim();
  }

  function showMessage(kind, text) {
    const box = byId("message");
    box.className = `alert alert-${kind} small mt-3 mb-0`;
    box.textContent = text;
  }

  function hideMessage() {
    byId("message").className = "d-none";
  }

  function setBusy(busy) {
    byId("save").disabled = busy;
    byId("disable").disabled = busy;
  }

  function showState(status) {
    const state = byId("state");
    // Enabled but not loaded: Asterisk will start it at its next restart.
    const pending = status.enabled && !status.loaded;
    state.textContent = status.loaded ? "Activo" : pending ? "Se activará al reiniciar Asterisk" : "Desactivado";
    state.className = `badge ${status.loaded ? "bg-success" : pending ? "bg-warning text-dark" : "bg-secondary"}`;
    byId("disable").classList.toggle("d-none", !status.loaded && !status.enabled);
  }

  async function load() {
    hideMessage();
    setBusy(true);
    try {
      const status = await getJson("api/echolink.php");
      FIELDS.forEach((field) => { byId(field).value = status[field] || ""; });
      const password = byId("pwd");
      password.value = "";
      password.required = !status.has_password;
      password.placeholder = status.has_password ? "Sin cambios" : "";
      showState(status);
      setBusy(false);
    } catch (error) {
      byId("state").textContent = "Desconocido";
      showMessage("danger", error.message);
    }
  }

  async function send(data, doneText) {
    hideMessage();
    setBusy(true);
    try {
      const result = await postForm("api/echolink.php", data);
      await load();
      showMessage(
        result.restart_needed ? "warning" : "success",
        result.restart_needed ? `El cambio quedó guardado. ${RESTART}` : doneText,
      );
    } catch (error) {
      showMessage("danger", error.message);
      setBusy(false);
    }
  }

  function save(event) {
    event.preventDefault();
    const data = { action: "save", pwd: byId("pwd").value };
    FIELDS.forEach((field) => { data[field] = plain(byId(field).value); });
    return send(
      data,
      "EchoLink quedó activo. En unos minutos tu indicativo debería aparecer en echolink.org/logins.jsp; si no aparece, revisa la clave y los puertos.",
    );
  }

  function disable() {
    return send({ action: "disable" }, "EchoLink quedó desactivado. Los datos de la cuenta se conservan.");
  }

  const modal = document.getElementById("echolinkModal");
  if (!modal) return;
  modal.addEventListener("show.bs.modal", load);
  byId("form").addEventListener("submit", save);
  byId("disable").addEventListener("click", disable);
})();

<?php
declare(strict_types=1);

/**
 * EchoLink account modal (admin only). echolink.js fills it from api/echolink.php.
 */

?>
<div class="modal fade modal-chilemon-info" id="echolinkModal" tabindex="-1" aria-labelledby="echolink-title" aria-hidden="true">
    <div class="modal-dialog modal-dialog-centered modal-dialog-scrollable modal-lg">
        <form class="modal-content" id="echolink-form" autocomplete="off">
            <div class="modal-header">
                <h5 class="modal-title" id="echolink-title">
                    <i class="bi bi-broadcast-pin text-info" aria-hidden="true"></i> EchoLink
                </h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
            </div>
            <div class="modal-body">
                <p class="mb-3">Estado: <span class="badge bg-secondary" id="echolink-state">Consultando…</span></p>
                <p class="small">
                    Usa aquí una cuenta EchoLink <strong>ya validada</strong>. El indicativo debe terminar en
                    <code>-L</code> (link) o <code>-R</code> (repetidor). ChileMon no crea ni valida cuentas:
                    eso se hace en <a href="https://www.echolink.org/validation/" target="_blank" rel="noopener">echolink.org</a>.
                </p>

                <div class="row g-3">
                    <div class="col-md-4">
                        <label class="form-label" for="echolink-call">Indicativo</label>
                        <input class="form-control text-uppercase" id="echolink-call" name="call" maxlength="11"
                            pattern="[A-Za-z0-9]{3,9}-[LRlr]" title="Indicativo terminado en -L o -R" placeholder="Ej: CA2ABC-L" required>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label" for="echolink-node">Número EchoLink</label>
                        <input class="form-control" id="echolink-node" name="node" inputmode="numeric" maxlength="7"
                            pattern="[1-9][0-9]{0,6}" title="Solo números" placeholder="Ej: 123456" required>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label" for="echolink-pwd">Clave EchoLink</label>
                        <input class="form-control" id="echolink-pwd" name="pwd" type="password" maxlength="15" autocomplete="new-password">
                    </div>
                    <div class="col-md-4">
                        <label class="form-label" for="echolink-name">Nombre</label>
                        <input class="form-control" id="echolink-name" name="name" maxlength="31" required>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label" for="echolink-qth">Ciudad</label>
                        <input class="form-control" id="echolink-qth" name="qth" maxlength="31" placeholder="Ej: La Serena, Chile" required>
                    </div>
                    <div class="col-md-4">
                        <label class="form-label" for="echolink-email">Correo</label>
                        <input class="form-control" id="echolink-email" name="email" type="email" maxlength="31" required>
                    </div>
                </div>

                <div class="alert alert-warning small mt-3 mb-0">
                    <strong>Antes de activar:</strong>
                    <ul class="mb-0 ps-3">
                        <li>Tu nodo aparecerá en la lista pública de EchoLink. Otras estaciones podrán conectarse y <strong>salir al aire por tu radio</strong>.</li>
                        <li>Abre los puertos <strong>UDP 5198 y 5199</strong> en el router hacia el nodo, y en el firewall del nodo.</li>
                        <li>No uses la app EchoLink del teléfono o la PC con la misma conexión a internet.</li>
                        <li>Guardar o desactivar corta los enlaces EchoLink en curso.</li>
                    </ul>
                </div>

                <div class="alert small mt-3 mb-0 d-none" id="echolink-message" role="status"></div>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn btn-outline-danger me-auto d-none" id="echolink-disable">Desactivar</button>
                <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cerrar</button>
                <button type="submit" class="btn btn-success" id="echolink-save">Guardar y activar</button>
            </div>
        </form>
    </div>
</div>
<script defer src="<?= rtrim(BASE_URL, '/') ?>/assets/js/echolink.js?v=<?= (int)@filemtime(ROOT_PATH . '/public/assets/js/echolink.js') ?>"></script>

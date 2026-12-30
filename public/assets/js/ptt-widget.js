/**
 * public/assets/js/ptt-widget.js
 * -----------------------------------------------
 * PTTWidget — Dashboard Push-to-Talk widget for
 * the Companion Audio App.
 *
 * Connects to the companion app via localhost WebSocket,
 * provides PTT key/unkey via spacebar or mouse hold,
 * DTMF digit entry, and shows connection status.
 *
 * Audio goes through the companion app (native IAX2 peer).
 * This widget only sends control signals and displays status.
 *
 * Companion WS: ws://127.0.0.1:9093/ws
 *
 * Usage:
 *   const ptt = new PTTWidget();
 *   ptt.init();
 * -----------------------------------------------
 */

const LAST_NODE_KEY = 'chilemon.ptt.lastNode';
const AUDIO_INPUT_DEVICE_KEY = 'chilemon_audio_input_device';
const AUDIO_OUTPUT_DEVICE_KEY = 'chilemon_audio_output_device';
const PTT_LAYOUT_KEY = 'chilemon_ptt_layout';

class PTTWidget {

    /**
     * @param {Object} options
     * @param {number} [options.wsPort=9093]  Companion app WS port
     */
    constructor(options = {}) {
        this.wsPort = options.wsPort || 9093;

        /** @type {WebSocket|null} */
        this.ws = null;
        this.connected = false;
        this.pttActive = false;
        this.callActive = false;
        this.reconnectAttempts = 0;
        this.reconnectBaseDelay = 1000;
        this.reconnectTimer = null;
        // True when the WS handshake failed (companion process not running).
        this._wsFailed = false;

        // Volume display (from companion metadata)
        this.volumeSamples = [];
        this.maxVolumeSamples = 10;

        // Dashboard Audio sliders persist their values in localStorage. Load
        // them here so a companion started later receives them on connect.
        this.rxGain = this._readGain('chilemon_rx_gain');
        this.txGain = this._readGain('chilemon_tx_gain');
        this.txBoostDb = this._readBoost('chilemon_tx_boost_db');

        // Audio device selection. Empty means "Automático": follow the OS
        // default. An explicit choice is used as-is, with no probe or fallback.
        this.audioInputDevice = this._readDevice(AUDIO_INPUT_DEVICE_KEY);
        this.audioOutputDevice = this._readDevice(AUDIO_OUTPUT_DEVICE_KEY);
        this.audioDeviceList = { inputs: [], outputs: [] };
        this.onAudioDevices = null;
        // Saved volume and device choice are sent once, and again only when a
        // slider or selector changed while the companion was offline. Plain
        // reconnects (node switches) must not reset the operator's manual
        // level or restart the audio streams.
        this._settingsDirty = true;

        // DOM references
        this.widget = null;
        this.pttButton = null;
        this.pttLabel = null;
        this.statusDot = null;
        this.statusText = null;
        this.volumeFill = null;
        this.volumeContainer = null;
        this.connectBtn = null;
        this.dtmfPad = null;
        this.layoutPicker = null;
        this.layoutToggle = null;
        this.layoutMenu = null;

        // Bound handlers
        this._onKeyDown = this._onKeyDown.bind(this);
        this._onKeyUp = this._onKeyUp.bind(this);
        this._onMouseUp = this._onMouseUp.bind(this);
        this._onBeforeUnload = this._onBeforeUnload.bind(this);
        this._onDocumentClick = this._onDocumentClick.bind(this);

        // Visualizer reference (set by init)
        this._visualizer = null;

        // Last node whose audio channel was opened. Kept in sessionStorage so
        // the visible Reconnect button can restore it after a page reload.
        this.lastCallNode = this._readLastNode();
        this._restoreCallOnOpen = false;
    }

    // ---------------------------------------------------------------
    //  Public API
    // ---------------------------------------------------------------

    /** Initialize: create DOM, bind events. */
    init() {
        this._createDOM();
        this._bindGlobalEvents();
        this._initVisualizer();
        // Auto-connect: WS a localhost funciona aunque el dashboard esté via HTTPS
        // El onclose + _scheduleReconnect maneja la reconexión automática
        this._openWebSocket();
    }

    /** Wire up the spectrum visualizer if canvas exists. */
    _initVisualizer() {
        if (typeof AudioVisualizer !== 'undefined' && document.getElementById('audio-canvas')) {
            this._visualizer = new AudioVisualizer('audio-canvas');
        }
    }

    /** Tear down: close WS, stop timers, unbind. */
    destroy() {
        this._clearReconnect();
        this._closeWebSocket();
        this._unbindGlobalEvents();
        if (this._visualizer) {
            this._visualizer.destroy();
            this._visualizer = null;
        }
        if (this.widget && this.widget.parentNode) {
            this.widget.parentNode.removeChild(this.widget);
        }
    }

    // ---------------------------------------------------------------
    //  WebSocket — connects to companion app (127.0.0.1:9093)
    // ---------------------------------------------------------------

    /** Open WebSocket to companion app (no auth token needed — localhost). */
    _openWebSocket() {
        this._closeWebSocket();
        this._wsFailed = false;

        const url = `ws://127.0.0.1:${this.wsPort}/ws`;

        this.ws = new WebSocket(url);
        this.ws.onopen = () => {
            this.connected = true;
            this.reconnectAttempts = 0;
            this._wsFailed = false;
            this._setStatus('connected', this._idleStatusText());

            // The dashboard knows how the browser reached the Pi. Sharing that
            // host lets the Companion re-verify IAX2 after a DHCP address change
            // without reinstalling or guessing a pinned IP.
            const dashboardHost = window.location && window.location.hostname;
            if (dashboardHost && this.ws.readyState === WebSocket.OPEN) {
                try {
                    this.ws.send(JSON.stringify({ type: 'host', host: dashboardHost }));
                } catch (e) {
                    // Host announcement is best effort; calls remain available.
                }
            }

            // Send saved settings only while they are pending: on first open,
            // or after a change made while the companion was offline. Later
            // reconnects must leave live levels and streams alone.
            if (this._settingsDirty) {
                this._settingsDirty = false;
                this._sendVolume(true);
                this._sendAudioDeviceSelection();
            }

            // The device inventory is live, so it is safe to refresh on every
            // reconnect; device names come from the companion PC.
            this.refreshAudioDevices();

            // Keep the button available so the user can force a reconnect
            // without waiting for the automatic backoff to fire.
            if (this.connectBtn) {
                this.connectBtn.disabled = false;
                this.connectBtn.textContent = 'Reconectar';
                this.connectBtn.title = 'Force reconnect to companion app';
            }
            // Restore the audio channel only when the operator pressed the
            // button. Automatic WS reconnects never reopen the IAX2 call.
            if (this._restoreCallOnOpen && this.lastCallNode) {
                this._restoreCallOnOpen = false;
                this.placeCall(this.lastCallNode);
            }
            this._updateUI();
        };

        this.ws.onclose = () => {
            this.connected = false;
            this.pttActive = false;
            this.callActive = false;
            // A refused handshake means the companion process is not running.
            // Surface that explicitly instead of a generic "Disconnected".
            const msg = this._wsFailed
                ? 'Companion no detectado'
                : 'Disconnected';
            this._setStatus(this._wsFailed ? 'error' : 'disconnected', msg);
            if (this.connectBtn) {
                this.connectBtn.style.display = '';
                this.connectBtn.disabled = false;
                this.connectBtn.textContent = 'Reintentar';
            }
            this._updateUI();
            this._scheduleReconnect();
        };

        this.ws.onerror = () => {
            // onclose fires right after onerror; flag it for the status message.
            this._wsFailed = true;
        };

        this.ws.onmessage = (event) => {
            this._handleMessage(event.data);
        };
    }

    _closeWebSocket() {
        if (this.ws) {
            try {
                this.ws.onopen = null;
                this.ws.onclose = null;
                this.ws.onerror = null;
                this.ws.onmessage = null;
                this.ws.close();
            } catch (_) { /* ignore */ }
            this.ws = null;
        }
    }

    // ---------------------------------------------------------------
    //  Reconnect (exponential backoff)
    // ---------------------------------------------------------------

    _scheduleReconnect() {
        // Retry indefinitely: a companion started later must always be picked
        // up, even after many failed attempts. Cap the exponent to avoid
        // overflow while the delay itself stays below 10s.
        const exponent = Math.min(this.reconnectAttempts, 10);
        const delay = Math.min(
            this.reconnectBaseDelay * Math.pow(2, exponent),
            10000
        );
        this.reconnectAttempts++;
        this._clearReconnect();
        this.reconnectTimer = setTimeout(() => {
            this._openWebSocket();
        }, delay);
    }

    _clearReconnect() {
        if (this.reconnectTimer) {
            clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }
    }

    // ---------------------------------------------------------------
    //  Message handling
    // ---------------------------------------------------------------

    _handleMessage(data) {
        if (typeof data !== 'string') return;

        try {
            const msg = JSON.parse(data);
            this._handleJSON(msg);
        } catch (_) { /* ignore */ }
    }

    _handleJSON(msg) {
        switch (msg.type) {
            case 'status':
                this._handleStatus(msg);
                break;
            case 'audio_level':
                this._handleAudioLevel(msg);
                break;
            case 'audio_device_list':
                this._handleAudioDeviceList(msg);
                break;
            case 'error':
                this._setStatus('error', msg.message || 'Companion error');
                break;
            default:
                break;
        }
    }

    _handleStatus(msg) {
        this.callActive = msg.call_active === true;
        this.pttActive = msg.ptt === true;

        // Any companion status ends a pending reconnect attempt, successful
        // or not, so the button can never stay stuck in "Llamando...".
        if (this.connectBtn) {
            this.connectBtn.textContent = 'Reconectar';
            this.connectBtn.disabled = false;
        }

        if (this.callActive) {
            this._setStatus('connected', this._callStatusText());
        } else if (msg.connected) {
            this._setStatus('connected', this._idleStatusText());
        } else {
            this._setStatus('error', 'Disconnected');
        }
        this._updateUI();
    }

    _handleAudioLevel(msg) {
        const rms = msg.rms || 0;

        // The visualizer applies the dB mapping first so the PTT meter can
        // reuse the exact same level (dir is optional on older companions).
        if (this._visualizer && typeof this._visualizer.feedMetadata === 'function') {
            this._visualizer.feedMetadata(rms, msg.spectrum || [], msg.dir);
        }
        this._pushVolume(rms);
    }

    _handleAudioDeviceList(msg) {
        this.audioDeviceList = {
            inputs: this._cleanDeviceList(msg.inputs),
            outputs: this._cleanDeviceList(msg.outputs),
        };
        // msg.input / msg.output echo the companion's applied state and can
        // be stale (a list requested before the operator's last pick was
        // applied). They never rewrite the operator's selection: the choice
        // changes only through setAudioDevices, so an echo can't revert it.
        if (typeof this.onAudioDevices === 'function') {
            this.onAudioDevices(this.audioDeviceList);
        }
    }

    _cleanDeviceList(items) {
        if (!Array.isArray(items)) return [];
        return items
            .map((item) => {
                const name = this._cleanDevice(item && item.name);
                if (!name) return null;
                const label = typeof item.label === 'string'
                    ? item.label.slice(0, 160)
                    : name;
                return { name, label };
            })
            .filter(Boolean);
    }

    // ---------------------------------------------------------------
    //  Sending control messages
    // ---------------------------------------------------------------

    _send(msg) {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send(JSON.stringify(msg));
        }
    }

    // ---------------------------------------------------------------
    //  PTT — Key / Unkey
    // ---------------------------------------------------------------

    keyPtt() {
        if (!this.connected || this.pttActive) return;
        // Without an IAX2 channel the companion ignores PTT and drops every
        // audio frame. Refuse locally instead of showing TRANSMITTING while
        // nothing reaches the network.
        if (!this.callActive) {
            this._setStatus('connected', this._noCallStatusText());
            return;
        }
        this._send({ type: 'ptt', action: 'key' });
        this.pttActive = true;
        if (this._visualizer) this._visualizer.setTransmitting(true);
        this._setStatus('transmitting', 'TRANSMITTING');
        this._updateUI();
    }

    unkeyPtt() {
        if (!this.pttActive) return;
        this._send({ type: 'ptt', action: 'unkey' });
        this.pttActive = false;
        if (this._visualizer) this._visualizer.setTransmitting(false);
        this._setStatus('connected', this.callActive ? this._callStatusText() : this._idleStatusText());
        this._updateUI();
    }

    // ---------------------------------------------------------------
    //  DTMF
    // ---------------------------------------------------------------

    sendDtmf(digit) {
        if (!this.connected) return;
        this._send({ type: 'dtmf', digit: String(digit) });
    }

    // ---------------------------------------------------------------
    //  Volume — RX playback / TX microphone gain
    // ---------------------------------------------------------------

    _readGain(key) {
        try {
            const raw = localStorage.getItem(key);
            const value = Number(raw);
            if (raw === null || !Number.isFinite(value)) return 1.0;
            return Math.min(2, Math.max(0, value));
        } catch (e) {
            return 1.0;
        }
    }

    _sendVolume(replay = false) {
        if (!this.connected) return;
        const message = {
            type: 'volume',
            rx: this.rxGain,
            tx: this.txGain,
            txBoostDb: this.txBoostDb,
        };
        // Saved values replayed on connect must not force the OS speaker to
        // 100%; only an explicit slider move is allowed to change it.
        if (replay) message.replay = true;
        this._send(message);
    }

    setRxGain(value) {
        const gain = this._clampGain(value);
        this.rxGain = gain;
        this._persistGain('chilemon_rx_gain', gain);
        if (this.connected) this._sendVolume();
        else this._settingsDirty = true;
    }

    setTxGain(value) {
        const gain = this._clampGain(value);
        this.txGain = gain;
        this._persistGain('chilemon_tx_gain', gain);
        if (this.connected) this._sendVolume();
        else this._settingsDirty = true;
    }

    setTxBoostDb(value) {
        const boost = this._clampBoost(value);
        this.txBoostDb = boost;
        this._persistGain('chilemon_tx_boost_db', boost);
        if (this.connected) this._sendVolume();
        else this._settingsDirty = true;
    }

    _readBoost(key) {
        try {
            const raw = localStorage.getItem(key);
            const value = Number(raw);
            if (raw === null || !Number.isFinite(value)) return 0;
            return Math.min(60, Math.max(-30, value));
        } catch (e) {
            return 0;
        }
    }

    _clampBoost(value) {
        const number = Number(value);
        if (!Number.isFinite(number)) return 0;
        return Math.min(60, Math.max(-30, number));
    }

    _clampGain(value) {
        const number = Number(value);
        if (!Number.isFinite(number)) return 1.0;
        return Math.min(2, Math.max(0, number));
    }

    _persistGain(key, gain) {
        try {
            localStorage.setItem(key, String(gain));
        } catch (e) {
            // Storage may be unavailable (private mode); WS still applies it.
        }
    }

    // ---------------------------------------------------------------
    //  Audio devices — live inventory from the companion PC
    // ---------------------------------------------------------------

    _cleanDevice(value) {
        if (typeof value !== 'string') return '';
        const name = value.trim().slice(0, 128);
        if (!name || /[\u0000-\u001f]/.test(name)) return '';
        if (/^(auto|autom[aá]tico)$/i.test(name)) return '';
        return name;
    }

    _readDevice(key) {
        try {
            return this._cleanDevice(localStorage.getItem(key));
        } catch (e) {
            return '';
        }
    }

    _persistDevice(key, name) {
        try {
            localStorage.setItem(key, name);
        } catch (e) {
            // Storage may be unavailable (private mode); WS still applies it.
        }
    }

    refreshAudioDevices() {
        if (!this.connected) return;
        this._send({ type: 'audio_devices', action: 'list' });
    }

    _sendAudioDeviceSelection() {
        if (!this.connected) return;
        // Send the persisted choice: another tab may have picked a newer
        // device after this widget instance loaded its own copy.
        this.audioInputDevice = this._readPersistedDevice(
            AUDIO_INPUT_DEVICE_KEY, this.audioInputDevice
        );
        this.audioOutputDevice = this._readPersistedDevice(
            AUDIO_OUTPUT_DEVICE_KEY, this.audioOutputDevice
        );
        this._send({
            type: 'audio_devices',
            action: 'select',
            input: this.audioInputDevice,
            output: this.audioOutputDevice,
        });
    }

    _readPersistedDevice(key, fallback) {
        try {
            const stored = localStorage.getItem(key);
            return stored === null ? fallback : this._cleanDevice(stored);
        } catch (e) {
            return fallback;
        }
    }

    setAudioDevices(input, output) {
        this.audioInputDevice = this._cleanDevice(input);
        this.audioOutputDevice = this._cleanDevice(output);
        this._persistDevice(AUDIO_INPUT_DEVICE_KEY, this.audioInputDevice);
        this._persistDevice(AUDIO_OUTPUT_DEVICE_KEY, this.audioOutputDevice);
        if (this.connected) this._sendAudioDeviceSelection();
        else this._settingsDirty = true;
    }

    // ---------------------------------------------------------------
    //  Call — Place / Hangup via companion IAX2
    // ---------------------------------------------------------------

    _readLastNode() {
        try {
            return sessionStorage.getItem(LAST_NODE_KEY) || '';
        } catch (e) {
            return '';
        }
    }

    _rememberNode(node) {
        this.lastCallNode = String(node);
        try {
            sessionStorage.setItem(LAST_NODE_KEY, this.lastCallNode);
        } catch (e) {
            // Storage may be unavailable (private mode); in-memory still works.
        }
    }

    _forgetNode() {
        this.lastCallNode = '';
        try {
            sessionStorage.removeItem(LAST_NODE_KEY);
        } catch (e) {
            // Ignore storage failures.
        }
    }

    /** Place an IAX2 call to a node through the companion app. */
    placeCall(node) {
        console.log("[PLACECALL] called with node:", node, "connected:", this.connected);
        if (!this.connected) return;
        this._rememberNode(node);
        console.log("[PLACECALL] sending WS message");
        this._send({ type: 'call', node: String(node) });
        this._setStatus('connected', 'Llamando...');
    }

    /** Hang up the current call through the companion app. */
    hangupCall() {
        this._forgetNode();
        if (!this.connected) return;
        this._send({ type: 'call', action: 'hangup' });
        this.pttActive = false;
        if (this._visualizer) this._visualizer.setTransmitting(false);
        this._setStatus('connected', 'Companion Connected');
    }

    // ---------------------------------------------------------------
    //  Volume display
    // ---------------------------------------------------------------

    _pushVolume(rms) {
        this.volumeSamples.push(rms);
        if (this.volumeSamples.length > this.maxVolumeSamples) {
            this.volumeSamples.shift();
        }

        // Use the visualizer's dB-mapped level when it is present. Without a
        // canvas, apply the same window locally: -70..-12 dB to 0..1.
        let level;
        if (this._visualizer && typeof this._visualizer.getLevel === 'function') {
            level = this._visualizer.getLevel();
        } else {
            const db = 20 * Math.log10(Math.max(Number.isFinite(rms) ? rms : 0, 1e-6));
            level = Math.min(1, Math.max(0, (db - (-70)) / 58));
        }
        const pct = Math.round(Math.min(1, Math.max(0, level)) * 100);

        if (this.volumeFill) {
            this.volumeFill.style.width = pct + '%';
        }
    }

    // ---------------------------------------------------------------
    //  UI — Status
    // ---------------------------------------------------------------

    _callStatusText() {
        return 'Call active';
    }

    // A live WebSocket is not an audio channel. Once a node was linked, a
    // missing call is actionable and must never be reported as ready.
    _idleStatusText() {
        return this.lastCallNode
            ? 'Sin llamada IAX2 - usa Reconectar'
            : 'Companion Connected';
    }

    // Pressing PTT with no channel must always say why, even on a fresh
    // session where no node was linked yet.
    _noCallStatusText() {
        return this.lastCallNode
            ? 'Sin llamada IAX2 - usa Reconectar'
            : 'Sin llamada IAX2 - conectate a un nodo';
    }

    _setStatus(state, text) {
        if (this.statusDot) {
            this.statusDot.className = 'ptt-status-dot ptt-status-' + state;
        }
        if (this.statusText) {
            this.statusText.textContent = text;
        }
    }

    _updateUI() {
        if (this.pttButton) {
            this.pttButton.classList.toggle('ptt-active', this.pttActive);
            this.pttButton.disabled = !this.connected;
        }
        if (this.pttLabel) {
            this.pttLabel.textContent = this.pttActive ? 'TRANSMITTING' : 'PTT';
            this.pttLabel.classList.toggle('ptt-label-active', this.pttActive);
        }
        if (this.volumeContainer) {
            this.volumeContainer.classList.toggle('ptt-volume-disabled', !this.connected);
        }
        if (this.widget) {
            this.widget.classList.toggle('ptt-connected', this.connected);
        }
    }

    // ---------------------------------------------------------------
    //  DOM creation
    // ---------------------------------------------------------------

    _createDOM() {
        if (document.getElementById('ptt-widget')) return;

        this.widget = document.createElement('div');
        this.widget.id = 'ptt-widget';
        this.widget.className = 'ptt-widget';

        this.widget.innerHTML = `
            <div class="ptt-header">
                <span class="ptt-status-dot ptt-status-disconnected" id="ptt-status-dot"></span>
                <span class="ptt-status-text" id="ptt-status-text">Disconnected</span>
                <span class="ptt-gain-controls" style="margin-left:auto;display:none;"></span>
            </div>
            <div class="ptt-volume-bar" id="ptt-volume-bar">
                <div class="ptt-volume-fill" id="ptt-volume-fill"></div>
            </div>
            <button class="ptt-connect-btn" id="ptt-connect-btn" title="Connect to companion app">
                <i class="bi bi-plug"></i> Connect
            </button>
            <button class="ptt-button" id="ptt-button" title="Push to Talk (hold spacebar)" aria-label="Push to Talk" disabled>
                <i class="bi bi-mic"></i>
            </button>
            <div class="ptt-label" id="ptt-label">PTT</div>
            <div class="ptt-layout" id="ptt-layout">
                <button type="button" class="ptt-layout-toggle" id="ptt-layout-toggle" title="Posición del PTT" aria-label="Elegir la posición del PTT" aria-expanded="false" aria-controls="ptt-layout-menu">
                    <i class="bi bi-chevron-up"></i>
                </button>
                <div class="ptt-layout-menu" id="ptt-layout-menu" role="group" aria-label="Posición del PTT" hidden>
                    <button type="button" class="ptt-layout-option" data-ptt-layout="floating"><i class="bi bi-pip"></i> PTT flotante</button>
                    <button type="button" class="ptt-layout-option" data-ptt-layout="bar"><i class="bi bi-window-dock"></i> PTT fijo</button>
                </div>
            </div>
        `;

        document.body.appendChild(this.widget);

        // Cache DOM refs
        this.pttButton = this.widget.querySelector('#ptt-button');
        this.pttLabel = this.widget.querySelector('#ptt-label');
        this.statusDot = this.widget.querySelector('#ptt-status-dot');
        this.statusText = this.widget.querySelector('#ptt-status-text');
        this.volumeFill = this.widget.querySelector('#ptt-volume-fill');
        this.volumeContainer = this.widget.querySelector('#ptt-volume-bar');
        this.connectBtn = this.widget.querySelector('#ptt-connect-btn');
        this.layoutPicker = this.widget.querySelector('#ptt-layout');
        this.layoutToggle = this.widget.querySelector('#ptt-layout-toggle');
        this.layoutMenu = this.widget.querySelector('#ptt-layout-menu');
        this._bindLayoutPicker();
        this._applyLayout(this._readLayout());

        // Connect button — with a live WebSocket this reopens the IAX2 call;
        // otherwise it resets backoff and retries the companion immediately.
        this.connectBtn.addEventListener('click', () => {
            if (this.connected && this.lastCallNode && !this.callActive) {
                this.connectBtn.disabled = true;
                this.connectBtn.textContent = 'Llamando...';
                this.placeCall(this.lastCallNode);
                return;
            }
            this.connectBtn.disabled = true;
            this.connectBtn.textContent = 'Buscando...';
            this.reconnectAttempts = 0;
            this._clearReconnect();
            this._setStatus('disconnected', 'Buscando Companion...');
            // Only an explicit click restores the audio channel that the
            // companion may have dropped after 60s without received audio.
            this._restoreCallOnOpen = Boolean(this.lastCallNode);
            this._openWebSocket();
        });

        // PTT mouse events
        this.pttButton.addEventListener('mousedown', (e) => {
            e.preventDefault();
            this.keyPtt();
        });
        this.pttButton.addEventListener('mouseup', this._onMouseUp);
        this.pttButton.addEventListener('mouseleave', this._onMouseUp);

        // Touch support
        this.pttButton.addEventListener('touchstart', (e) => {
            e.preventDefault();
            this.keyPtt();
        }, { passive: false });
        this.pttButton.addEventListener('touchend', (e) => {
            e.preventDefault();
            this.unkeyPtt();
        }, { passive: false });
    }

    // ---------------------------------------------------------------
    //  Layout — floating card (default) or fixed bottom bar
    // ---------------------------------------------------------------

    _readLayout() {
        try {
            return localStorage.getItem(PTT_LAYOUT_KEY) === 'bar' ? 'bar' : 'floating';
        } catch (e) {
            return 'floating';
        }
    }

    /** Save and apply the operator's choice. Only classes change, so a live
     *  call or an ongoing transmission is never interrupted. */
    setLayout(layout) {
        const value = layout === 'bar' ? 'bar' : 'floating';
        try {
            localStorage.setItem(PTT_LAYOUT_KEY, value);
        } catch (e) {
            // Storage may be unavailable (private mode); this page still applies it.
        }
        this._applyLayout(value);
    }

    _applyLayout(layout) {
        const isBar = layout === 'bar';
        if (this.widget) this.widget.classList.toggle('ptt-widget--bar', isBar);
        if (!this.layoutMenu) return;
        this.layoutMenu.querySelectorAll('[data-ptt-layout]').forEach((option) => {
            option.setAttribute('aria-pressed', String(option.dataset.pttLayout === layout));
        });
    }

    _bindLayoutPicker() {
        if (!this.layoutToggle || !this.layoutMenu) return;
        this.layoutToggle.addEventListener('click', () => {
            this._toggleLayoutMenu(this.layoutMenu.hidden);
        });
        this.layoutMenu.addEventListener('click', (e) => {
            const option = e.target.closest('[data-ptt-layout]');
            if (!option) return;
            this.setLayout(option.dataset.pttLayout);
            this._toggleLayoutMenu(false);
        });
    }

    _toggleLayoutMenu(open) {
        if (!this.layoutMenu) return;
        this.layoutMenu.hidden = !open;
        this.layoutToggle.setAttribute('aria-expanded', String(open));
        // Give the spacebar back to PTT as soon as the menu closes.
        if (!open && this._isInLayoutPicker()) document.activeElement.blur();
    }

    _isInLayoutPicker() {
        const active = document.activeElement;
        return Boolean(active && this.layoutPicker && this.layoutPicker.contains(active));
    }

    _onDocumentClick(e) {
        if (!this.layoutMenu || this.layoutMenu.hidden) return;
        if (!this.layoutPicker.contains(e.target)) this._toggleLayoutMenu(false);
    }

    // ---------------------------------------------------------------
    //  Global event binding
    // ---------------------------------------------------------------

    _bindGlobalEvents() {
        document.addEventListener('keydown', this._onKeyDown);
        document.addEventListener('keyup', this._onKeyUp);
        document.addEventListener('click', this._onDocumentClick);
        window.addEventListener('beforeunload', this._onBeforeUnload);
    }

    _unbindGlobalEvents() {
        document.removeEventListener('keydown', this._onKeyDown);
        document.removeEventListener('keyup', this._onKeyUp);
        document.removeEventListener('click', this._onDocumentClick);
        window.removeEventListener('beforeunload', this._onBeforeUnload);
    }

    _onKeyDown(e) {
        if (e.code === 'Escape' && this.layoutMenu && !this.layoutMenu.hidden) {
            this._toggleLayoutMenu(false);
            return;
        }
        if (e.code !== 'Space') return;
        // In the layout menu the spacebar picks an option; it must not transmit.
        if (this._isInLayoutPicker()) return;

        const active = document.activeElement;
        const tag = active ? active.tagName : '';
        // The node field only holds digits, so keeping focus there after a
        // connect must not leave the spacebar PTT dead. Real text entry still
        // owns the spacebar.
        const isTextEntry = tag === 'TEXTAREA' || tag === 'SELECT'
            || (tag === 'INPUT' && (!active || active.id !== 'node-number'));
        if (isTextEntry) return;

        e.preventDefault();
        if (!e.repeat) {
            this.keyPtt();
        }
    }

    _onKeyUp(e) {
        if (e.code === 'Space') {
            if (this._isInLayoutPicker() && !this.pttActive) return;
            e.preventDefault();
            this.unkeyPtt();
        }
    }

    _onMouseUp() {
        this.unkeyPtt();
    }

    _onBeforeUnload() {
        this.destroy();
    }
}

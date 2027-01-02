<p align="center">
  <img src="docs/assets/img/chilemon-banner.svg" alt="ChileMon Banner">
</p>

<p align="center">
<img src="docs/assets/img/dashboard-main.png" width="900">
</p>

##

<p align="center">
Modern dashboard for monitoring and controlling AllStarLink nodes
</p>

<p align="center">
<img src="https://img.shields.io/badge/version-0.8.1-brightgreen">
<img src="https://img.shields.io/badge/php-8.2+-blue">
<img src="https://img.shields.io/badge/database-SQLite-green">
<img src="https://img.shields.io/badge/ASL3-compatible-green">
<img alt="Static Badge" src="https://img.shields.io/badge/Bootstrap-5-purple">
<img alt="Static Badge" src="https://img.shields.io/badge/Java-Script-EFD81C">
<img alt="Static Badge" src="https://img.shields.io/badge/License-MIT-blue">
</p>

#
# 
<p align="center">
  <img src="docs/assets/img/chile-flag-brush.png" alt="ChileMon Banner" style="width:130px; height:auto;">
</p>

A modern dashboard for monitoring and controlling **AllStarLink (ASL3)** nodes. ChileMon was created as a modern alternative inspired by **Supermon**, designed to provide a clearer, more modular, and easier-to-install interface for AllStar node operators.

The goal of the project is to provide a simple and secure tool to view and control the activity of an AllStarLink node from a web browser.

## 🌐 Languages

🇪🇸 Spanish documentation: `README_ES.md`  
🇬🇧 English documentation: `README.md`

---

# 📡 What is ChileMon?

ChileMon is a web application that allows you to:

- monitor connected nodes
- connect remote nodes
- disconnect nodes
- visualize the linked node network
- review node statistics
- manage favorite nodes
- view recent activity

All from a modern web interface.

---

# ✨ Main Features

ChileMon currently includes:

- Web dashboard for AllStarLink node monitoring
- Remote node connection and disconnection
- Real-time visualization of connected nodes
- Node statistics obtained from Asterisk
- Linked node network in the main table: direct nodes and nodes visible through them
- Favorite node management
- Recent activity logging
- Secure command execution through a wrapper
- Automatic installer for ASL3 systems
- **User authentication system with roles** (admin/user)
- **Admin panel** for user management and system information
- **Health check endpoint** (`/api/health.php`)
- **Rate limiting** on the API endpoints that query or control the node
- **Node whitelist** for connect/disconnect control
- **CSRF protection** on all forms
- **Browser Push-to-Talk (PTT)** — Talk from the dashboard through the Windows Companion, with a floating or docked PTT button
- **Android Companion** — Listen, transmit and link nodes from the phone; paired with a QR code, available in Spanish and English
- **Transmission safeguards** — The bridge releases the PTT if the phone that is transmitting disconnects or stops sending audio, and limits each transmission to 3 minutes
- **Update notice** — The dashboard announces new versions and an administrator applies them from there
- **Bridge IAX2 Direction Reversal** — Robust IAX2 server mode for ASL3 compatibility
- **🗺️ Installation Map** — Opt-in community map showing all ChileMon nodes (Leaflet + OpenStreetMap)
- **Interactive Map Picker** — Click-to-set coordinates in registration modal with draggable marker
- **Address Geocoding** — Type an address and the map auto-positions via Nominatim (OpenStreetMap), restricted to the selected country of origin
- **Cross-Origin Registration** — Agent nodes register on the hub without pre-existing session
- **Station Weather** — Local forecast, estimated antenna risk and HF propagation (Open-Meteo + NOAA SWPC)

---

# 🧠 Project Philosophy

ChileMon was designed with the following principles:

- **Do not interfere with AllStarLink**
- **Change as little as possible in Asterisk**
- **Do not replace Supermon**
- **Be a modular tool**
- **Be easy to install**
- **Be secure**

ChileMon works as an **additional module**. During installation it adds its own sections to files in `/etc/asterisk` (audio bridge and Companions) and restarts Asterisk; the uninstaller removes those sections.

---

# 🏗 Architecture

ChileMon is built using simple and robust technologies.

### Backend

- PHP 8.2+
- SQLite

### Frontend

- Bootstrap 5
- JavaScript
- AJAX

### Server

- Apache

### Audio

- **Audio bridge** (`chilemon-webrtc` service, Python 3.11+): WebSocket on port 9091 for the Android app, IAX2 towards Asterisk
- **Windows Companion** (Python 3.11+): audio for the browser PTT, IAX2 directly to Asterisk

---

# 🔐 Security

ChileMon **does not execute Asterisk commands directly from PHP**.

Instead, it uses a secure wrapper:

```
/usr/local/bin/chilemon-rpt
```

This wrapper allows only specific commands to be executed:

 - `nodes` and `stats`: read the node status
 - `connect` and `disconnect`: link or unlink a node
 - `git-fetch`, `git-compare` and `git-pull`: check for and apply ChileMon updates
 - `sys-restart-webrtc` and `sys-reload-apache`: apply an update to the running services

Node numbers must be digits only. Powering off the machine or restarting Asterisk is not available from the web.

The commands are executed through a restricted sudo rule for the user:

```
www-data
```

This prevents arbitrary command execution on the system.

### Additional security features

- **User roles**: Admin and regular user roles. Only admin users can open the admin panel (`/admin.php`) and connect or disconnect nodes
- **Rate limiting**: Reusable middleware limits the API endpoints that query or control the node
- **CSRF Protection**: Every form includes a per-session CSRF token validated with timing-safe comparison
- **Session hardening**: Strict mode, HTTP-only cookies, SameSite=Lax, inactivity timeout
- **Node whitelist**: Restrict which nodes can be connected/disconnected through the dashboard
- **Health check**: Public endpoint for monitoring (`/api/health.php`)
- **No hardcoded credentials**: All secrets come from environment or `config/local.php`

---

## ⚙ How ChileMon Works

ChileMon obtains node information by running Asterisk rpt commands.

Example:

```bash
sudo -u www-data sudo -n chilemon-rpt nodes 494780
```

The output is processed by the service:

```
app/Services/AslRptService.php
```

This service interprets the Asterisk output and extracts information such as:

 - connected nodes
 - node status
 - system statistics

The processed data is then displayed on the web dashboard.

---

## 🖥 Dashboard

The main dashboard allows you to view:

 - local node
 - connected nodes
 - system status
 - linked node network
 - recent activity

It also allows you to:

 - connect nodes
 - disconnect nodes
 - manage favorites

### Appearance

The **Appearance** menu in the dashboard header selects the skin and the light/dark mode. Three skins are available: `clasico` (the improved original look), `obsidian` (a cool slate palette with real light and dark modes), and `allstar` (the AllStarLink 3 identity: a green page background with black text in light mode, a dark-gray background in dark mode, and dark-gray surfaces with light text in both modes for tables, dashboard boxes and card titles). The choice is stored in the `chilemon_theme` cookie as `<skin>:<mode>` and rendered by PHP before the page is sent to the browser, so the layout is correct even before JavaScript loads. Existing `chilemon_darkmode` cookies are migrated automatically.

---

## 🔎 ChileMon vs Supermon

Supermon is the classic interface used by many AllStarLink nodes.

ChileMon is inspired by that concept, but introduces a more modern architecture.


| Feature	| Supermon	| ChileMon |
|---|---|---|
| Interface	| Classic HTML	| Modern dashboard |
| Authentication | Basic login | User system |
| Database | No | SQLite |
| Installation | Manual | Automatic installer |
| Architecture | Monolithic | Modular |
| Extensibility | Limited | Designed for expansion |

ChileMon **does not replace Supermon**, but instead offers a modern alternative for node monitoring and control.

---

## 📷 Screenshots

### Dashboard

![Dashboard](docs/assets/img/screenshot01.png)

### Node network

![Network](docs/assets/img/network.png)

Nodes marked `DIRECTO` are linked to the local node; those marked `VISIBLE` are reached through them.

### Light and AllStar themes

![Light theme](docs/assets/img/theme-light.png)

![AllStar theme](docs/assets/img/theme-allstar.png)

### Weather station

![Weather station](docs/assets/img/weather.png)

### Favorites

![Favorites](docs/assets/img/favorites.png)

The favorites modal can download the list as a versioned JSON file and upload it again after a reinstall. Import only adds nodes that are missing: existing favorites are never overwritten or deleted, so restoring onto a machine that already has favorites is safe. Download the file before formatting the Pi and upload it once the new install is running.

---



# 🚀 Installation

ChileMon installs directly on an **ASL3** node. A Debian-based system is recommended (such as the official ASL3 image).

### 📦 One-command install (Recommended)

Copy and paste this command on the Pi. It downloads the repository into `/opt/chilemon` and runs the installer directly in your SSH session:

```bash
curl -fsSL https://raw.githubusercontent.com/gismodes37/Chilemon/main/install/bootstrap.sh -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh
```

In a **NEW** installation the installer asks a few questions, each one **pre-filled with an auto-detected default**: press `Enter` to accept it, or type your own value.

- **Node number** — detected from `/etc/asterisk/rpt.conf`.
- **Server (access URL)** — detected from the hostname; change it if you open the dashboard from another name or IP.
- **Header text** — the short description shown in the dashboard header.
- **Community map hub URL** — press `Enter` to keep the default if you don't have a Hub.
- **Web user and password** — chosen by you in step 14 (`bin/install.php`).
- The **AMI credentials are never asked for**: the installer reads them from `/etc/asterisk/manager.conf`.

> **Did the SSH connection drop during the install?** Reconnect and run the same command again. The installer is an idempotent step sequence that detects NEW vs UPDATE by itself, so re-running it resumes safely instead of starting over.
>
> The complete record of a finished run is always on disk, without terminal colors, at `/opt/chilemon/logs/install-summary.txt` — read it any time with `sudo cat /opt/chilemon/logs/install-summary.txt`. The **last block printed by the installer is the access data** (address, web user, generated password), so it is also what you see right after reconnecting.

**Optional flags** — override any detected default instead of being prompted (each omitted flag keeps its detected value):

```bash
sudo bash /tmp/bootstrap.sh \
  --node 494781 \
  --host 192.168.1.100 \
  --tagline "Mi oficina" \
  --hub-url https://mi-mapa.com
```

**What the installer prints last.** A finished run ends with this block — the access data survives a panel that does not scroll:

```
================================================================
 ACCESO A CHILEMON
================================================================
 Abra esta dirección en el navegador:
 http://192.168.1.100/chilemon

 Usuario web         : admin
 Contraseña web      : S3cret-Pass-123
 Guárdela ahora: no se vuelve a mostrar.
 Nodo ASL local      : 494781
 Usuario AMI         : admin

 Resumen en disco    : /opt/chilemon/logs/install-summary.txt
 Para leerlo         : sudo cat /opt/chilemon/logs/install-summary.txt
 Actualizar          : desde el dashboard (badge de actualización)
================================================================
```

Manual alternative (only if `git` is already installed):

```bash
sudo git clone https://github.com/gismodes37/Chilemon.git /opt/chilemon
cd /opt/chilemon && sudo bash install/install_chilemon.sh
```

The installer runs **14 steps**:
1. Validate repository structure
2. Install base dependencies (git, Apache, PHP with SQLite/curl/mbstring, Python 3, sudo)
3. Ask for node data with detected defaults (NEW) or read existing config (UPDATE)
4. Prepare directories and permissions
5. Harden repository permissions for dashboard updates
6. Generate local config (NEW) or preserve existing (UPDATE)
7. Configure ASL3 Asterisk modules
8. Configure Asterisk for WebRTC (IAX2 + rpt.conf phonelogin)
9. Install the secure wrapper and sudoers rule
10. Configure Apache alias
11. Enable the Apache WebSocket proxy
12. Validate PHP modules and initialize the database
13. **Install the audio bridge** (Android app — aiohttp, aiortc, websockets, systemd service)
14. Create the admin user (NEW) or run installation verification (UPDATE)

> ⚠️ **NEW installation**: The installer auto-detects the node number from `/etc/asterisk/rpt.conf` and the AMI credentials from `/etc/asterisk/manager.conf` — it never asks for the AMI password. It then asks four questions, each pre-filled with its detected default: node number, server (access URL), header text and the community-map hub URL. Press `Enter` to accept a default or type to override it. The web user and password are chosen by you in step 14.

> 💡 **UPDATE (existing system)**: If `config/local.php` already exists, the installer skips the prompts, preserves your configuration and only adds what is missing.

> 🗺️ **Installation Map (optional)**: During a NEW installation you will be asked for a **hub URL**. If you have a ChileMon Hub instance, enter its URL (e.g. `http://192.168.0.111`) to register on the community map. Otherwise just press Enter.

> 🎯 **Audio bridge**: The bridge used by the Android app is installed automatically in step 13. The browser PTT uses the Windows Companion, described below. Its IAX2 and WebRTC secrets are **generated by the installer** and propagated to `config/local.php`, `iax.conf` and `/etc/default/chilemon-webrtc` — you do not need to edit those files by hand.

After installation, open `http://<your-pi-ip>/chilemon` and log in with the admin user created in step 14.

### 🗑️ Uninstalling

To remove ChileMon from the node — whether for a clean reinstall or because you no longer need it:

```bash
cd /opt/chilemon && sudo bash install/install_chilemon.sh --uninstall
```

The uninstaller **always creates a backup** of modified files in `/opt/chilemon/backups/uninstall-$TIMESTAMP/` before touching anything. It then shows what will be removed and asks for confirmation.

**What it removes:**
- Apache configuration (`chilemon.conf`, `chilemon-websocket.conf`)
- Sudoers rule and secure wrapper
- `chilemon-webrtc` systemd service and its environment file
- `chilemon` service user
- ChileMon sections in Asterisk (`[webrtc-bridge]`, `[companion-app]`, `[radio-companion]`, `phonelogin`, `calltokenoptional`) — only the sections added by ChileMon, never the full files

**What it preserves** (so reinstallation works without reconfiguring anything):
- `config/local.php` (secrets and configuration)
- `data/chilemon.sqlite` (database)
- `logs/`
- Asterisk config files (only ChileMon sections are cleaned)

**Additional flags:**

```bash
# Also remove config, data and logs (fresh install from scratch)
sudo bash install/install_chilemon.sh --uninstall --purge

# Also remove the repository directory (/opt/chilemon)
sudo bash install/install_chilemon.sh --uninstall --remove-repository

# Skip the confirmation prompt (for automation)
sudo bash install/install_chilemon.sh --uninstall --yes
```

> 💡 **To reinstall from scratch**, use `--uninstall --purge`. Without `--purge`, the installer detects the existing `config/local.php` and runs in UPDATE mode instead of a NEW installation.

### 🖥️ Windows companion (browser PTT)

1. In the dashboard, click **Companion App** to download `chilemon-companion-install.bat`.
2. On the Windows PC, double-click that file from Downloads. Requires Python 3.11+ and internet access.
3. The installer downloads the companion source from GitHub, installs `numpy`, `sounddevice` and `aiohttp`, writes the generated config to `%USERPROFILE%\.chilemon\config.toml`, registers logon autostart and starts the companion. The generated `host` is a hint: the Companion verifies the reachable IAX2 endpoint at startup and after an IP change.
4. The dashboard then shows **Companion Connected**. Press **Reconectar** to open the IAX2 call.

> ⚠️ **After reinstalling or formatting the Pi**, the installer generates a new IAX2 companion secret, but the Windows companion keeps its old `config.toml`. Calls then fail with `no NEWACK` and there is no RX/TX audio. Download `chilemon-companion-install.bat` again from the dashboard, double-click it to rewrite `%USERPROFILE%\.chilemon\config.toml`, and restart the companion.

To remove the companion completely — for a clean test or a different PC — run `%USERPROFILE%\.chilemon\src\companion\uninstall-companion.bat`.

### 📱 Android Companion (APK)

Native app that brings radio audio to the phone, as an alternative to the Windows Companion. Version 0.10.0 requires Android 8.0 or later and is available in Spanish and English. It is a thin client for the `/ws` bridge: the Pi keeps doing AMI Originate, IAX2 and audio transcoding.

1. In the dashboard, open the **Companion App** dropdown and pick **Android (APK)**. It downloads `chilemon-companion.apk`.
2. Move the APK to the phone and tap it. If Android asks, enable **"Install unknown apps"**.
3. Open **ChileMon Companion**, grant the **microphone** permission, and tap **Scan the code**.
4. In the dashboard use **Companion App → Android: vincular con QR** and scan the code — with the app's **Scan the code** button or with the **phone camera** (Android opens ChileMon Companion and asks for confirmation): the app saves host + token and connects by itself.
5. Hold **PTT** to transmit; release to listen.

From the app you can also link and unlink nodes (administrators only) and choose where to listen: speaker, earpiece, wired or USB headset, or Bluetooth.

Each transmission is limited to 3 minutes. If the phone loses its network, the node stops transmitting in about 2 seconds. Change the limit with `PTT_MAX_SECONDS` in `/etc/default/chilemon-webrtc`.

The QR carries `chilemon://pair?host=<host>&token=<user:hex>` and is generated by the authenticated dashboard; no token is compiled into the app. If the phone has no camera, the same modal shows **Host** and **Token** with **Copiar** to paste manually.

Audio runs in a foreground service, so it keeps working with the screen off. It requires the `chilemon-webrtc` service running on the Pi.

To uninstall it (for example if it causes a conflict), go to the dashboard's **Settings → Desinstalador de la App Companion → Android**, download the uninstaller APK and open it: it shows the system uninstall dialog.

Full documentation: `docs/android_companion.md`.

---

### ℹ️ Which branch should I use?

`main` is the installable branch. The commands above always use it, so there is no need to choose a branch or a tag manually.

Apply updates from the dashboard: the admin badge starts pulsing when a new commit reaches `main`, and a click opens the confirmation modal. Do not add a cron job or any other automatic `git pull` — it would install commits before the badge can announce them and bypass the confirmation step.

Every release bumps `APP_VERSION` in `config/app.php` (for example `0.8.0` → `0.8.1`). No other file duplicates the version literal; the dashboard, admin page and health endpoint all read that single constant.

---

### 🖥️ Option 3: Virtual Machine with Debian 13 + ASL3 + ChileMon

For a clean, dedicated system without touching your existing installation. Ideal for testing ChileMon in an isolated environment or as a permanent server.

#### 3.1 Create the Virtual Machine
- **VirtualBox**, **Proxmox VE**, or **VMware** — whichever you prefer
- **Guest OS**: Debian 13 (Trixie) — download from [debian.org](https://www.debian.org)
- **Minimum**: 1 CPU, 1 GB RAM, 10 GB disk
- **Network**: Bridged or NAT with port forwarding (TCP 80 for the dashboard, UDP 4569 for IAX2, TCP 9091 for the Android app). Do not expose port 5038 (AMI): ChileMon uses it only inside the node

#### 3.2 Install Debian 13
Follow the standard Debian 13 installation. Recommended: base environment only (no desktop) for maximum ASL3 compatibility.

#### 3.3 Install ASL3
```bash
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y wget
wget https://apt.allstarlink.org/repos/install
sudo bash install
```

#### 3.4 Install ChileMon
```bash
curl -fsSL https://raw.githubusercontent.com/gismodes37/Chilemon/main/install/bootstrap.sh -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh
```
> The installer detects NEW vs UPDATE mode automatically. In NEW mode it asks for the node number, server, header text and map hub URL — each one pre-filled with its detected default, so `Enter` accepts it. AMI credentials are detected from `/etc/asterisk/manager.conf` and never asked for. If the SSH connection drops, reconnect and run the same command again: the installer resumes safely.

#### 3.5 Access the Dashboard
Open `http://<your-vm-ip>/chilemon`. To talk from the browser, install the Windows Companion 🇨🇱

---

 ## 📂 Project Structure


    chilemon/
     │
     ├── android/              ← Companion app and uninstaller (Kotlin)
     ├── app/
     │   ├── Asterisk/         ← AmiClient, AmiService, NodeTracker
     │   ├── Auth/             ← Auth (login, csrf, roles)
     │   ├── Companion/        ← Windows Companion installer payload
     │   ├── Controllers/      ← Dashboard, NodeApi, Map, System
     │   ├── Core/             ← Database, NodeLogger, RateLimiter
     │   ├── Helpers/          ← LanAddress, System
     │   ├── Services/         ← AslRptService, UpdateService, WeatherService
     │   │   └── WebRTCBridge/ ← Python audio bridge (ami_client, iax2, audio, ptt, server)
     │   └── Views/            ← auth/login.view.php
     │
     ├── companion/            ← Windows Companion (Python)
     │
     ├── config/
     │   ├── app.php           ← Bootstrap, version, AMI and security defaults
     │   ├── local.php         (not versioned)
     │   └── database.php
     │
     ├── data/
     │   └── chilemon.sqlite   (not versioned)
     │
     ├── logs/
     │
     ├── public/
     │   ├── index.php         ← Dashboard
     │   ├── login.php
     │   ├── logout.php
     │   ├── admin.php         ← Admin panel (users + system info)
     │   ├── api/
     │   │   ├── health.php    ← Health check endpoint
     │   │   ├── nodes.php
     │   │   ├── stats.php
     │   │   ├── connect.php
     │   │   ├── disconnect.php
     │   │   ├── delete_node.php
     │   │   ├── system_action.php
     │   │   ├── map/          ← Instalación mapa comunitario
     │   │   │   ├── check.php
     │   │   │   ├── register.php
     │   │   │   └── data.php
     │   │   ├── favorites/    ← CRUD favoritos
     │   │   └── ami/          ← AMI status endpoints
     │   └── views/
     │       └── partials/     ← head, header, footer, scripts
     │
     ├── tests/                ← PHPUnit, pytest and Node tests
     ├── install/
     ├── bin/
     ├── phpunit.xml.dist
     ├── README.md
     ├── README_ES.md
     ├── CHANGELOG.md
     ├── LICENSE
     └── .gitignore

---

## 📈 Roadmap

<img alt="Static Badge" src="https://img.shields.io/badge/Version-0.8.1-brightgreen">

**Current release** — Browser PTT with the Windows Companion, Android Companion with audio output selection, transmission safeguards, station weather, AllStar theme, community map and automated tests

<img alt="Static Badge" src="https://img.shields.io/badge/Version-Next-blue">

**Next** — Remote PTT access, HTTPS/WSS, multi-user sessions, production image

<img alt="Static Badge" src="https://img.shields.io/badge/Version-1.0-green">

**Stable release** — Production-ready, full documentation, community tested

---

# 📦 Releases

Full history (in Spanish): [CHANGELOG.md](CHANGELOG.md).

## v0.8.1
- **The node no longer stays on the air**: the PTT is released if whoever is transmitting disconnects, and a phone without network stops transmitting in about 2 seconds
- **3-minute limit** per transmission from the Android app
- A second phone no longer cuts the first one's transmission

## v0.8.0
- **Android Companion 0.10.0**: choose speaker, earpiece, wired or USB headset, or Bluetooth; Spanish and English
- **Floating or docked PTT** in the dashboard
- The Android pairing QR delivers the node's fixed address

## v0.7.0
- **Android Companion**: new design, working transmission, and a call that reopens by itself if the link with Asterisk is lost
- Android and the Windows Companion work at the same time

## v0.6.0
- **Station weather**: forecast, estimated antenna risk and HF propagation
- **AllStar theme**, in light and dark modes
- Community map hub moved to `https://hub.chilemon.app`
- CSRF token required to connect and disconnect nodes

## v0.5.x
- **Android Companion**: first versions, downloaded from the node itself, with QR pairing and node linking

## v0.4.0
- **WebRTC Audio Bridge**: Browser-based Push-to-Talk (PTT) via Python bridge — WebRTC audio from dashboard to Asterisk IAX2
- **Bridge IAX2 Reversal**: Bridge now acts as IAX2 server; Asterisk calls it via AMI Originate (fixes ASL3 callno=0 filter)
- **AMI Client**: New async TCP client for Asterisk Manager Interface with reconnect and exponential backoff
- **DTMF Support**: In-call DTMF for keying/unkeying ASL nodes (immediate, not future)
- **Security overhaul**: Removed hardcoded AMI credentials, forced local.php configuration, SRI in all CDN links
- **Rate limiting**: Reusable RateLimiter middleware applied to all API endpoints (12+ endpoints)
- **User roles**: Admin/user system with access control on sensitive actions
- **CSRF Protection**: Per-session tokens with timing-safe validation on all forms
- **Admin panel**: New `/admin.php` with user management (create/delete/promote) and system information
- **Health check**: New `/api/health.php` endpoint (30 req/min rate limit, degraded mode on DB failure)
- **Node whitelist**: Configurable list of allowed nodes for connect/disconnect
- **Quality**: `declare(strict_types=1)` added to 13 files, require_once unified to ROOT_PATH
- **PHPUnit scaffold**: `phpunit.xml.dist` + test directory with Auth and infrastructure tests

## v0.3.1
- **Local Environment (Docker)**: Full support for local development using Docker Compose.
- **Command Mock**: Simulator script to emulate RX/TX activity in local environments.

## v0.3.0
- **Full Favorites Integration**: Star icon and alias display in the dashboard.
- **Quick Toggle Button**: Manage favorites directly from the node table.
- **Simplified Installer**: New faster one-block installation process.

## v0.2.x
- **Real-time monitoring**: Dynamic RX (green) and TX (red) indicators.
- **EchoLink Support**: Automatic identification of EchoLink connections.
- **Wrapper v0.2.3**: Security improvements and parameter cleaning.

## v0.1.0 (Legacy)

First functional release of ChileMon.

Includes:

 - Operational dashboard
 - Node connection and disconnection
 - Node network visualization
 - Favorites management
 - Recent activity
 - Automatic installer
 - AllStarLink integration

 ---

 ## ❤️ Support ChileMon

ChileMon is an independent project developed for the **amateur radio** and **AllStarLink** community. If this project is useful to you, you can support its development with a **voluntary donation**.

### What do donations help with?

ChileMon is developed independently. Donations help sustain the project and allow it to continue improving.

- Continuous dashboard development
- Testing on real AllStarLink nodes
- Security and stability improvements
- Project documentation and website
- Maintenance and future evolution

### Ways to support

- **PayPal:** [Support Chilemon](https://www.paypal.com/ncp/payment/J56JZF5CPRBVG)
- **GitHub Sponsors:** [gismodes37](https://github.com/sponsors/gismodes37)

You can also support the project by contributing code, reporting bugs, or testing ChileMon on real nodes.

> ChileMon is a community project for amateur radio operators. Donations are completely voluntary and help sustain the development of the project.

---


 ## 🛟 Support

Troubleshooting, frequent questions and how to report a bug: [support guide](docs/soporte.md) (in Spanish).

---

 ## 🤝 Contributions

Contributions are welcome.

If you would like to collaborate:

 1. Fork the repository
 2. Create a new branch
 3. Submit a pull request

 ---

 ## 📄 License

ChileMon is distributed under the MIT

<img alt="Static Badge" src="https://img.shields.io/badge/License-MIT-blue">

---


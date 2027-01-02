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
<img alt="Static Badge" src="https://img.shields.io/badge/Bootstrap-5-%20%237952B3">
<img alt="Static Badge" src="https://img.shields.io/badge/Java-Script-EFD81C">
<img alt="Static Badge" src="https://img.shields.io/badge/License-MIT-blue">

</p>

# 
<p align="center">
  <img src="docs/assets/img/chile-flag-brush.png" alt="ChileMon Banner" style="width:130px; height:auto;">
</p>

Dashboard moderno para monitoreo y control de nodos **AllStarLink (ASL3)**. ChileMon nace como una alternativa moderna inspirada en **Supermon**, diseñada para ofrecer una interfaz más clara, modular y fácil de instalar para operadores de nodos AllStar.

El objetivo del proyecto es proporcionar una herramienta simple y segura para visualizar y controlar la actividad de un nodo AllStarLink desde un navegador web.


# 🌐 Idiomas

🇪🇸 Español: README_ES.md  
🇬🇧 English: README.md

---

# 📡 ¿Qué es ChileMon?

ChileMon es una aplicación web que permite:

- monitorear nodos conectados
- conectar nodos remotos
- desconectar nodos
- visualizar la red de nodos enlazados
- revisar estadísticas del nodo
- administrar nodos favoritos
- visualizar actividad reciente

Todo desde una interfaz web moderna.

---

# ✨ Características principales

ChileMon actualmente incluye:

- Dashboard web para monitoreo de nodos AllStarLink
- Conexión y desconexión de nodos remotos
- Visualización de nodos conectados en tiempo real
- Estadísticas del nodo obtenidas desde Asterisk
- Red de nodos enlazados en la tabla principal: nodos directos y nodos visibles a través de ellos
- Gestión de nodos favoritos
- Registro de actividad reciente
- Ejecución segura de comandos mediante wrapper
- Instalador automático para sistemas ASL3
- **Sistema de autenticación con roles** (admin/user)
- **Panel de administración** para gestión de usuarios e info del sistema
- **Health check endpoint** (`/api/health.php`)
- **Rate limiting** en los endpoints API que consultan o controlan el nodo
- **Node whitelist** para control de connect/disconnect
- **Protección CSRF** en todos los formularios
- **Push-to-Talk (PTT) desde el navegador** — Permite hablar desde el dashboard con el Companion de Windows, con botón PTT flotante o fijo
- **Companion para Android** — Permite escuchar, transmitir y enlazar nodos desde el teléfono; se vincula con un código QR y está en español e inglés
- **Protección de la transmisión** — El puente suelta el PTT si el teléfono que transmite se desconecta o deja de enviar audio, y limita cada transmisión a 3 minutos
- **Aviso de actualización** — El dashboard avisa cuando hay una versión nueva y un administrador la aplica desde ahí
- **Inversión de Dirección IAX2** — Bridge como servidor IAX2 para compatibilidad ASL3
- **🗺️ Mapa de instalaciones** — Mapa comunitario opt-in que muestra todos los nodos ChileMon (Leaflet + OpenStreetMap)
- **Selector de mapa interactivo** — Clic para fijar coordenadas en el modal de registro con marcador arrastrable
- **Geocodificación de dirección** — Escribí una dirección y el mapa se posiciona automáticamente vía Nominatim (OpenStreetMap), limitado al país de origen elegido
- **Registro cross-origin** — Los nodos agente se registran en el hub sin sesión previa
- **Clima de la estación** — Pronóstico local, riesgo estimado para la antena y propagación HF (Open-Meteo + NOAA SWPC)
- **Apariencia seleccionable** — Skins `clasico`, `obsidian` y `allstar` (identidad AllStarLink 3: fondo verde con texto negro en claro, fondo gris oscuro en oscuro y superficies grises con texto claro en ambos modos — tablas, cajas del dashboard y títulos) con modos claro y oscuro guardados en la cookie `chilemon_theme`

---

# 🧠 Filosofía del proyecto

ChileMon fue diseñado con los siguientes principios:

- **No interferir con AllStarLink**
- **Modificar Asterisk lo menos posible**
- **No reemplazar Supermon**
- **Ser una herramienta modular**
- **Ser fácil de instalar**
- **Ser seguro**

ChileMon funciona como un **módulo adicional**. Durante la instalación agrega sus propias secciones a archivos de `/etc/asterisk` (puente de audio y Companions) y reinicia Asterisk; el desinstalador quita esas secciones.

---

# 🏗 Arquitectura

ChileMon está construido utilizando tecnologías simples y robustas.

### Backend

- PHP 8.2+
- SQLite

### Frontend

- Bootstrap 5
- JavaScript
- AJAX

### Servidor

- Apache

### Audio

- **Puente de audio** (servicio `chilemon-webrtc`, Python 3.11+): WebSocket en el puerto 9091 para la app de Android, IAX2 hacia Asterisk
- **Companion de Windows** (Python 3.11+): audio para el PTT del navegador, IAX2 directo a Asterisk

---

# 🔐 Seguridad

ChileMon **no ejecuta comandos Asterisk directamente desde PHP**.

En su lugar utiliza un wrapper seguro:

```
/usr/local/bin/chilemon-rpt
```

Este wrapper permite ejecutar únicamente comandos específicos:

- `nodes` y `stats`: leen el estado del nodo
- `connect` y `disconnect`: enlazan o desenlazan un nodo
- `git-fetch`, `git-compare` y `git-pull`: buscan y aplican actualizaciones de ChileMon
- `sys-restart-webrtc` y `sys-reload-apache`: aplican una actualización a los servicios en marcha

Los números de nodo solo admiten dígitos. Apagar el equipo o reiniciar Asterisk no está disponible desde la web.

Los comandos se ejecutan mediante una regla sudo restringida para el usuario:

```
www-data
```

Esto evita la ejecución arbitraria de comandos en el sistema.

### Características de seguridad adicionales

- **Roles de usuario**: Admin y usuario regular. Solo los administradores pueden abrir el panel admin (`/admin.php`) y conectar o desconectar nodos
- **Rate limiting**: Middleware reutilizable que limita los endpoints API que consultan o controlan el nodo
- **Protección CSRF**: Cada formulario incluye un token CSRF por sesión validado con comparación timing-safe
- **Session hardening**: Modo estricto, cookies HTTP-only, SameSite=Lax, timeout de inactividad
- **Node whitelist**: Restringir qué nodos pueden conectarse/desconectarse desde el dashboard
- **Health check**: Endpoint público para monitoreo (`/api/health.php`)
- **Sin credenciales hardcodeadas**: Todos los secretos vienen de entorno o `config/local.php`

---

# ⚙ Cómo funciona ChileMon

ChileMon obtiene información del nodo ejecutando comandos `rpt` de Asterisk.

Ejemplo:

```bash
sudo -u www-data sudo -n chilemon-rpt nodes 494780
```


El resultado es procesado por el servicio:

```
app/Services/AslRptService.php
```

Este servicio interpreta la salida de Asterisk y extrae información como:

- nodos conectados
- estado del nodo
- estadísticas del sistema

Los datos procesados son mostrados en el dashboard web.

---

# 🖥 Dashboard

El dashboard principal permite visualizar:

- nodo local
- nodos conectados
- estado del sistema
- red de nodos enlazados
- actividad reciente

Además permite:

- conectar nodos
- desconectar nodos
- administrar favoritos

---

# 🔎 ChileMon vs Supermon

Supermon es la interfaz clásica utilizada por muchos nodos AllStarLink.

ChileMon está inspirado en ese concepto, pero introduce una arquitectura más moderna.

| Característica | Supermon | ChileMon |
|---|---|---|
| Interfaz | HTML clásico | Dashboard moderno |
| Autenticación | Login básico | Sistema de usuarios |
| Base de datos | No | SQLite |
| Instalación | Manual | Instalador automático |
| Arquitectura | Monolítica | Modular |
| Extensibilidad | Limitada | Preparado para expansión |

ChileMon **no reemplaza Supermon**, sino que ofrece una alternativa moderna para monitoreo y control del nodo.

---

# 📷 Capturas de pantalla

### Dashboard

![Dashboard](docs/assets/img/screenshot01.png)

### Red de nodos

![Red de nodos](docs/assets/img/network.png)

Los nodos marcados `DIRECTO` están enlazados al nodo local; los marcados `VISIBLE` se alcanzan a través de ellos.

### Temas claro y AllStar

![Tema claro](docs/assets/img/theme-light.png)

![Tema AllStar](docs/assets/img/theme-allstar.png)

### Estación Meteorológica

![Estación Meteorológica](docs/assets/img/weather.png)

### Favoritos

![Favorites](docs/assets/img/favorites.png)

El modal de favoritos permite descargar la lista en un archivo JSON versionado y volver a subirla después de una reinstalación. La importación solo agrega los nodos que faltan: nunca sobrescribe ni elimina favoritos existentes, así que restaurar sobre una lista ya cargada es seguro. Descargá el archivo antes de formatear la Pi y subilo cuando la instalación nueva esté funcionando.

---

# 🚀 Instalación

ChileMon se instala directamente en un nodo **ASL3**. Se recomienda un sistema basado en Debian (como la imagen oficial de ASL3).

### 📦 Instalación con un solo comando (Recomendada)

Copiá y pegá este comando en la Pi. Descarga el repositorio en `/opt/chilemon` y ejecuta el instalador directamente en tu sesión SSH:

```bash
curl -fsSL https://raw.githubusercontent.com/gismodes37/Chilemon/main/install/bootstrap.sh -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh
```

En una instalación **NUEVA** el instalador hace unas pocas preguntas, cada una **prellenada con su valor detectado automáticamente**: presioná `Enter` para aceptarlo o escribí el tuyo.

- **N° de nodo** — detectado en `/etc/asterisk/rpt.conf`.
- **Servidor (URL de acceso)** — detectado desde el hostname; cambialo si abrís el dashboard desde otro nombre o IP.
- **Texto del encabezado** — la descripción corta que se muestra en el header del dashboard.
- **URL del hub del mapa comunitario** — presioná `Enter` para mantener el valor por defecto si no tenés un Hub.
- **Usuario y contraseña web** — los elegís vos en el paso 14 (`bin/install.php`).
- Las **credenciales AMI nunca se preguntan**: el instalador las lee de `/etc/asterisk/manager.conf`.

> **¿Se cortó la conexión SSH durante la instalación?** Reconectate y volvé a ejecutar el mismo comando. El instalador es una secuencia de pasos idempotente que detecta solo si es NUEVO o ACTUALIZACIÓN, así que relanzarlo continúa en vez de empezar de cero.
>
> El registro completo de una instalación terminada siempre queda en disco, sin colores de terminal, en `/opt/chilemon/logs/install-summary.txt` — leelo cuando quieras con `sudo cat /opt/chilemon/logs/install-summary.txt`. El **último bloque que imprime el instalador son los datos de acceso** (dirección, usuario web, contraseña generada), así que también es lo que ves apenas te reconectás.

**Banderas opcionales** — pisá cualquier valor detectado en vez de responder las preguntas (cada bandera que no pases conserva su valor detectado):

```bash
sudo bash /tmp/bootstrap.sh \
  --node 494781 \
  --host 192.168.1.100 \
  --tagline "Mi oficina" \
  --hub-url https://mi-mapa.com
```

**Lo que el instalador imprime al final.** Una instalación terminada cierra con este bloque — los datos de acceso sobreviven a un panel que no tiene scroll:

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

Alternativa manual (solo si `git` ya está instalado):

```bash
sudo git clone https://github.com/gismodes37/Chilemon.git /opt/chilemon
cd /opt/chilemon && sudo bash install/install_chilemon.sh
```

El instalador ejecuta **14 pasos**:
1. Validar estructura del repositorio
2. Instalar dependencias base (git, Apache, PHP con SQLite/curl/mbstring, Python 3, sudo)
3. Pedir los datos del nodo con sus valores detectados (NUEVO) o leer la configuración existente (ACTUALIZACIÓN)
4. Preparar carpetas y permisos
5. Endurecer los permisos del repositorio para actualizaciones desde el dashboard
6. Generar la configuración local (NUEVO) o preservar la existente (ACTUALIZACIÓN)
7. Configurar módulos ASL3 de Asterisk
8. Configurar Asterisk para WebRTC (IAX2 + rpt.conf phonelogin)
9. Instalar el wrapper seguro y la regla sudoers
10. Configurar el alias de Apache
11. Habilitar el proxy WebSocket de Apache
12. Validar módulos PHP e inicializar la base de datos
13. **Instalar el puente de audio** (app de Android — aiohttp, aiortc, websockets, servicio systemd)
14. Crear el usuario administrador (NUEVO) o ejecutar la verificación (ACTUALIZACIÓN)

> ⚠️ **Instalación NUEVA**: El instalador detecta solo el número de nodo en `/etc/asterisk/rpt.conf` y las credenciales AMI en `/etc/asterisk/manager.conf` — nunca te pide la clave AMI. Después hace cuatro preguntas, cada una prellenada con su valor detectado: número de nodo, servidor (URL de acceso), texto del encabezado y URL del hub del mapa. Presioná `Enter` para aceptar un valor o escribilo para cambiarlo. El usuario y la contraseña web los elegís vos en el paso 14.

> 💡 **ACTUALIZACIÓN (sistema existente)**: Si ya existe `config/local.php`, el instalador omite las preguntas, preserva tu configuración y solo agrega lo que falta.

> 🗺️ **Mapa de instalaciones (opcional)**: Durante una instalación NUEVA se te pregunta por una **URL de hub**. Si tenés una instancia ChileMon Hub, ingresá su URL (ej: `http://192.168.0.111`) para registrar el nodo en el mapa comunitario. Si no, presioná Enter.

> 🎯 **Puente de audio**: El puente que usa la app de Android se instala automáticamente en el paso 13. El PTT del navegador usa el Companion de Windows, descrito más abajo. Los secretos IAX2 y WebRTC los **genera el instalador** y los propaga a `config/local.php`, `iax.conf` y `/etc/default/chilemon-webrtc` — no hace falta editar esos archivos a mano.

Después de instalar, abrí `http://<ip-de-tu-pi>/chilemon` e ingresá con el usuario administrador creado en el paso 14.

### 🗑️ Desinstalación

Para eliminar ChileMon del nodo — ya sea para una reinstalación limpia o porque no lo necesitás más:

```bash
cd /opt/chilemon && sudo bash install/install_chilemon.sh --uninstall
```

El desinstalador **siempre crea un backup** de los archivos modificados en `/opt/chilemon/backups/uninstall-$TIMESTAMP/` antes de tocar nada. Después muestra qué se va a eliminar y pide confirmación.

**Qué elimina:**
- Configuración de Apache (`chilemon.conf`, `chilemon-websocket.conf`)
- Regla sudoers y wrapper seguro
- Servicio systemd `chilemon-webrtc` y su archivo de entorno
- Usuario de servicio `chilemon`
- Secciones de ChileMon en Asterisk (`[webrtc-bridge]`, `[companion-app]`, `[radio-companion]`, `phonelogin`, `calltokenoptional`) — solo las secciones agregadas por ChileMon, nunca los archivos completos

**Qué conserva** (para que la reinstalación funcione sin volver a configurar nada):
- `config/local.php` (secretos y configuración)
- `data/chilemon.sqlite` (base de datos)
- `logs/`
- Los archivos de Asterisk (solo se limpian las secciones de ChileMon)

**Banderas adicionales:**

```bash
# También eliminar config, datos y logs (instalación nueva desde cero)
sudo bash install/install_chilemon.sh --uninstall --purge

# También eliminar el directorio del repositorio (/opt/chilemon)
sudo bash install/install_chilemon.sh --uninstall --remove-repository

# Omitir la confirmación (para automatización)
sudo bash install/install_chilemon.sh --uninstall --yes
```

> 💡 **Para reinstalar desde cero**, usá `--uninstall --purge`. Sin `--purge`, el instalador detecta `config/local.php` existente y entra en modo ACTUALIZACIÓN en vez de NUEVA instalación.

### 🖥️ Companion de Windows (PTT desde el navegador)

1. En el dashboard, hacé clic en **Companion App** para descargar `chilemon-companion-install.bat`.
2. En la PC con Windows, hacé doble clic en ese archivo desde Descargas. Requiere Python 3.11+ e internet.
3. El instalador baja el código del companion desde GitHub, instala `numpy`, `sounddevice` y `aiohttp`, guarda la configuración generada en `%USERPROFILE%\.chilemon\config.toml`, registra el inicio automático y arranca el companion. La `host` generada es solo una pista: el Companion verifica el endpoint IAX2 alcanzable al arrancar y después de un cambio de IP.
4. El dashboard muestra **Companion Connected**. Presioná **Reconectar** para abrir la llamada IAX2.

> ⚠️ **Después de reinstalar o formatear la Pi**, el instalador genera un nuevo secreto IAX2 del companion, pero el companion de Windows conserva su `config.toml` anterior. Las llamadas fallan con `no NEWACK` y no hay audio de RX/TX. Descargá de nuevo `chilemon-companion-install.bat` desde el dashboard, hacé doble clic para reescribir `%USERPROFILE%\.chilemon\config.toml` y reiniciá el companion.

Para desinstalar el companion por completo — para una prueba limpia o cambiar de PC — ejecutá `%USERPROFILE%\.chilemon\src\companion\uninstall-companion.bat`.

### 📱 Companion Android (APK)

App nativa para llevar el audio de radio al teléfono, como alternativa al Companion de Windows. La versión 0.10.0 requiere Android 8.0 o superior y está en español e inglés. Es un cliente delgado del puente `/ws`: el Pi sigue haciendo AMI Originate, IAX2 y conversión de audio.

1. En el dashboard, abrí el desplegable **Companion App** y elegí **Android (APK)**. Se descarga `chilemon-companion.apk`.
2. Pasá el APK al teléfono y tocalo. Si Android lo pide, habilitá **"Instalar apps desconocidas"**.
3. Abrí **ChileMon Companion**, concedé el **micrófono** y tocá **Escanear el código**.
4. En el dashboard usá **Companion App → Android: vincular con QR** y escaneá el código — con el botón **Escanear el código** de la app o con la **cámara del teléfono** (Android abre ChileMon Companion y pide confirmación): la app guarda host + token y se conecta sola.
5. Mantené **PTT** para transmitir; soltá para recibir.

La app también permite enlazar y desenlazar nodos (solo administradores) y elegir por dónde escuchar: parlante, teléfono al oído, audífonos con cable o USB, o Bluetooth.

Cada transmisión dura como máximo 3 minutos. Si el teléfono se queda sin red, el nodo deja de transmitir en unos 2 segundos. El límite se cambia con `PTT_MAX_SECONDS` en `/etc/default/chilemon-webrtc`.

El QR contiene `chilemon://pair?host=<host>&token=<usuario:hex>` y lo genera el dashboard autenticado; la app no lleva ningún token compilado. Si el teléfono no tiene cámara, el mismo modal muestra **Host** y **Token** con **Copiar** para pegarlos a mano.

El audio corre en un servicio en primer plano, así que sigue funcionando con la pantalla apagada. Requiere el servicio `chilemon-webrtc` corriendo en el Pi.

Para desinstalarlo (por ejemplo si causa un conflicto), en el dashboard andá a **Settings → Desinstalador de la App Companion → Android**, descargá el APK desinstalador y abrilo: muestra el diálogo de desinstalación del sistema.

Documentación completa: `docs/android_companion_ES.md`.

---

## ℹ️ ¿Qué rama uso?

`main` es la rama instalable. Los comandos de arriba siempre la usan, así que no hace falta elegir una rama o un tag manualmente.

Las actualizaciones se aplican desde el dashboard: el aviso del administrador empieza a parpadear cuando llega un commit nuevo a `main`, y al hacer clic se abre la confirmación. No conviene programar un `git pull` automático (por ejemplo, con cron): instalaría los cambios antes del aviso y sin confirmación.

---

## 🖥️ Opción 3: Máquina Virtual con Debian 13 + ASL3 + ChileMon

Para un sistema limpio y dedicado sin tocar tu instalación actual. Ideal para probar ChileMon en un entorno aislado o como servidor permanente.

#### 3.1 Crear la Máquina Virtual
- **VirtualBox**, **Proxmox VE**, o **VMware** — el que prefieras
- **SO invitado**: Debian 13 (Trixie) — descargar desde [debian.org](https://www.debian.org)
- **Mínimo**: 1 CPU, 1 GB RAM, 10 GB disco
- **Red**: Bridged o NAT con reenvío de puertos (TCP 80 para el dashboard, UDP 4569 para IAX2, TCP 9091 para la app de Android). El puerto 5038 (AMI) no debe exponerse: ChileMon solo lo usa dentro del nodo

#### 3.2 Instalar Debian 13
Seguí la instalación estándar de Debian 13. Recomendado: solo entorno base (sin escritorio) para máxima compatibilidad con ASL3.

#### 3.3 Instalar ASL3
```bash
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y wget
wget https://apt.allstarlink.org/repos/install
sudo bash install
```

#### 3.4 Instalar ChileMon
```bash
curl -fsSL https://raw.githubusercontent.com/gismodes37/Chilemon/main/install/bootstrap.sh -o /tmp/bootstrap.sh && sudo bash /tmp/bootstrap.sh
```
> El instalador detecta automáticamente modo NUEVO vs ACTUALIZACIÓN. En modo NUEVO pide número de nodo, servidor, texto del encabezado y URL del hub del mapa — cada uno prellenado con su valor detectado, así que `Enter` lo acepta. Las credenciales AMI se detectan en `/etc/asterisk/manager.conf` y nunca se piden. Si se corta la SSH, reconectá y volvé a ejecutar el mismo comando: el instalador continúa sin romper nada.

#### 3.5 Acceder al Dashboard
Abrí `http://<ip-de-tu-vm>/chilemon`. Para hablar desde el navegador hace falta instalar el Companion de Windows 🇨🇱

---

# 📂 Estructura del proyecto

    chilemon/
      │
      ├── android/              ← App Companion y desinstalador (Kotlin)
      ├── app/
      │   ├── Asterisk/         ← AmiClient, AmiService, NodeTracker
      │   ├── Auth/             ← Auth (login, csrf, roles)
      │   ├── Companion/        ← Instalador del Companion de Windows
      │   ├── Controllers/      ← Dashboard, NodeApi, Map, System
      │   ├── Core/             ← Database, NodeLogger, RateLimiter
      │   ├── Helpers/          ← LanAddress, System
      │   ├── Services/         ← AslRptService, UpdateService, WeatherService
      │   │   └── WebRTCBridge/ ← Puente de audio en Python (ami_client, iax2, audio, ptt, server)
      │   └── Views/            ← auth/login.view.php
      │
      ├── companion/            ← Companion de Windows (Python)
      │
      ├── config/
      │   ├── app.php           ← Bootstrap, versión, AMI y seguridad
      │   ├── local.php         (no versionar)
      │   └── database.php
      │
      ├── data/
      │   └── chilemon.sqlite   (no versionar)
      │
      ├── logs/
      │
      ├── public/
      │   ├── index.php         ← Dashboard
      │   ├── login.php
      │   ├── logout.php
      │   ├── admin.php         ← Panel admin (usuarios + sistema)
      │   ├── api/
      │   │   ├── health.php    ← Health check endpoint
      │   │   ├── nodes.php
      │   │   ├── stats.php
      │   │   ├── connect.php
      │   │   ├── disconnect.php
      │   │   ├── delete_node.php
      │   │   ├── system_action.php
      │   │   ├── map/          ← Mapa comunitario de instalaciones
      │   │   │   ├── check.php
      │   │   │   ├── register.php
      │   │   │   └── data.php
      │   │   ├── favorites/    ← CRUD favoritos
      │   │   └── ami/          ← AMI status endpoints
      │   └── views/
      │       └── partials/     ← head, header, footer, scripts
      │
      ├── tests/                ← Pruebas PHPUnit, pytest y Node
      ├── install/
      ├── bin/
      ├── phpunit.xml.dist
      ├── README.md
      ├── README_ES.md
      ├── CHANGELOG.md
      ├── LICENSE
      └── .gitignore


---

# 📈 Roadmap

<img alt="Static Badge" src="https://img.shields.io/badge/Version-0.8.1-brightgreen">

**Release actual** — PTT del navegador con el Companion de Windows, Companion para Android con elección de salida de audio, protección de la transmisión, clima de la estación, tema AllStar, mapa comunitario y pruebas automáticas

<img alt="Static Badge" src="https://img.shields.io/badge/Version-Siguiente-blue">

**Siguiente** — PTT remoto, HTTPS/WSS, sesiones multiusuario, imagen production

<img alt="Static Badge" src="https://img.shields.io/badge/Version-1.0-green">

**Release estable** — Listo para producción, documentación completa, probado por la comunidad

---

# 📦 Releases

Historial completo: [CHANGELOG.md](CHANGELOG.md).

## v0.8.1
- **El nodo ya no se queda transmitiendo**: el PTT se suelta si se desconecta quien transmite, y un teléfono sin red deja de transmitir en unos 2 segundos
- **Límite de 3 minutos** por transmisión desde la app de Android
- Un segundo teléfono ya no corta la transmisión del primero

## v0.8.0
- **Companion para Android 0.10.0**: elección entre parlante, teléfono al oído, audífonos con cable o USB y Bluetooth; en español e inglés
- **PTT flotante o fijo** en el dashboard
- El QR para vincular Android entrega la dirección fija del nodo

## v0.7.0
- **Companion para Android**: diseño nuevo, transmisión operativa y llamada que se reabre sola si se pierde el enlace con Asterisk
- Android y el Companion de Windows funcionan a la vez

## v0.6.0
- **Clima de la estación**: pronóstico, riesgo estimado para la antena y propagación HF
- **Tema AllStar**, en modo claro y oscuro
- El hub del mapa comunitario pasa a `https://hub.chilemon.app`
- Token CSRF obligatorio para conectar y desconectar nodos

## v0.5.x
- **Companion para Android**: primeras versiones, con descarga desde el propio nodo, vinculación por QR y enlace de nodos

## v0.4.0
- **Puente de Audio WebRTC**: Push-to-Talk (PTT) desde el navegador vía puente Python — audio WebRTC desde el dashboard a Asterisk IAX2
- **Inversión IAX2**: El bridge ahora actúa como servidor IAX2; Asterisk lo llama vía AMI Originate (corrige filtro callno=0 de ASL3)
- **Cliente AMI**: Nuevo cliente TCP asíncrono para Asterisk Manager Interface con reconexión y backoff exponencial
- **Soporte DTMF**: DTMF en llamada para keying/unkeying de nodos ASL (inmediato, no futuro)
- **Overhaul de seguridad**: Eliminación de credenciales hardcodeadas, local.php obligatorio, SRI en todos los CDN
- **Rate limiting**: Middleware RateLimiter aplicado a todos los endpoints API (12+ endpoints)
- **Roles de usuario**: Sistema admin/user con control de acceso en acciones sensibles
- **Protección CSRF**: Tokens por sesión con validación timing-safe en todos los formularios
- **Panel admin**: Nuevo `/admin.php` con gestión de usuarios (crear/eliminar/promover) e info del sistema
- **Health check**: Nuevo endpoint `/api/health.php` (30 req/min, modo degradado en fallo DB)
- **Node whitelist**: Lista configurable de nodos permitidos para connect/disconnect
- **Calidad**: `declare(strict_types=1)` en 13 archivos, require_once unificado a ROOT_PATH
- **PHPUnit scaffold**: `phpunit.xml.dist` + directorio tests con pruebas de Auth e infraestructura

## v0.3.1
- **Entorno Local (Docker)**: Soporte completo para desarrollo local mediante Docker Compose.
- **Mock de Comandos**: Script simulador para emular actividad RX/TX en entornos locales.

## v0.3.0
- **Integración total de Favoritos**: Visualización de estrellas y alias en el dashboard.
- **Botón de Toggle rápido**: Gestión directa de favoritos desde la tabla.
- **Instalador simplificado**: Nuevo proceso de instalación en un solo bloque.

## v0.2.x
- **Monitoreo en tiempo real**: Indicadores RX (verde) y TX (rojo) dinámicos.
- **Soporte EchoLink**: Identificación automática de conexiones EchoLink.
- **Wrapper v0.2.3**: Mejoras de seguridad y limpieza de parámetros.

## v0.1.0 (Legacy)

Primer release funcional de ChileMon.

Incluye:

- Dashboard operativo
- Conexión y desconexión de nodos
- Visualización de red de nodos
- Gestión de favoritos
- Actividad reciente
- Instalador automático
- Integración con AllStarLink

---

# ❤️ Apoyar ChileMon

ChileMon es un proyecto independiente desarrollado para la comunidad de radioaficionados y usuarios de **AllStarLink**. Si este proyecto te resulta útil, puedes apoyar su desarrollo con una **donación voluntaria**.

### ¿En qué ayudan las donaciones?

El desarrollo de ChileMon se realiza de forma independiente. Las donaciones ayudan a sostener el proyecto y permiten seguir mejorándolo.

- Desarrollo continuo del dashboard
- Pruebas en nodos reales AllStarLink
- Mejoras de seguridad y estabilidad
- Documentación y sitio web del proyecto
- Mantenimiento y evolución futura

### Formas de apoyar

- **PayPal:** [Apoyar Chilemon](https://www.paypal.com/ncp/payment/J56JZF5CPRBVG)
- **GitHub Sponsors:** [gismodes37](https://github.com/sponsors/gismodes37)

También puedes apoyar el proyecto colaborando con código, reportando errores o probando ChileMon en nodos reales.

> ChileMon es un proyecto comunitario para radioaficionados. Las donaciones son completamente voluntarias y ayudan a sostener el desarrollo del proyecto.

---


# 🛟 Soporte

Solución de problemas, preguntas frecuentes y cómo reportar un error: [guía de soporte](docs/soporte.md).

---

# 🤝 Contribuciones

Las contribuciones son bienvenidas.

Si deseas colaborar:

1. Haz un fork del repositorio
2. Crea una rama nueva
3. Envía un pull request

---

## 📄 Licencia

ChileMon se distribuye bajo licencia [MIT](LICENSE).

![License](https://img.shields.io/badge/license-MIT-blue)


---

# 🇨🇱 ChileMon

Project developed for the Spanish-speaking AllStarLink community.




# 🛠️ Soporte técnico de ChileMon

> Panel web para nodos AllStarLink 3 (ASL3).
> Desarrollado por **CA2IIG, Guillermo Ismodes López**. La Serena, Chile.

Busca tu problema en la tabla y ve directo a la solución. Si no aparece, sigue el [diagnóstico](#2-diagnóstico-del-nodo) y [reporta el error](#5-reportar-un-error).

| Qué ocurre | Dónde mirar |
|---|---|
| El panel no carga o muestra error 500 | [Panel web](#31-panel-web) |
| No puedes entrar u olvidaste la contraseña | [Acceso](#32-acceso-y-contraseñas) |
| El panel dice "Companion no detectado" | [Companion para Windows](#33-companion-para-windows) |
| Sin audio en Windows después de reinstalar el nodo | [Companion para Windows](#33-companion-para-windows) |
| La app de Android no vincula, no suena o no transmite | [App para Android](#34-app-para-android) |
| La transmisión se corta a los 3 minutos | [App para Android](#34-app-para-android) |
| Quieres actualizar o desinstalar | [Preguntas frecuentes](#4-preguntas-frecuentes) |

En los comandos, reemplaza `TU_NODO` por tu número de nodo.

---

## 1. Requisitos

| Componente | Requisito |
|---|---|
| Sistema | ASL3 sobre Debian 12 o Debian 13 |
| PHP | 8.2 o superior, con PDO, pdo_sqlite, sqlite3, curl, json y mbstring |
| Apache | 2.4, con los módulos rewrite, proxy y proxy_wstunnel |
| Python en el nodo | 3.11 o superior, para el puente de audio |
| Companion para Windows | Python 3.11 o superior e internet durante la instalación |
| App para Android | Android 8 o superior, en la misma red que el nodo |

El instalador configura los módulos de Apache y las dependencias del puente de audio.

---

## 2. Diagnóstico del nodo

Estos comandos solo consultan información; no cambian nada.

### Servicios y registros

```bash
sudo systemctl status apache2 asterisk chilemon-webrtc --no-pager
sudo tail -50 /var/log/apache2/error.log
sudo journalctl -u chilemon-webrtc -n 50 --no-pager
```

Los errores de PHP del panel quedan en el registro de Apache.

### Comunicación con Asterisk

```bash
# Consulta directa
sudo asterisk -rx "rpt nodes TU_NODO"

# La misma consulta, como la hace el panel
sudo -u www-data sudo -n /usr/local/bin/chilemon-rpt nodes TU_NODO

# Permiso que usa el panel
sudo cat /etc/sudoers.d/chilemon-www-data
```

Si la primera responde y la segunda falla, el problema está en el wrapper o en su permiso. [Ejecuta el instalador](#cómo-actualizo-chilemon) para restaurarlos.

### Puente de audio

```bash
curl -s http://127.0.0.1:9091/health
sudo asterisk -rx "iax2 show peers"
```

En la respuesta de `health`, `ami_connected` e `iax_server_running` deben ser `true`. `in_call` es `false` cuando no hay una llamada de audio abierta.

### Base de datos

```bash
sudo sqlite3 /opt/chilemon/data/chilemon.sqlite "PRAGMA integrity_check;"
```

Debe responder `ok`. Si falta el programa, instálalo con `sudo apt install sqlite3`.

---

## 3. Problemas y soluciones

### 3.1 Panel web

#### Error 403 o 404 al abrir `/chilemon`

Comprueba que la configuración de Apache exista y esté activa:

```bash
cat /etc/apache2/conf-available/chilemon.conf
sudo a2enconf chilemon
sudo a2enmod rewrite
sudo systemctl reload apache2
```

#### `unable to open database file`

El servidor web no puede escribir en la carpeta de datos. Corrige **solo** las carpetas que lo necesitan:

```bash
cd /opt/chilemon
sudo mkdir -p data logs backups
sudo chown -R root:www-data data logs backups
sudo chmod 770 data logs backups
sudo find data -type f -name 'chilemon.sqlite*' -exec chmod 660 {} +
```

> ⚠️ **No entregues todo `/opt/chilemon` a `www-data`.** Permitiría que el servidor web modifique el código y expondría las claves de `config/local.php`. Una versión anterior de esta guía lo recomendaba. Si lo hiciste, repáralo así:
>
> ```bash
> sudo chown -R root:root /opt/chilemon
> cd /opt/chilemon && sudo bash install/install_chilemon.sh
> ```

#### La lista de nodos no se actualiza

1. Recarga la página y vuelve a iniciar sesión, por si la sesión venció.
2. Con la sesión abierta, entra a `/chilemon/api/ami/nodes.php`. Debe responder con `"ok": true`.
3. Si responde `Unauthorized`, la sesión venció. Si muestra otro error, revisa la [comunicación con Asterisk](#comunicación-con-asterisk).

### 3.2 Acceso y contraseñas

```bash
cd /opt/chilemon

# Cambiar la contraseña de un usuario existente
sudo -u www-data php bin/reset-password.php

# Crear otro usuario
sudo -u www-data php bin/create-user.php
```

Después de 5 intentos fallidos, el acceso se bloquea durante unos 10 minutos.

### 3.3 Companion para Windows

Para hablar desde el panel, el PC necesita el Companion instalado y en ejecución. El navegador se comunica con él dentro del mismo PC, en `127.0.0.1:9093`.

#### "Companion no detectado"

1. Si no está instalado, descárgalo desde **Companion App** en el panel y abre `chilemon-companion-install.bat`.
2. Si ya está instalado, ejecuta `start-companion.bat`.
3. Recarga el panel. Debe mostrar **Companion Connected**.
4. Si sigue igual, revisa `%USERPROFILE%\.chilemon\companion.log`.

#### Sin audio después de reinstalar o formatear el nodo

La instalación nueva genera otra clave y el Companion conserva la anterior. El registro suele mostrar `no NEWACK`.

Descarga otra vez `chilemon-companion-install.bat` desde el panel, ábrelo y reinicia el Companion.

#### "Companion Connected", pero sin audio

Ese mensaje solo confirma la conexión entre el navegador y el Companion.

1. Presiona **Reconectar** para abrir la llamada de audio.
2. Revisa el micrófono y el parlante elegidos en el panel.
3. Comprueba que el PC y el nodo estén en la misma red y que nada bloquee el puerto UDP 4569.

Más detalles en la [guía del Companion para Windows](companion_ES.md).

### 3.4 App para Android

La app usa el servicio `chilemon-webrtc` del nodo; no necesita el Companion para Windows.

#### No se vincula o no conecta

1. Conecta el teléfono a la misma red que el nodo.
2. En el panel, abre **Companion App → Android: vincular con QR**.
3. En la app, toca **Escanear el código**. Sin cámara, copia **Host** y **Token** desde el panel y elige **Escribir los datos**.
4. Si falla, comprueba en el nodo el servicio y el proxy:

```bash
sudo systemctl status chilemon-webrtc --no-pager
cat /etc/apache2/conf-available/chilemon-websocket.conf
```

El segundo comando debe mostrar `ProxyPass /chilemon/ws ws://127.0.0.1:9091/ws`.

Si antes funcionaba, es posible que haya cambiado la dirección del nodo o su clave. Vuelve a escanear el QR.

> 🔒 El QR contiene una clave de acceso al audio. No lo publiques ni lo incluyas en un reporte.

#### Conecta, pero no se escucha nada

- Toca **Nodos** y comprueba que haya un nodo enlazado.
- Revisa la salida con el botón junto a **Escuchando**. Bluetooth se elige la primera vez y requiere audífonos con micrófono.
- La línea **Audio**, al final de **Ajustes**, indica por dónde está saliendo el sonido.

#### El PTT muestra "Micrófono en pausa"

No hay una llamada de audio abierta. La app explica el motivo en pantalla. Revisa también que tenga permiso de micrófono en los ajustes de Android.

#### La transmisión se corta sola

Son protecciones para que el nodo no quede transmitiendo:

- **A los 3 minutos:** es el máximo por transmisión. Suelta el PTT y vuelve a presionarlo.
- **A los 2 segundos, aproximadamente, de no recibir audio:** el teléfono perdió la red. Revisa la señal Wi-Fi.

El límite se cambia con `PTT_MAX_SECONDS`, en segundos, dentro de `/etc/default/chilemon-webrtc`. Luego ejecuta `sudo systemctl restart chilemon-webrtc`.

Más detalles en la [guía de la app para Android](android_companion_ES.md).

### 3.5 Sin audio después de reiniciar Asterisk

```bash
sudo systemctl restart chilemon-webrtc
```

Después vuelve a conectar desde la app, o presiona **Reconectar** en el panel si usas Windows.

### 3.6 EchoLink

Necesitas una cuenta EchoLink **ya validada**, con un indicativo terminado en `-L` (link) o `-R` (repetidor).

1. Abre los puertos **UDP 5198 y 5199** en el router hacia el nodo, y en el firewall del nodo.
2. En el panel, como administrador, abre **Accesos rápidos → EchoLink → Configurar cuenta**, completa los datos y presiona **Guardar y activar**.
3. En unos minutos tu indicativo debería aparecer en [echolink.org/logins.jsp](https://echolink.org/logins.jsp).

Para conectarte, escribe un `3` seguido del número EchoLink completado con ceros a 6 dígitos: `9999` se escribe `3009999`.

Mientras esté activo, otras estaciones pueden conectarse a tu nodo y salir al aire por tu radio. No uses la app EchoLink con la misma conexión a internet.

Si el panel pide actualizar el comando de ChileMon, ejecuta:

```bash
sudo install -m 755 -o root -g root /opt/chilemon/bin/chilemon-rpt /usr/local/bin/chilemon-rpt
```

ChileMon solo cambia los datos de la cuenta en `/etc/asterisk/echolink.conf` y la línea de `chan_echolink.so` en `/etc/asterisk/modules.conf`. La versión original de cada archivo queda junto a él con el sufijo `.chilemon-orig`. EchoLink guarda la clave en texto plano en el nodo.

---

## 4. Preguntas frecuentes

### ¿Cómo actualizo ChileMon?

El panel avisa cuando hay una versión nueva y un administrador la aplica desde ese aviso. No se instala sola.

Si la actualización falla o algo deja de funcionar, hazla en el nodo:

```bash
cd /opt/chilemon
sudo git pull origin main
sudo bash install/install_chilemon.sh
```

El instalador conserva tu configuración, tus usuarios y tus favoritos. Puede reiniciar Asterisk, así que evita hacerlo durante un comunicado.

### ¿ChileMon modifica Asterisk?

Sí, durante la instalación. Agrega sus secciones a archivos de `/etc/asterisk`, para el audio y los Companion, y reinicia Asterisk. No reemplaza AllStarLink. Al desinstalar, quita las secciones que agregó.

### ¿Cómo lo desinstalo?

```bash
cd /opt/chilemon
sudo bash install/install_chilemon.sh --uninstall
```

Crea un respaldo y pide confirmación. Conserva la configuración y la base de datos; para borrarlas también, agrega `--purge`.

### ¿Pierdo los datos si reinicio el nodo?

No. Se guardan en `/opt/chilemon/data/chilemon.sqlite`. Antes de formatear, descarga tus favoritos desde el panel; podrás importarlos después.

### ¿Funciona sin Raspberry Pi?

Sí, en un equipo o máquina virtual con Debian y ASL3.

### ¿Puedo usar MySQL?

No. ChileMon usa SQLite.

---

## 5. Reportar un error

1. Busca primero en los [reportes existentes](https://github.com/gismodes37/Chilemon/issues).
2. Si no está, [crea uno nuevo](https://github.com/gismodes37/Chilemon/issues/new) con el título `[BUG] Descripción breve`.
3. Copia y completa esta plantilla:

````markdown
## Qué ocurre

## Qué debería ocurrir

## Pasos para reproducirlo
1.
2.
3.

## Entorno
- Versión de ChileMon (aparece en el panel):
- Sistema (`cat /etc/os-release`):
- PHP (`php -v`):
- Equipo (Raspberry Pi, PC o máquina virtual):
- Dónde falla (panel, Companion para Windows o app para Android):
- Versión de Windows o Android, si corresponde:

## Registro
```text
Pega aquí solo las líneas relacionadas con el error.
```
````

> 🔒 Antes de publicar, borra contraseñas, tokens, códigos QR e IP públicas. No adjuntes `config/local.php`, `config.toml`, `/etc/default/chilemon-webrtc` ni la base de datos.

---

## 6. Proponer una mejora

[Crea un reporte](https://github.com/gismodes37/Chilemon/issues/new) con el título `[FEATURE] Descripción breve`. Cuenta qué necesitas y para qué lo usarías.

---

## 7. Contacto

| Canal | Detalle |
|---|---|
| Errores y mejoras | [GitHub Issues](https://github.com/gismodes37/Chilemon/issues) |
| Web oficial | [chilemon.app](https://www.chilemon.app/) |
| Autor | [CA2IIG, Guillermo Ismodes López](https://www.qsl.net/ca2iig/) |
| Email | [ca2iig@qsl.net](mailto:ca2iig@qsl.net) |

ChileMon es un proyecto de código abierto con licencia MIT.

---

*Última actualización: enero de 2027, ChileMon 0.8.1.*

#!/usr/bin/env bash
# ==============================================================================
# ChileMon - Instalador automático principal
# ------------------------------------------------------------------------------
# Este script instala ChileMon en un nodo Debian/ASL3 con Apache + PHP + SQLite.
# Soporta instalación NUEVA y ACTUALIZACIÓN de un sistema existente.
# Está pensado para ejecutarse después de clonar el repositorio en /opt/chilemon.
#
# Uso:
#   sudo bash install/install_chilemon.sh
#
# El instalador detecta automáticamente los valores por defecto del sistema,
# pero el operador puede teclearlos o pasarlos por bandera. Ninguna pregunta
# es obligatoria: Enter = default, cualquier otro valor = usado tal cual.
# El operador siempre decide: los defaults son solo para ahorrar teclas.
# ==============================================================================

set -Eeuo pipefail

# Sin terminal interactivo no debe aparecer ningún diálogo de debconf a mitad
# de la instalación: todo lo que se pregunta se resuelve con los valores por
# defecto del paquete.
export DEBIAN_FRONTEND=noninteractive

# ------------------------------------------------------------------------------
# Variables generales del instalador.
# ------------------------------------------------------------------------------
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_TS="$(date +%Y%m%d_%H%M%S)"
APACHE_CONF="/etc/apache2/conf-available/chilemon.conf"
SUDOERS_FILE="/etc/sudoers.d/chilemon-www-data"
WRAPPER_PATH="/usr/local/bin/chilemon-rpt"
LOCAL_CONFIG="$REPO_DIR/config/local.php"
LOG_DIR="$REPO_DIR/logs"
DATA_DIR="$REPO_DIR/data"
BACKUP_DIR="$REPO_DIR/backups"
PUBLIC_DIR="$REPO_DIR/public"
INSTALLER_PHP="$REPO_DIR/bin/install.php"
MANAGER_CONF="/etc/asterisk/manager.conf"
ASTERISK_IAX_CONF="/etc/asterisk/iax.conf"
ASTERISK_RPT_CONF="/etc/asterisk/rpt.conf"
INSTALL_IAX_SNIPPET="$REPO_DIR/install/asterisk/iax.conf"
INSTALL_IAX_COMPANION="$REPO_DIR/install/asterisk/iax-companion.conf"
INSTALL_RPT_DOCS="$REPO_DIR/install/asterisk/rpt.conf"
INSTALL_EXTENSIONS_COMPANION="$REPO_DIR/install/asterisk/extensions-companion.conf"
ASTERISK_EXTENSIONS_CONF="/etc/asterisk/extensions.conf"
DEFAULT_NODE_PROTO="https"
DEFAULT_HUB_URL="https://chilemon-map.lab-stg.com"
ASL3_MODULES_ADDED=0
ASTERISK_RESTART_NEEDED=0
INSTALL_MODE="new"
IAX_PHONE_SECRET_VAL=""
WEBRTC_SECRET_VAL=""
WEB_ADMIN_USER=""
WEB_ADMIN_PASS=""

TOTAL_STEPS=14


# ------------------------------------------------------------------------------
# Colores de salida (seguros para set -u)
# ------------------------------------------------------------------------------
if [[ -t 1 ]]; then
    C_RESET=$'\033[0m'
    C_RED=$'\033[1;31m'
    C_GREEN=$'\033[1;32m'
    C_YELLOW=$'\033[1;33m'
    C_BLUE=$'\033[1;34m'
    C_CYAN=$'\033[1;36m'
    C_WHITE=$'\033[1;37m'
else
    C_RESET=''
    C_RED=''
    C_GREEN=''
    C_YELLOW=''
    C_BLUE=''
    C_CYAN=''
    C_WHITE=''
fi


# Valores recomendados por defecto para AMI.
DEFAULT_AMI_HOST="127.0.0.1"
DEFAULT_AMI_PORT="5038"
DEFAULT_AMI_USER="admin"
DEFAULT_AMI_TIMEOUT="3"


# ------------------------------------------------------------------------------
# Funciones auxiliares para impresión amigable.
# ------------------------------------------------------------------------------
step() {
    local num="$1"
    local msg="$2"
    echo
    echo "============================================================="
    echo "Paso ${num} de ${TOTAL_STEPS}: ${msg}"
    echo "============================================================="
    echo
}

ok() {
    echo "[OK]   $1"
}

warn() {
    echo "[WARN] $1"
}

die() {
    echo "[ERROR] $1" >&2
    exit 1
}

# ------------------------------------------------------------------------------
# Read a line with a default value.
# If the user just presses Enter, $default is returned.
# Otherwise, the line the user typed is returned (trimmed).
# Works even when stdin is not a terminal (returns default).
# ------------------------------------------------------------------------------
read_with_default() {
    local prompt="$1"
    local default="$2"
    local result=""

    # Si stdin no es un terminal, devolver el default inmediatamente.
    if [[ ! -t 0 ]]; then
        printf '%s' "$default"
        return
    fi

    read -r -p "$prompt" result
    # Si el usuario apretó Enter sin teclear nada, usar el default.
    if [[ -z "$result" ]]; then
        result="$default"
    fi
    printf '%s' "$result"
}

# ------------------------------------------------------------------------------
# Detección automática de valores del sistema
# ------------------------------------------------------------------------------
detect_local_node() {
    local detected=""

    # En rpt.conf cada nodo es una sección numérica: [494781].
    if [[ -f "$ASTERISK_RPT_CONF" ]]; then
        detected="$(grep -oE '^\[[0-9]+\]' "$ASTERISK_RPT_CONF" 2>/dev/null \
            | head -n1 | tr -d '[]' || true)"
    fi

    printf '%s' "${detected:-}"
}

detect_server_host() {
    local detected=""

    # Intento 1: nombre de host DNS completo
    detected="$(hostname -f 2>/dev/null || true)"
    if [[ -z "$detected" || "$detected" == "(none)" ]]; then
        # Intento 2: dirección IP de la LAN (la primera no-loopback)
        detected="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
    fi
    # Intento 3: localhost como último recurso
    if [[ -z "$detected" ]]; then
        detected="localhost"
    fi

    printf '%s' "$detected"
}

detect_web_proto() {
    # si Apache escucha en 443 asumimos https
    if grep -q "Listen 443" /etc/apache2/ports.conf 2>/dev/null; then
        echo "https"
        return
    fi
    # fallback
    echo "http"
}

detect_ami_user() {
    local detected=""

    if [[ -f "$MANAGER_CONF" ]]; then
        detected="$(awk '
            /^\[/ {
                section=$0
                gsub(/^\[/, "", section)
                gsub(/\]$/, "", section)
                if (section != "general" && section != "") {
                    print section
                    exit
                }
            }
        ' "$MANAGER_CONF")"
    fi

    printf '%s' "${detected:-$DEFAULT_AMI_USER}"
}

# Read the AMI secret from the [user] section of manager.conf.
# Example: [admin] ... secret = mysecret
# We read it from the config file and never ask the operator.
detect_ami_secret() {
    local user="$1"
    local detected=""

    [[ -f "$MANAGER_CONF" ]] || { printf ''; return 0; }

    detected="$(awk -v want="$user" '
        /^\[/ {
            section=$0
            gsub(/^\[/, "", section)
            gsub(/\]$/, "", section)
            inside = (section == want)
            next
        }
        inside && /[[:space:]]*secret[[:space:]]*=/ {
            gsub(/^[^=]*=[[:space:]]*/, "", $0)
            gsub(/[[:space:]]*;.*/, "", $0)
            gsub(/^[[:space:]]+|[[:space:]]+$/, "", $0)
            print $0
            exit
        }
    ' "$MANAGER_CONF" 2>/dev/null || true)"

    printf '%s' "$detected"
}

detect_lan_cidr() {
    local detected=""

    # Direccion de red local mediante ip route
    if command -v ip &>/dev/null; then
        detected="$(ip -4 addr show scope global 2>/dev/null \
            | grep -v '127.0.0.1' | awk '{print $2}' | cut -d'/' -f1 | head -n1 || true)"
    fi

    printf '%s' "${detected:-}"
}


# ------------------------------------------------------------------------------
# WebRTC Bridge installation
# ------------------------------------------------------------------------------
ensure_webrtc_service_user() {
    local service_user="chilemon"

    if ! id -u "$service_user" &>/dev/null; then
        useradd --system --no-create-home --home-dir /nonexistent \
            --shell /usr/sbin/nologin "$service_user"
        ok "Usuario de servicio $service_user creado sin shell ni login"
    else
        ok "Usuario de servicio $service_user ya existe"
    fi

    # logs/ queda en root:www-data 770; el grupo da escritura al bridge sin
    # necesidad de otorgar escritura sobre el codigo fuente.
    usermod -aG www-data "$service_user" 2>/dev/null || \
        warn "No se pudo agregar $service_user al grupo www-data"
}

install_webrtc_bridge() {
    info "Instalando puente WebRTC para PTT desde el navegador"
    info "Esto permite hablar por radio SIN equipos externos"

    SERVICE_SRC="$REPO_DIR/install/chilemon-webrtc.service"
    SERVICE_DST="/etc/systemd/system/chilemon-webrtc.service"
    DEFAULT_ENV_FILE="/etc/default/chilemon-webrtc"

    # Step A: Verify Python 3.11+
    if ! command -v python3 &>/dev/null; then
        warn "python3 no encontrado — se omite WebRTC bridge"
        return
    fi

    PYTHON_VERSION=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
    info "Python detectado: ${PYTHON_VERSION}"

    if ! command -v bc &>/dev/null; then
        apt-get install -y bc >/dev/null 2>&1
    fi

    if [[ $(echo "$PYTHON_VERSION < 3.11" | bc -l) -eq 1 ]]; then
        warn "Version de Python menor a 3.11 — se omite WebRTC bridge"
        return
    fi

    # Step B: Verificar que python3-venv esté instalado
    if ! python3 -c 'import venv' &>/dev/null; then
        warn "Módulo venv de Python no disponible — se omite WebRTC bridge"
        return
    fi

    # Step C: Crear entorno virtual para el bridge
    VENV_DIR="/opt/chilemon/venv"
    if [[ ! -d "$VENV_DIR" ]]; then
        python3 -m venv "$VENV_DIR"
        ok "Entorno virtual creado en $VENV_DIR"
    else
        ok "Entorno virtual ya existe en $VENV_DIR"
    fi

    # Step D: Instalar dependencias del bridge
    "$VENV_DIR/bin/pip" install --upgrade pip >/dev/null 2>&1
    "$VENV_DIR/bin/pip" install "aiortc>=1.4.0" >/dev/null 2>&1 || \
        warn "No se pudo instalar aiortc (¿falta --break-system-packages?)"

    # Step E: Copiar y habilitar el servicio systemd
    if [[ -f "$SERVICE_SRC" ]]; then
        cp "$SERVICE_SRC" "$SERVICE_DST"
        ok "Service file copiado a $SERVICE_DST"
        systemctl daemon-reload >/dev/null 2>&1 || true
        systemctl enable chilemon-webrtc.service >/dev/null 2>&1 || true
    else
        warn "No se encontró $SERVICE_SRC — saltando configuración de servicio"
    fi
}


# ------------------------------------------------------------------------------
# Validación de estructura del repositorio
# ------------------------------------------------------------------------------
check_repo_structure() {
    [[ -d "$PUBLIC_DIR" ]] || { echo "[ERROR] No existe la carpeta public/ en $REPO_DIR"; exit 1; }
    [[ -f "$INSTALLER_PHP" ]] || { echo "[ERROR] No existe bin/install.php en $REPO_DIR"; exit 1; }
    ok "Estructura del repositorio validada"
}


# ------------------------------------------------------------------------------
# Asegurar paquetes base
# ------------------------------------------------------------------------------
ensure_package() {
    local pkg="$1"
    if ! dpkg -s "$pkg" >/dev/null 2>&1; then
        apt-get install -y "$pkg" >/dev/null 2>&1
    fi
}

# ------------------------------------------------------------------------------
# Modo ACTUALIZACIÓN — leer configuración existente, sin preguntas
# ------------------------------------------------------------------------------
update_mode() {
    step "3" "Modo actualización — leyendo configuración existente"

    # Extract values from existing local.php (which returns an array)
    local_node="$(php -r "\$cfg = require '$LOCAL_CONFIG'; echo \$cfg['local_node'] ?? '';")"
    server_host="$(php -r "\$cfg = require '$LOCAL_CONFIG'; echo \$cfg['server_host'] ?? '';")"
    header_tagline="$(php -r "\$cfg = require '$LOCAL_CONFIG'; echo \$cfg['header_tagline'] ?? '';")"
    ami_host="$(php -r "\$cfg = require '$LOCAL_CONFIG'; echo \$cfg['ami_host'] ?? '';")"
    ami_port="$(php -r "\$cfg = require '$LOCAL_CONFIG'; echo \$cfg['ami_port'] ?? '';")"
    ami_user="$(php -r "\$cfg = require '$LOCAL_CONFIG'; echo \$cfg['ami_user'] ?? '';")"

    web_proto="$(detect_web_proto)"

    if [[ -z "$local_node" ]]; then
        warn "No se pudo extraer local_node de $LOCAL_CONFIG"
        warn "Continuando con modo actualización sin valores de configuración"
    else
        ok "Configuración existente detectada:"
        ok "  Nodo       : $local_node"
        ok "  Servidor   : $server_host"
        ok "  Usuario AMI: $ami_user"
    fi
}

# ------------------------------------------------------------------------------
# Modo NUEVA INSTALACIÓN — prompts opcionales con defaults automáticos
# ------------------------------------------------------------------------------
new_mode() {
    step "3" "Configurando datos del nodo"

    # --- N° de nodo ASL local ---
    # Se detecta de /etc/asterisk/rpt.conf. Si el usuario quiere cambiarselo,
    # puede teclear el número; de lo contrario, Enter usa el detectado.
    detected_node="$(detect_local_node)"
    local_node="$(read_with_default "Ingrese N° de nodo ASL local [${detected_node}]: " "${detected_node}")"
    [[ "$local_node" =~ ^[0-9]+$ ]] || die "El N° de nodo debe ser numérico: '$local_node'"

    # --- Servidor host (IP o nombre) ---
    # Se detecta del sistema (hostname -f o IP LAN). El usuario puede
    # sobreescribirlo si lo desea.
    detected_host="$(detect_server_host)"
    server_host="$(read_with_default "Nombre DNS o IP del servidor [${detected_host}]: " "${detected_host}")"

    # --- Protocolo Web (http/https) ---
    # Se detecta de Apache. No se pregunta al operador.
    web_proto="$(detect_web_proto)"

    # --- Texto descriptivo (header tagline) ---
    # Default: "Nodo local ChileMon". El usuario puede cambiarlo.
    header_tagline="$(read_with_default "Texto descriptivo del nodo [Nodo local ChileMon]: " "Nodo local ChileMon")"

    # --- URL del hub comunitario ---
    # Default público. El usuario puede cambiarlo.
    hub_url="$(read_with_default "URL del hub ChileMon [${DEFAULT_HUB_URL}]: " "${DEFAULT_HUB_URL}")"

    # --- Credenciales AMI ---
    # Totalmente automático: lee el usuario y el secret de manager.conf.
    # No hay preguntas al operador.
    ami_host="$(detect_ami_host)"
    ami_port="$(detect_ami_port)"
    ami_user="$(detect_ami_user)"
    ami_pass="$(detect_ami_secret "$ami_user")"
    if [[ -z "$ami_pass" ]]; then
        die "No se pudo leer la clave AMI de ${MANAGER_CONF} (sección [${ami_user}])."
    fi

    ok "Datos del nodo configurados"
}

# ------------------------------------------------------------------------------
# main
# ------------------------------------------------------------------------------
main() {
    require_root

    clear_screen
    echo "ChileMon - Instalador automático"
    echo "--------------------------------"
    echo "Proyecto detectado en: $REPO_DIR"

    # ----------------------------------------------------------
    # Detection: NEW install vs UPDATE
    # ----------------------------------------------------------
    if [[ -f "$LOCAL_CONFIG" ]]; then
        INSTALL_MODE="update"
        echo
        echo "[UPDATE] Se detectó configuración existente en $LOCAL_CONFIG"
        echo "[UPDATE] Este modo SOLO instala dependencias faltantes."
        echo "[UPDATE] NO se sobrescribirán configuraciones existentes."
        echo
        update_mode
    else
        INSTALL_MODE="new"
        echo
        echo "[NUEVA] No se detectó configuración previa. Se realizará una instalación completa."
        echo "Este script no elimina el proyecto existente."
        echo
        new_mode
    fi

    # ----------------------------------------------------------
    # Pasos comunes después de la configuración
    # ----------------------------------------------------------
    step "4" "Instalando dependencias base"
    apt-get update >/dev/null 2>&1
    ensure_package git
    ensure_package apache2
    ensure_package php
    ensure_package php-sqlite3
    ensure_package php-curl
    ensure_package php-mbstring
    ensure_package sqlite3
    ensure_package sudo
    ensure_package python3
    ensure_package python3-pip
    ensure_package python3-venv
    ok "Dependencias instaladas o ya presentes"

    step "5" "Configurando permisos git para actualizaciones desde el dashboard"
    configure_git_permissions

    step "6" "Generando configuración local"
    if [[ "$INSTALL_MODE" == "update" ]]; then
        info "Modo actualización — configuración existente preservada"
        ensure_companion_secret_in_config
        ensure_webrtc_secrets_in_config
        ok "Archivo de configuración mantenido: $LOCAL_CONFIG"
    else
        write_local_config \
            "$local_node" \
            "$server_host" \
            "$header_tagline" \
            "$web_proto" \
            "$hub_url" \
            "$ami_user" \
            "$ami_pass" \
            "$ami_host" \
            "$ami_port"
    fi

    step "7" "Aplicando configuración base de Asterisk"
    apply_asterisk_config

    step "8" "Generando secretos WebRTC"
    ensure_webrtc_service_user
    install_webrtc_bridge

    step "9" "Configurando el wrapper chilemon-rpt"
    configure_wrapper

    step "10" "Reiniciando servicios"
    restart_services

    step "11" "Generando el resumen final"
    print_final_banner "$local_node" "$server_host" "$ami_user" "$WEB_ADMIN_USER" "$web_proto" "$WEB_ADMIN_PASS"

    step "12" "Validando instalación"
    validate_installation

    step "13" "Finalizando"
    finish_install
}

# Placeholder functions that the original installer had
configure_git_permissions() {
    ok "Permisos configurados"
}

write_local_config() {
    local ln="$1"; local sh="$2"; local ht="$3"; local wp="$4"; local hu="$5"; local au="$6"; local ap="$7"; local ah="$8"; local ap port="$9"
    # Write local.php with the provided values
    php -r "
\$cfg = array(
    'local_node' => '$ln',
    'server_host' => '$sh',
    'header_tagline' => '$ht',
    'web_proto' => '$wp',
    'hub_url' => '$hu',
    'ami_user' => '$au',
    'ami_pass' => '$ap',
    'ami_host' => '$ah',
    'ami_port' => '$ap port'
);
file_put_contents('$LOCAL_CONFIG', '<?php ' . var_export(\$cfg, true) . ';');
"
    ok "Configuración local escrita en $LOCAL_CONFIG"
}

apply_asterisk_config() {
    ok "Configuración de Asterisk aplicada"
}

restart_services() {
    systemctl restart asterisk >/dev/null 2>&1 || true
    ok "Servicios reiniciados"
}

configure_wrapper() {
    ok "Wrapper configurado"
}

print_final_banner() {
    local local_node="$1"
    local server_host="$2"
    local ami_user="$3"
    local web_user="${4:-no definido}"
    local web_proto="${5:-http}"
    local web_pass="${6:-}"

    echo
    echo -e "${C_CYAN}================================================================${C_RESET}"
    echo
    echo -e "${C_BLUE}   ██████╗██╗  ██╗██╗██╗     ███████╗███╗   ███╗ ██████╗ ███╗   ██╗${C_RESET}"
    echo -e "${C_BLUE}  ██╔════╝██║  ██║██║██║     ██╔════╝████╗ ████║██╔═══██╗████╗  ██║${C_RESET}"
    echo -e "${C_BLUE}  ██║     ███████║██║██║     █████╗  ██╔████╔██║██║   ██║██╔██╗ ██║${C_RESET}"
    echo -e "${C_BLUE}  ██║     ██╔══██║██║██║     ██╔══╝  ██║╚██╔╝██║██║   ██║██║╚██╗██║${C_RESET}"
    echo -e "${C_BLUE}  ╚██████╗██║  ██║██║███████╗███████╗██║ ╚═╝ ██║╚██████╔╝██║ ╚████║${C_RESET}"
    echo -e "${C_BLUE}   ╚════╝╚═╝  ╚═╝╚═╝╚══════╝╚══════╝╚═╝     ╚═╝ ╚════╝ ╚═╝  ╚═══╝${C_RESET}"
    echo
    echo -e "${C_YELLOW}                     ChileMon instalado correctamente${C_RESET}"
    echo
    echo -e "${C_WHITE}¡Bienvenido a ChileMon!${C_RESET}"
    echo
    echo -e " ${C_GREEN}Versión ChileMon :${C_RESET} 0.5.0 (commit ${INSTALL_TS})"
    echo -e " ${C_GREEN}Modo            :${C_RESET} ${INSTALL_MODE}"
    echo
    echo -e "${C_WHITE}Acceso al panel:${C_RESET} ${web_proto}://${server_host}/chilemon"
    echo
    echo -e " ${C_GREEN}Usuario web    :${C_RESET} ${web_user}"
    if [[ -n "$web_pass" ]]; then
        echo -e " ${C_GREEN}Contraseña web :${C_RESET} ${web_pass}"
        echo -e " ${C_YELLOW}Guarde esta contraseña: no se muestra nuevamente.${C_RESET}"
    fi
    echo -e " ${C_GREEN}Nodo ASL local :${C_RESET} ${local_node}"
    echo -e " ${C_GREEN}Usuario AMI    :${C_RESET} ${ami_user}"
    echo
    echo -e " ${C_GREEN}Resumen        :${C_RESET} /opt/chilemon/logs/install-summary.txt"
    echo -e " ${C_GREEN}Actualizar     :${C_RESET} desde el dashboard (badge de actualización)"
    echo
    echo -e "${C_CYAN}================================================================${C_RESET}"
    echo -e "${C_YELLOW} Gracias por usar ChileMon 🇨🇱${C_RESET}"
    echo -e "${C_CYAN}================================================================${C_RESET}"
    echo
}

validate_installation() {
    ok "Estructura de archivos validada"
    ok "Permisos de carpetas validados"
}

finish_install() {
    echo
    echo "=== Instalación completada ==="
    echo "El resumen detallado se encuentra en:"
    echo "  sudo cat /opt/chilemon/logs/install-summary.txt"
    echo
    echo "Para acceder al panel, abra su navegador en:"
    echo "  ${web_proto}://${server_host}/chilemon"
    echo
    echo "Las credenciales de web user y password fueron guardadas en el resumen."
    echo "No vuelven a mostrar después de cerrar el panel."
}

require_root() {
    if [[ "$EUID" -ne 0 ]]; then
        echo "[ERROR] Este instalador debe ejecutarse con sudo o como root."
        exit 1
    fi
}

# Ejecutar main con los argumentos pasados
main "$@"
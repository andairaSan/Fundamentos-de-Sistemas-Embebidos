#!/bin/bash
# install.sh — Instalador automático para Consola Retro + Kiosko en Raspberry Pi
set -e

ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESTINO="/opt/consola"

echo " Instalando Consola Retro en $DESTINO"
echo " Origen del paquete: $ORIGEN"

if [ "$EUID" -ne 0 ]; then
  echo "Error: Ejecuta este script como administrador (sudo bash install.sh)"
  exit 1
fi

if ping -c 1 -W 2 8.8.8.8 >/dev/null 2>&1; then
  echo "[1/5] Conexión a internet detectada. Instalando dependencias..."
  apt-get update
  apt-get install -y python3-pygame python3-evdev python3-pyudev mednafen mpv alsa-utils
else
  echo "[1/5] Sin conexión a internet: omitiendo apt-get (modo USB offline)..."
fi

echo "[2/5] Creando estructura de directorios en $DESTINO..."
mkdir -p "$DESTINO/src" "$DESTINO/bin" "$DESTINO/assets"
mkdir -p "$DESTINO/roms/nes" "$DESTINO/roms/snes" "$DESTINO/roms/gba"
mkdir -p "$DESTINO/kiosko/fotos" "$DESTINO/kiosko/videos"
mkdir -p "/mnt/usb_consola"

echo "[3/5] Copiando archivos y configuraciones ocultas (.mednafen)..."
if [ -d "$ORIGEN/opt/consola" ]; then
  cp -a "$ORIGEN/opt/consola/." "$DESTINO/"
else
  echo "Error: No se encontró la carpeta $ORIGEN/opt/consola"
  exit 1
fi

echo "[4/5] Configurando permisos de ejecución..."
chmod +x "$DESTINO/bin/"*.sh 2>/dev/null || true
chmod +x "$DESTINO/src/"*.py 2>/dev/null || true
chown -R root:root "$DESTINO"

if [ -f "$ORIGEN/systemd/consola.service" ]; then
  echo "[5/5] Instalando y activando consola.service..."
  cp "$ORIGEN/systemd/consola.service" /etc/systemd/system/consola.service
  systemctl daemon-reload
  systemctl enable consola.service
  systemctl restart consola.service
else
  echo "[5/5] Aviso: No se encontró $ORIGEN/systemd/consola.service, omitiendo servicio."
fi

echo " ¡Instalación completada con éxito!"

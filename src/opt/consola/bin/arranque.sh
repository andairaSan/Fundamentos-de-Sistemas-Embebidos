#!/usr/bin/env bash
# arranque.sh — Reproduce la intro y luego inicia el menú de la consola retro
# Autor: Ariadna Osiris Sánchez Meza · Licencia: MIT

RAIZ=/opt/consola
INTRO="$RAIZ/assets/intro.mp4"

# 1. Esperar a que exista la pantalla (hasta 10 s)
for i in $(seq 1 50); do
    compgen -G "/dev/dri/card*" > /dev/null && break
    sleep 0.2
done

# 2. Reproducir la intro (si falla o tarda de más, se sigue con el menú)
if [ -f "$INTRO" ]; then
    echo "Reproduciendo la intro"
    timeout 10 mpv --no-terminal --really-quiet --ao=alsa --vo=drm --fs "$INTRO" \
        || echo "La intro terminó con código $?"
fi
sleep 0.3

# 3. Atajos del gamepad en segundo plano (se reinician si se caen)
(
    while true; do
        python3 "$RAIZ/src/atajos.py"
        echo "atajos.py terminó; se reinicia en 1 s"
        sleep 1
    done
) &

# 4. Importador automático de ROMs y medios por USB en segundo plano
(
    while true; do
        python3 "$RAIZ/src/usb_roms.py"
        echo "usb_roms.py terminó; se reinicia en 1 s"
        sleep 1
    done
) &

# 5. El menú reemplaza a este script
exec python3 "$RAIZ/src/main.py"

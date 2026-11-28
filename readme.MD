# Consola de videojuegos retro — Raspberry Pi 3B

Proyecto final de Fundamentos de Sistemas Embebidos. Consola que emula NES, SNES y
Game Boy Advance (GBA) con Mednafen y se maneja solo con un gamepad Xbox One. Arranca
sola, muestra una introducción en video y un menú hecho con Pygame, importa ROMs,
fotos y videos desde una memoria USB y se apaga desde el control.

- **Video:** https://youtu.be/Z3YAnkHUAS4 (también en `vid/video.txt`)
- **Repositorio:** https://github.com/andairaSan/Fundamentos-de-Sistemas-Embebidos/tree/Proyecto_Final
- **Reporte:** `doc/29-SAMA-Final.pdf`

## Descarga
```bash
git clone https://github.com/andairaSan/Fundamentos-de-Sistemas-Embebidos.git
cd Fundamentos-de-Sistemas-Embebidos
git checkout Proyecto_Final
```

## Estructura
```
doc/                      Reporte en LaTeX y PDF
src/
  install.sh              Instalador para Raspberry Pi OS Lite limpio
  systemd/consola.service Servicio que inicia la consola al arrancar
  opt/consola/            Árbol que se copia a /opt/consola
    bin/arranque.sh       Intro, atajos, importador USB y menú
    src/                  main.py, ui.py, atajos.py, usb_roms.py, kiosko.py
    assets/               Intro, logotipo y sonido de arranque
    roms/                 Juegos homebrew de ejemplo (nes, snes, gba)
    kiosko/               Fotos y videos del modo kiosko (vacío)
    .mednafen/            mednafen.cfg (emulador y mapeo del gamepad)
vid/video.txt             Enlace al video en YouTube
```

## Hardware
Raspberry Pi 3 Modelo B, microSD, fuente de 5 V y 2.5 A, gamepad Xbox One (1708) por USB,
pantalla HDMI y memoria USB.

## Instalación (Raspberry Pi OS Lite limpio)
```bash
cd src
sudo bash install.sh
```
El script instala las dependencias con apt (`python3-pygame`, `python3-evdev`, `python3-pyudev`, `mednafen`, `mpv`, `alsa-utils`) si hay internet, copia el árbol a `/opt/consola`, instala `consola.service` y lo activa. Después se reinicia la tarjeta con `sudo reboot`.

## Uso
- Cruceta o palanca: elegir. **A**: jugar. **LB/RB**: cambiar de consola. **Select**: modo kiosko. **Menú**: apagar.
- Botón Xbox, pulsación corta: salir del juego. Pulsación de 3 s: apagar.

## Autores y licencia
Ariadna Osiris Sánchez Meza (arranque, menú, emuladores y atajos), Luis Zuñiga y Andrea García Cruz.
Licencia MIT (ver `LICENSE`).

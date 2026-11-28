#!/usr/bin/env python3
# usb_roms.py — Detecta memorias USB, guarda partida (F5) y cierra Mednafen si hay archivos nuevos,
# importa ROMs y fotos/videos de subcarpetas con ROMs y notifica a main.py.
import json
import os
import shutil
import signal
import subprocess
import time
import pyudev

RAIZ = "/opt/consola"
RUTA_ROMS = os.path.join(RAIZ, "roms")
RUTA_KIOSKO_FOTOS = os.path.join(RAIZ, "kiosko", "fotos")
RUTA_KIOSKO_VIDEOS = os.path.join(RAIZ, "kiosko", "videos")
PUNTO_MONTAJE = "/mnt/usb_consola"

DIR_ESTADO = "/run/consola"
RUTA_ESTADO = os.path.join(DIR_ESTADO, "estado")
RUTA_PID_EMU = os.path.join(DIR_ESTADO, "emulador.pid")
RUTA_PID_MENU = os.path.join(DIR_ESTADO, "menu.pid")
RUTA_RESUMEN_USB = os.path.join(DIR_ESTADO, "usb_resumen.json")

EXT_ROMS = {
    ".nes": "nes",
    ".sfc": "snes",
    ".smc": "snes",
    ".gba": "gba",
}
EXT_FOTOS = (".jpg", ".jpeg", ".png")
EXT_VIDEOS = (".mp4", ".mkv", ".avi", ".mov")


def leer(ruta, defecto=""):
    try:
        with open(ruta) as f:
            return f.read().strip()
    except OSError:
        return defecto


def pulsar_tecla(codigo_tecla):
    """Simula la pulsación de una tecla (ej. F5) mediante uinput."""
    try:
        from evdev import UInput, ecodes
        with UInput({ecodes.EV_KEY: [codigo_tecla]}, name="consola-kbd") as ui_kbd:
            time.sleep(0.1)
            ui_kbd.write(ecodes.EV_KEY, codigo_tecla, 1)
            ui_kbd.syn()
            time.sleep(0.05)
            ui_kbd.write(ecodes.EV_KEY, codigo_tecla, 0)
            ui_kbd.syn()
    except Exception as e:
        print("No se pudo enviar tecla virtual:", e, flush=True)


def guardar_y_cerrar_emulador():
    """Guarda estado en Mednafen (F5) y lo cierra limpiamente para liberar kmsdrm."""
    try:
        from evdev import ecodes
        pulsar_tecla(ecodes.KEY_F5)
        time.sleep(0.35)
    except Exception as e:
        print("Aviso al guardar estado:", e, flush=True)

    pid = leer(RUTA_PID_EMU)
    if pid.isdigit():
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            subprocess.run(["pkill", "-TERM", "-x", "mednafen"])
    else:
        subprocess.run(["pkill", "-TERM", "-x", "mednafen"])

    for _ in range(30):
        time.sleep(0.1)
        if subprocess.run(["pgrep", "-x", "mednafen"], capture_output=True).returncode != 0:
            return
    subprocess.run(["pkill", "-KILL", "-x", "mednafen"])


def notificar_menu():
    """Envía SIGUSR2 a main.py para recargar ROMs y mostrar el diálogo."""
    pid = leer(RUTA_PID_MENU)
    if pid.isdigit():
        try:
            os.kill(int(pid), signal.SIGUSR2)
        except ProcessLookupError:
            pass


def escanear_usb(ruta_usb):
    """
    Busca ROMs nuevas y recolecta fotos/videos nuevos de cualquier subcarpeta
    (fuera de la raíz de la USB) que contenga al menos una ROM válida.
    """
    os.makedirs(RUTA_KIOSKO_FOTOS, exist_ok=True)
    os.makedirs(RUTA_KIOSKO_VIDEOS, exist_ok=True)

    roms_existentes = {}
    for carpeta in set(EXT_ROMS.values()):
        d = os.path.join(RUTA_ROMS, carpeta)
        os.makedirs(d, exist_ok=True)
        roms_existentes[carpeta] = {f.lower() for f in os.listdir(d)}

    fotos_existentes = {f.lower() for f in os.listdir(RUTA_KIOSKO_FOTOS)}
    videos_existentes = {f.lower() for f in os.listdir(RUTA_KIOSKO_VIDEOS)}

    tareas_roms = []
    tareas_media = []
    carpetas_con_roms = set()

    # 1. Recorrer la USB: registrar ROMs nuevas y marcar carpetas con al menos 1 ROM
    for raiz_actual, dirs, archivos in os.walk(ruta_usb):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "System Volume Information"]
        for archivo in archivos:
            if archivo.startswith("."):
                continue
            ext = os.path.splitext(archivo).lower()
            if ext in EXT_ROMS:
                carpetas_con_roms.add(os.path.abspath(raiz_actual))
                carpeta_sis = EXT_ROMS[ext]
                if archivo.lower() not in roms_existentes[carpeta_sis]:
                    origen = os.path.join(raiz_actual, archivo)
                    destino = os.path.join(RUTA_ROMS, carpeta_sis, archivo)
                    tareas_roms.append((origen, destino))
                    roms_existentes[carpeta_sis].add(archivo.lower())

    # 2. Buscar fotos/videos nuevos en subcarpetas con ROMs (nunca en la raíz de la USB)
    raiz_usb_abs = os.path.abspath(ruta_usb)
    for carpeta in carpetas_con_roms:
        if carpeta == raiz_usb_abs:
            continue
        try:
            archivos = os.listdir(carpeta)
        except OSError:
            continue
        for archivo in archivos:
            if archivo.startswith("."):
                continue
            ext = os.path.splitext(archivo).lower()
            origen = os.path.join(carpeta, archivo)
            if not os.path.isfile(origen):
                continue
            if ext in EXT_FOTOS and archivo.lower() not in fotos_existentes:
                tareas_media.append((origen, os.path.join(RUTA_KIOSKO_FOTOS, archivo), "foto"))
                fotos_existentes.add(archivo.lower())
            elif ext in EXT_VIDEOS and archivo.lower() not in videos_existentes:
                tareas_media.append((origen, os.path.join(RUTA_KIOSKO_VIDEOS, archivo), "video"))
                videos_existentes.add(archivo.lower())

    return tareas_roms, tareas_media


def procesar_dispositivo(dev_node):
    os.makedirs(PUNTO_MONTAJE, exist_ok=True)
    subprocess.run(["umount", "-l", PUNTO_MONTAJE], stderr=subprocess.DEVNULL)

    res = subprocess.run(["mount", "-o", "ro,utf8", dev_node, PUNTO_MONTAJE], capture_output=True)
    if res.returncode != 0:
        res = subprocess.run(["mount", "-o", "ro", dev_node, PUNTO_MONTAJE], capture_output=True)
        if res.returncode != 0:
            return

    try:
        tareas_roms, tareas_media = escanear_usb(PUNTO_MONTAJE)
        if not tareas_roms and not tareas_media:
            print("USB analizada (%s): sin ROMs ni medios nuevos." % dev_node, flush=True)
            return

        estado_previo = leer(RUTA_ESTADO, "menu")
        if estado_previo == "jugando":
            guardar_y_cerrar_emulador()

        roms_ok = 0
        fotos_ok = 0
        videos_ok = 0

        for origen, destino in tareas_roms:
            try:
                shutil.copy2(origen, destino)
                roms_ok += 1
            except OSError as e:
                print("Error copiando ROM %s: %s" % (origen, e), flush=True)

        for origen, destino, tipo in tareas_media:
            try:
                shutil.copy2(origen, destino)
                if tipo == "foto":
                    fotos_ok += 1
                else:
                    videos_ok += 1
            except OSError as e:
                print("Error copiando media %s: %s" % (origen, e), flush=True)

        resumen = {
            "roms": roms_ok,
            "fotos": fotos_ok,
            "videos": videos_ok,
            "estaba_jugando": (estado_previo == "jugando"),
        }
        with open(RUTA_RESUMEN_USB, "w") as f:
            json.dump(resumen, f)

        notificar_menu()
    finally:
        subprocess.run(["umount", PUNTO_MONTAJE], stderr=subprocess.DEVNULL)


def vigilar_usb():
    context = pyudev.Context()
    monitor = pyudev.Monitor.from_netlink(context)
    monitor.filter_by(subsystem="block", device_type="partition")
    print("Vigilando puertos USB...", flush=True)

    for device in iter(monitor.poll, None):
        if device.action == "add":
            if device.get("ID_BUS") == "usb" or "usb" in device.device_path:
                dev_node = device.device_node
                time.sleep(1.5)
                procesar_dispositivo(dev_node)


if __name__ == "__main__":
    vigilar_usb()

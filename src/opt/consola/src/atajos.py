#!/usr/bin/env python3
#Atajos globales del gamepad: salir del juego y apagar
#Autor: Ariadna Osiris Sánchez Meza
import os, select, signal, subprocess, sys, time
from evdev import InputDevice, ecodes, list_devices

BOTON = ecodes.BTN_MODE   #botón Xbox
T_CORTO = 1.0   #menos de 1 s = pulsación corta
T_LARGO = 3.0   #3 s mantenido = apagar
RUTA_ESTADO = "/run/consola/estado"
RUTA_PID = "/run/consola/emulador.pid"
PRUEBA = "--prueba" in sys.argv  #en modo prueba no apaga la Pi

def buscar_gamepad():
    for ruta in list_devices():
        try:
            d = InputDevice(ruta)
            teclas = d.capabilities().get(ecodes.EV_KEY, [])
            if ecodes.BTN_SOUTH in teclas and BOTON in teclas:
                return d
        except OSError:
            pass
    return None

def leer(ruta, defecto=""):
    try:
        with open(ruta) as f:
            return f.read().strip()
    except OSError:
        return defecto

def cerrar_emulador():
    pid = leer(RUTA_PID)
    if pid.isdigit():
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            subprocess.run(["pkill", "-TERM", "-x", "mednafen"])
    else:
        subprocess.run(["pkill", "-TERM", "-x", "mednafen"])
    for _ in range(30): #espera hasta 3 s
        time.sleep(0.1)
        if subprocess.run(["pgrep", "-x", "mednafen"],
                          capture_output=True).returncode != 0:
            return
    subprocess.run(["pkill", "-KILL", "-x", "mednafen"])#si no cierra

def al_salir():
    print("Pulsación corta: salir del juego", flush=True)
    cerrar_emulador()

def al_apagar():
    print("Pulsación larga: apagar", flush=True)
    cerrar_emulador()
    if PRUEBA:
        print("(modo prueba: no se apaga)", flush=True)
        return
    subprocess.run(["systemctl", "poweroff"])

def vigilar():
    dev, inicio = None, None
    while True:
        if dev is None:
            dev = buscar_gamepad()
            if dev is None:
                time.sleep(1)
                continue
            print("Control:", dev.name, flush=True)
        try:
            r, _, _ = select.select([dev.fd], [], [], 0.1)
            if r:
                for ev in dev.read():
                    if ev.type == ecodes.EV_KEY and ev.code == BOTON:
                        if ev.value == 1:
                            inicio = time.time()
                        elif ev.value == 0 and inicio is not None:
                            corta = time.time() - inicio < T_CORTO
                            print("Soltado: corta=%s estado=%s pid=%s" % (corta, leer(RUTA_ESTADO, "menu"), leer(RUTA_PID)), flush=True)
                            if corta and leer(RUTA_ESTADO, "menu") == "jugando":
                                al_salir()
                            inicio = None
            if inicio is not None and time.time() - inicio >= T_LARGO:
                inicio = None
                al_apagar()
        except OSError: #el control se desconectó
            print("Control desconectado", flush=True)
            dev, inicio = None, None

if __name__ == "__main__":
    vigilar()

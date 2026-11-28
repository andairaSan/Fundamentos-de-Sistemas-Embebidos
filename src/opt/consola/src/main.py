#!/usr/bin/env python3
#Menú principal de la consola retro (Raspberry Pi 3B)
#Muestra los juegos por sistema, se maneja solo con el gamepad y lanza Mednafen.
#Autor: Ariadna Osiris Sánchez Meza 
import json
import os
import signal
import subprocess
import sys
import threading
import time

os.environ.setdefault("SDL_VIDEODRIVER", "kmsdrm") #salida directa, sin servidor X
import pygame

import kiosko
import ui

#Rutas (integración con la Parte 2) 
RAIZ = "/opt/consola"
RUTA_ROMS = os.path.join(RAIZ, "roms")
RUTA_LOGO = os.path.join(RAIZ, "assets", "logo.png")
DIR_ESTADO = "/run/consola"
RUTA_ESTADO = os.path.join(DIR_ESTADO, "estado")
RUTA_PID_EMU = os.path.join(DIR_ESTADO, "emulador.pid")
RUTA_PID_MENU = os.path.join(DIR_ESTADO, "menu.pid")
RUTA_RESUMEN_USB = os.path.join(DIR_ESTADO, "usb_resumen.json")

#Nombre en pantalla, carpeta y extensiones de cada sistema
SISTEMAS = [
    ("NES", "nes", (".nes",)),
    ("SNES", "snes", (".sfc", ".smc")),
    ("GBA", "gba", (".gba",)),
]

#Botones del Xbox según SDL 
BTN_A, BTN_B, BTN_LB, BTN_RB, BTN_SELECT, BTN_MENU = 0, 1, 4, 5, 6, 7

ZONA_MUERTA = 0.6 #palanca: a partir de aquí cuenta como movimiento
REPETIR_INICIO = 0.40 #segundos antes de empezar a repetir al mantener
REPETIR = 0.15 #segundos entre repeticiones
TIEMPO_INACTIVIDAD = 60 #segundos sin actividad para lanzar el kiosko automáticamente
DEPURAR = "--depurar" in sys.argv


def escribir(ruta, contenido):
    try:
        with open(ruta, "w") as f:
            f.write(contenido)
    except OSError as e:
        print("No se pudo escribir", ruta, e, flush=True)


def borrar(ruta):
    try:
        os.remove(ruta)
    except OSError:
        pass


def nombre_bonito(archivo):
    base = os.path.splitext(archivo)[0]
    return base.replace("_", " ").replace("-", " ").title()


def listar_roms(carpeta, extensiones):
    """Devuelve [(nombre en pantalla, ruta)] ordenado, sin archivos ocultos."""
    salida = []
    try:
        archivos = os.listdir(carpeta)
    except OSError:
        return salida
    for archivo in archivos:
        if archivo.startswith("."):
            continue
        if archivo.lower().endswith(extensiones):
            salida.append((nombre_bonito(archivo), os.path.join(carpeta, archivo)))
    salida.sort(key=lambda t: t[0].lower())
    return salida


class Menu:
    def __init__(self):
        os.environ["HOME"] = RAIZ  #Ruta constante para que Mednafen guarde
        os.makedirs(DIR_ESTADO, exist_ok=True)
        escribir(RUTA_PID_MENU, str(os.getpid()))
        escribir(RUTA_ESTADO, "menu")
        pygame.init()
        self.joys = {}
        self.sistema = 0
        self.seleccion = [0] * len(SISTEMAS)
        self.modo = "menu"  #menu | apagar | usb_importado | continuar_juego
        self.opcion_dialogo = 0
        self.roms = []
        self.recargar = False
        self.notificacion_usb = False
        self.resumen_usb = None
        self._dir_prev = (0, 0)
        self._t_prox = 0.0
        self._ultimo_uso = time.time()
        self.corriendo = True
        self.crear_pantalla()
        self.abrir_joysticks()
        self.recargar_roms()
        signal.signal(signal.SIGUSR1, self._pedir_recarga)
        signal.signal(signal.SIGUSR2, self._pedir_dialogo_usb)

    #pantalla y control
    def crear_pantalla(self):
        os.environ["HOME"] = RAIZ
        ultimo_error = None
        for _ in range(25):#reintenta hasta 5 s si mpv/mednafen aún está soltando DRM
            try:
                if not pygame.display.get_init():
                    pygame.display.init()
                self.pantalla = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                pygame.mouse.set_visible(False)
                self.logo = ui.cargar_logo(RUTA_LOGO, self.pantalla)
                return
            except pygame.error as e:
                ultimo_error = e
                pygame.display.quit()
                time.sleep(0.2)
        raise ultimo_error

    def abrir_joysticks(self):
        pygame.joystick.quit()
        pygame.joystick.init()
        self.joys = {}
        for i in range(pygame.joystick.get_count()):
            try:
                j = pygame.joystick.Joystick(i)
                self.joys[j.get_instance_id()] = j
            except pygame.error:
                pass

    def _pedir_recarga(self, *_):
        self.recargar = True

    def _pedir_dialogo_usb(self, *_):
        self.notificacion_usb = True

    def recargar_roms(self):
        self.roms = [listar_roms(os.path.join(RUTA_ROMS, carpeta), ext)
                     for _, carpeta, ext in SISTEMAS]
        for i, lista in enumerate(self.roms):
            self.seleccion[i] = min(self.seleccion[i], max(0, len(lista) - 1))

    #entrada 
    def direccion(self):
        """Cruceta y palanca izquierda combinadas: (dx, dy), dy positivo = abajo."""
        dx = dy = 0
        for j in self.joys.values():
            try:
                if j.get_numhats() > 0:
                    hx, hy = j.get_hat(0)
                    dx += hx
                    dy -= hy
                if j.get_numaxes() >= 2:
                    ax, ay = j.get_axis(0), j.get_axis(1)
                    if abs(ax) > ZONA_MUERTA:
                        dx += 1 if ax > 0 else -1
                    if abs(ay) > ZONA_MUERTA:
                        dy += 1 if ay > 0 else -1
            except pygame.error:
                pass
        return max(-1, min(1, dx)), max(-1, min(1, dy))

    def mover(self, dx, dy):
        self._ultimo_uso = time.time()
        if self.modo == "apagar":
            if dx:
                self.opcion_dialogo = (self.opcion_dialogo + dx) % 2
            return
        if self.modo == "usb_importado":
            if dx:
                total_ops = 2 if (self.resumen_usb and self.resumen_usb.get("estaba_jugando")) else 1
                self.opcion_dialogo = (self.opcion_dialogo + dx) % total_ops
            return
        if dx:
            self.sistema = (self.sistema + dx) % len(SISTEMAS)
        if dy:
            n = len(self.roms[self.sistema])
            if n:
                self.seleccion[self.sistema] = max(0, min(n - 1, self.seleccion[self.sistema] + dy))

    def procesar_direccion(self):
        dx, dy = self.direccion()
        ahora = time.time()
        if (dx, dy) == (0, 0):
            self._dir_prev = (0, 0)
            return
        if (dx, dy) != self._dir_prev:
            self._dir_prev = (dx, dy)
            self._t_prox = ahora + REPETIR_INICIO
            self.mover(dx, dy)
        elif ahora >= self._t_prox:
            self._t_prox = ahora + REPETIR
            self.mover(dx, dy)

    def boton(self, b):
        self._ultimo_uso = time.time()
        if DEPURAR:
            print("Botón", b, flush=True)

        if self.modo == "apagar":
            if b == BTN_B:
                self.modo = "menu"
            elif b == BTN_A:
                if self.opcion_dialogo == 1:
                    self.apagar()
                else:
                    self.modo = "menu"
            return

        if self.modo == "usb_importado":
            if b == BTN_A:
                if self.resumen_usb and self.resumen_usb.get("estaba_jugando") and self.opcion_dialogo == 0:
                    self.modo = "continuar_juego"
                else:
                    self.modo = "menu"
            elif b == BTN_B:
                self.modo = "menu"
            return

        if b == BTN_A:
            self.lanzar()
        elif b == BTN_LB:
            self.mover(-1, 0)
        elif b == BTN_RB:
            self.mover(1, 0)
        elif b == BTN_SELECT:
            self.lanzar_kiosko()
        elif b == BTN_MENU:
            self.modo = "apagar"
            self.opcion_dialogo = 0

    #acciones
    def _cargar_resumen_usb(self):
        try:
            with open(RUTA_RESUMEN_USB) as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            return {"roms": 0, "fotos": 0, "videos": 0, "estaba_jugando": False}

    def _abrir_dialogo_usb(self, desde_juego=False):
        self.resumen_usb = self._cargar_resumen_usb()
        self.opcion_dialogo = 0
        self.modo = "usb_importado"
        if desde_juego:
            self._dir_prev = (0, 0)
            reloj = pygame.time.Clock()
            while self.modo == "usb_importado" and self.corriendo:
                for e in pygame.event.get():
                    if e.type == pygame.QUIT:
                        self.corriendo = False
                    elif e.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                        self.abrir_joysticks()
                    elif e.type == pygame.JOYBUTTONDOWN:
                        self.boton(e.button)
                self.procesar_direccion()
                self.dibujar()
                reloj.tick(30)

    def _cargar_estado_mednafen(self):
        """Espera a que Mednafen abra la ROM y pulsa F7 para restaurar el Save State."""
        time.sleep(1.2)
        try:
            from evdev import UInput, ecodes
            with UInput({ecodes.EV_KEY: [ecodes.KEY_F7]}, name="consola-kbd") as ui_kbd:
                time.sleep(0.1)
                ui_kbd.write(ecodes.EV_KEY, ecodes.KEY_F7, 1)
                ui_kbd.syn()
                time.sleep(0.05)
                ui_kbd.write(ecodes.EV_KEY, ecodes.KEY_F7, 0)
                ui_kbd.syn()
        except Exception as e:
            print("No se pudo enviar F7:", e, flush=True)

    def lanzar_kiosko(self):
        print("Iniciando modo kiosko...", flush=True)
        escribir(RUTA_ESTADO, "kiosko")
        k = kiosko.Kiosko(self.pantalla)
        k.ejecutar()
        escribir(RUTA_ESTADO, "menu")
        self.pantalla = k.pantalla
        self.logo = ui.cargar_logo(RUTA_LOGO, self.pantalla)
        self.abrir_joysticks()
        self.recargar_roms()
        self._dir_prev = (0, 0)
        self._ultimo_uso = time.time()

    def lanzar(self):
        lista = self.roms[self.sistema]
        if not lista:
            return
        nombre, ruta = lista[self.seleccion[self.sistema]]
        reanudar_partida = False

        while True:
            print("Lanzando:", ruta, flush=True)
            escribir(RUTA_ESTADO, "jugando")
            pygame.display.quit() #libera la pantalla para el emulador
            try:
                env = os.environ.copy()
                env["HOME"] = RAIZ
                proc = subprocess.Popen(["mednafen", ruta], env=env)
                escribir(RUTA_PID_EMU, str(proc.pid))
                if reanudar_partida:
                    threading.Thread(target=self._cargar_estado_mednafen, daemon=True).start()
                    reanudar_partida = False
                proc.wait()
            except OSError as e:
                print("No se pudo abrir Mednafen:", e, flush=True)
            finally:
                borrar(RUTA_PID_EMU)
                escribir(RUTA_ESTADO, "menu")
                time.sleep(0.4)
                self.crear_pantalla()
                self.abrir_joysticks()
                self.recargar_roms()
                self._dir_prev = (0, 0)
                self._ultimo_uso = time.time()

            if self.notificacion_usb:
                self.notificacion_usb = False
                self._abrir_dialogo_usb(desde_juego=True)
                if self.modo == "continuar_juego":
                    self.modo = "menu"
                    reanudar_partida = True
                    continue
                self.modo = "menu"
            break

    def apagar(self):
        print("Apagando...", flush=True)
        escribir(RUTA_ESTADO, "apagando")
        subprocess.run(["sudo", "systemctl", "poweroff"])

    # dibujo
    def dibujar(self):
        p = self.pantalla
        ui.dibujar_cabecera(p, self.logo, "CONSOLA RETRO")
        ui.dibujar_pestanas(p, [s[0] for s in SISTEMAS], self.sistema, ui.px(p, 150))
        lista = self.roms[self.sistema]
        if lista:
            ui.dibujar_lista(p, [n for n, _ in lista], self.seleccion[self.sistema],
                             ui.px(p, 230), p.get_height() - ui.px(p, 110))
            ui.texto(p, "%d / %d" % (self.seleccion[self.sistema] + 1, len(lista)),
                     ui.px(p, 30), ui.GRIS, p.get_width() - ui.px(p, 60), ui.px(p, 195), derecha=True)
        else:
            ui.dibujar_mensaje(p, "No hay juegos de %s" % SISTEMAS[self.sistema][0],
                               "Inserta una memoria USB con ROMs")
        if not self.joys:
            ui.texto(p, "Conecta un control", ui.px(p, 36), ui.ALERTA,
                     p.get_width() - ui.px(p, 40), ui.px(p, 40), derecha=True)
        ui.dibujar_pie(p, "Cruceta: elegir   A: jugar   LB/RB: consola   Select: reel   Menu: apagar")

        if self.modo == "apagar":
            ui.dibujar_dialogo(p, "¿Apagar la consola?",
                               ["Se cerrará el sistema de forma segura."],
                               ["Cancelar", "Apagar"], self.opcion_dialogo)
        elif self.modo == "usb_importado" and self.resumen_usb:
            r = self.resumen_usb
            lineas = ["Se importaron %d juego(s) nuevo(s)." % r.get("roms", 0)]
            if r.get("fotos") or r.get("videos"):
                lineas.append("Kiosko: +%d foto(s), +%d video(s)." % (r.get("fotos", 0), r.get("videos", 0)))
            opciones = ["Continuar jugando", "Salir al menú"] if r.get("estaba_jugando") else ["Aceptar"]
            ui.dibujar_dialogo(p, "Importación USB completada", lineas, opciones, self.opcion_dialogo)

        pygame.display.flip()

    #ciclo principal
    def correr(self):
        reloj = pygame.time.Clock()
        while self.corriendo:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    self.corriendo = False
                elif e.type in (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED):
                    self.abrir_joysticks()
                elif e.type == pygame.JOYBUTTONDOWN:
                    self.boton(e.button)

            self.procesar_direccion()

            if self.recargar:
                self.recargar = False
                self.recargar_roms()

            if self.notificacion_usb:
                self.notificacion_usb = False
                self.recargar_roms()
                self._abrir_dialogo_usb(desde_juego=False)

            if self.modo == "menu" and (time.time() - self._ultimo_uso >= TIEMPO_INACTIVIDAD):
                self.lanzar_kiosko()

            self.dibujar()
            reloj.tick(30)
        self.cerrar()

    def cerrar(self):
        borrar(RUTA_PID_MENU)
        escribir(RUTA_ESTADO, "salida")
        pygame.quit()


if __name__ == "__main__":
    menu = Menu()
    try:
        menu.correr()
    except KeyboardInterrupt:
        menu.cerrar()

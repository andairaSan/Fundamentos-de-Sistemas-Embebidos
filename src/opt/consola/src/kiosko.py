#!/usr/bin/env python3
# kiosko.py — Carrusel de fotos y videos en modo kiosko para la consola retro
import os
import queue
import subprocess as sp
import time
import pygame

# Rutas sincronizadas con usb_roms.py
RAIZ_KIOSKO = "/opt/consola/kiosko"
PICTURES_PATH = os.path.join(RAIZ_KIOSKO, "fotos")
VIDEOS_DIR = os.path.join(RAIZ_KIOSKO, "videos")

EXT_FOTOS = (".jpg", ".jpeg", ".png")
EXT_VIDEOS = (".mp4", ".mkv", ".avi", ".mov")

PHOTO_SECS = 5.0
VOL_STEP = 10
TICK = 0.05

PINS = {
    "prev": 2,
    "next": 3,
    "stop": 4,
    "pause": 17,
    "vol_up": 27,
    "vol_down": 22,
}


class Kiosko:
    def __init__(self, pantalla):
        self.pantalla = pantalla
        self.cmds = queue.Queue()
        self.master_volume = 100
        self.activo = True
        self.buttons = self._setup_buttons()

    def _listar_archivos(self, carpeta, extensiones):
        try:
            archivos = sorted(os.listdir(carpeta))
        except OSError:
            return []
        return [
            os.path.join(carpeta, f)
            for f in archivos
            if not f.startswith(".") and f.lower().endswith(extensiones)
        ]

    def _setup_buttons(self):
        try:
            from gpiozero import Button
        except ImportError:
            return []

        botones = []
        config = [
            (PINS["prev"], "prev", False),
            (PINS["next"], "next", False),
            (PINS["stop"], "exit", False),
            (PINS["pause"], "pause", False),
            (PINS["vol_up"], "vol_up", True),
            (PINS["vol_down"], "vol_down", True),
        ]

        for pin, cmd, repeat in config:
            try:
                b = Button(pin, bounce_time=0.05, hold_time=0.3, hold_repeat=repeat)
                if repeat:
                    b.when_held = lambda c=cmd: self.cmds.put(c)
                b.when_pressed = lambda c=cmd: self.cmds.put(c)
                botones.append(b)
            except Exception as e:
                print(f"Pin GPIO {pin} omitido ({cmd}): {e}", flush=True)

        return botones

    def _mostrar_imagen(self, ruta):
        try:
            img = pygame.image.load(ruta)
            img = img.convert_alpha() if img.get_alpha() else img.convert()
            sw, sh = self.pantalla.get_size()
            iw, ih = img.get_size()
            escala = min(sw / iw, sh / ih)
            nw, nh = max(1, int(iw * escala)), max(1, int(ih * escala))
            try:
                img = pygame.transform.smoothscale(img, (nw, nh))
            except ValueError:
                img = pygame.transform.scale(img, (nw, nh))
            self.pantalla.fill((0, 0, 0))
            self.pantalla.blit(img, ((sw - nw) // 2, (sh - nh) // 2))
            pygame.display.flip()
        except Exception as e:
            print("Error cargando imagen:", ruta, e, flush=True)

    def _reproducir_video(self, ruta):
        # Libera Pygame para que mpv tome acceso directo a DRM
        pygame.display.quit()
        try:
            sp.run([
                "mpv", "--no-terminal", "--really-quiet",
                "--ao=alsa", "--vo=drm", "--fs",
                f"--volume={self.master_volume}", ruta
            ])
        finally:
            # Espera a que mpv libere el dispositivo DRM antes de retomar Pygame
            for _ in range(25):
                try:
                    pygame.display.init()
                    self.pantalla = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    pygame.mouse.set_visible(False)
                    return
                except pygame.error:
                    pygame.display.quit()
                    time.sleep(0.2)

    def _revisar_salidas_rapidas(self):
        """Devuelve True si el usuario presionó cualquier botón para salir al menú."""
        for e in pygame.event.get():
            if e.type in (pygame.JOYBUTTONDOWN, pygame.KEYDOWN):
                self.activo = False
                return True
        try:
            cmd = self.cmds.get_nowait()
            if cmd == "exit":
                self.activo = False
                return True
        except queue.Empty:
            pass
        return False

    def ejecutar(self):
        os.makedirs(PICTURES_PATH, exist_ok=True)
        os.makedirs(VIDEOS_DIR, exist_ok=True)

        # 1. Reproducir los videos disponibles en /opt/consola/kiosko/videos
        videos = self._listar_archivos(VIDEOS_DIR, EXT_VIDEOS)
        for vid in videos:
            if not self.activo or self._revisar_salidas_rapidas():
                break
            self._reproducir_video(vid)

        # 2. Carrusel continuo con las fotos disponibles en /opt/consola/kiosko/fotos
        idx = 0
        paused = False

        while self.activo:
            photo_list = self._listar_archivos(PICTURES_PATH, EXT_FOTOS)

            if not photo_list:
                self.pantalla.fill((0, 0, 0))
                pygame.display.flip()
                time.sleep(0.3)
                self._revisar_salidas_rapidas()
                continue

            idx %= len(photo_list)
            self._mostrar_imagen(photo_list[idx])
            elapsed = 0.0
            last = time.monotonic()

            while elapsed < PHOTO_SECS and self.activo:
                time.sleep(TICK)
                now = time.monotonic()
                dt = now - last
                last = now

                for e in pygame.event.get():
                    if e.type in (pygame.JOYBUTTONDOWN, pygame.KEYDOWN):
                        self.activo = False
                        break

                try:
                    cmd = self.cmds.get_nowait()
                except queue.Empty:
                    cmd = None

                if cmd == "exit":
                    self.activo = False
                elif cmd == "next":
                    idx = (idx + 1) % len(photo_list)
                    break
                elif cmd == "prev":
                    idx = (idx - 1) % len(photo_list)
                    break
                elif cmd == "pause":
                    paused = not paused
                elif cmd == "vol_up":
                    self.master_volume = min(100, self.master_volume + VOL_STEP)
                elif cmd == "vol_down":
                    self.master_volume = max(0, self.master_volume - VOL_STEP)

                if not paused:
                    elapsed += dt
            else:
                idx = (idx + 1) % len(photo_list)

        for b in self.buttons:
            b.close()

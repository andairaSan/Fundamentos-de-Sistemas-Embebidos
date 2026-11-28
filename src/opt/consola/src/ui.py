#!/usr/bin/env python3
#Funciones de dibujo reutilizables del menú de la consola retro.
#La pantalla de aviso de la importación por USB (Parte 2) usa estas mismas funciones.
#Autor: Ariadna Osiris Sánchez Meza · 
import os
import pygame

FONDO = (14, 16, 36)
PANEL = (32, 38, 78)
TEXTO = (240, 240, 250)
GRIS = (130, 135, 165)
ACENTO = (0, 200, 255)
ALERTA = (255, 190, 60)

_fuentes = {}


def px(pantalla, n):
    """Escala un tamaño pensado para 720 px de alto a la pantalla real."""
    return max(1, int(n * pantalla.get_height() / 720.0))


def fuente(tam):
    """Fuente por defecto de Pygame (viene incluida, no depende del sistema)."""
    if tam not in _fuentes:
        _fuentes[tam] = pygame.font.Font(None, tam)
    return _fuentes[tam]


def texto(pantalla, cadena, tam, color, x, y, centrado=False, derecha=False):
    """Dibuja texto. Devuelve su rectángulo."""
    img = fuente(tam).render(cadena, True, color)
    rect = img.get_rect()
    if centrado:
        rect.midtop = (x, y)
    elif derecha:
        rect.topright = (x, y)
    else:
        rect.topleft = (x, y)
    pantalla.blit(img, rect)
    return rect


def cargar_logo(ruta, pantalla):
    """Carga el logo con escalado de vecino más cercano (los píxeles quedan nítidos)."""
    if not os.path.exists(ruta):
        return None
    try:
        img = pygame.image.load(ruta).convert_alpha()
        alto = px(pantalla, 90)
        ancho = int(img.get_width() * alto / img.get_height())
        return pygame.transform.scale(img, (ancho, alto))
    except (pygame.error, OSError):
        return None


def dibujar_cabecera(pantalla, logo, titulo):
    pantalla.fill(FONDO)
    x = px(pantalla, 30)
    if logo:
        pantalla.blit(logo, (x, px(pantalla, 20)))
        x += logo.get_width() + px(pantalla, 20)
    texto(pantalla, titulo, px(pantalla, 64), TEXTO, x, px(pantalla, 40))


def dibujar_pestanas(pantalla, nombres, activa, y):
    n = len(nombres)
    for i, nombre in enumerate(nombres):
        cx = int(pantalla.get_width() * (i + 0.5) / n)
        color = ACENTO if i == activa else GRIS
        rect = texto(pantalla, nombre, px(pantalla, 46), color, cx, y, centrado=True)
        if i == activa:
            pygame.draw.rect(pantalla, ACENTO,
                             (rect.left, rect.bottom + px(pantalla, 4),
                              rect.width, px(pantalla, 4)))


def dibujar_lista(pantalla, items, seleccion, y_ini, y_fin):
    """Lista vertical con la fila seleccionada resaltada y desplazamiento."""
    alto_fila = px(pantalla, 54)
    filas = max(1, (y_fin - y_ini) // alto_fila)
    inicio = max(0, min(seleccion - filas // 2, max(0, len(items) - filas)))
    margen = px(pantalla, 60)
    for i in range(inicio, min(len(items), inicio + filas)):
        y = y_ini + (i - inicio) * alto_fila
        if i == seleccion:
            pygame.draw.rect(pantalla, PANEL,
                             (margen, y, pantalla.get_width() - 2 * margen, alto_fila - 6),
                             border_radius=8)
            pygame.draw.rect(pantalla, ACENTO,
                             (margen, y, px(pantalla, 8), alto_fila - 6))
            color = TEXTO
        else:
            color = GRIS
        texto(pantalla, items[i], px(pantalla, 40), color,
              margen + px(pantalla, 30), y + px(pantalla, 10))
    return inicio, filas


def dibujar_pie(pantalla, cadena):
    texto(pantalla, cadena, px(pantalla, 30), GRIS,
          pantalla.get_width() // 2, pantalla.get_height() - px(pantalla, 50),
          centrado=True)


def dibujar_mensaje(pantalla, titulo, subtitulo=None, color=TEXTO):
    """Mensaje grande al centro (por ejemplo, cuando no hay juegos)."""
    cx, cy = pantalla.get_width() // 2, pantalla.get_height() // 2
    texto(pantalla, titulo, px(pantalla, 48), color, cx, cy - px(pantalla, 30), centrado=True)
    if subtitulo:
        texto(pantalla, subtitulo, px(pantalla, 32), GRIS, cx, cy + px(pantalla, 25), centrado=True)


def dibujar_dialogo(pantalla, titulo, lineas, opciones, seleccion):
    """Cuadro con título, líneas de texto y opciones horizontales (la elegida resaltada)."""
    velo = pygame.Surface(pantalla.get_size(), pygame.SRCALPHA)
    velo.fill((0, 0, 0, 170))
    pantalla.blit(velo, (0, 0))
    ancho, alto = int(pantalla.get_width() * 0.6), px(pantalla, 120 + 40 * len(lineas) + 110)
    x = (pantalla.get_width() - ancho) // 2
    y = (pantalla.get_height() - alto) // 2
    pygame.draw.rect(pantalla, PANEL, (x, y, ancho, alto), border_radius=14)
    pygame.draw.rect(pantalla, ACENTO, (x, y, ancho, alto), width=3, border_radius=14)
    texto(pantalla, titulo, px(pantalla, 52), TEXTO, x + ancho // 2, y + px(pantalla, 25), centrado=True)
    ly = y + px(pantalla, 100)
    for linea in lineas:
        texto(pantalla, linea, px(pantalla, 34), GRIS, x + ancho // 2, ly, centrado=True)
        ly += px(pantalla, 40)
    n = len(opciones)
    for i, op in enumerate(opciones):
        cx = x + int(ancho * (i + 0.5) / n)
        color = ACENTO if i == seleccion else GRIS
        rect = texto(pantalla, op, px(pantalla, 44), color, cx, y + alto - px(pantalla, 85), centrado=True)
        if i == seleccion:
            pygame.draw.rect(pantalla, ACENTO,
                             (rect.left, rect.bottom + px(pantalla, 4), rect.width, px(pantalla, 4)))

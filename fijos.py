"""Piezas fijas de Instagram: 3 posts para fijar en el perfil y tapas de historias destacadas.
Salida en ig/fijos/. Se corre una vez (o cuando cambie el diseño)."""
import os
from PIL import Image, ImageDraw, ImageFont

ROJO, NEGRO, BLANCO, GRIS, OSCURO = (230, 30, 40), (11, 12, 14), (245, 246, 248), (150, 158, 168), (28, 30, 34)
F_LOGO, F_BOLD, F_REG = "ArchivoBlack-Regular.ttf", "Inter-ExtraBold.ttf", "Inter-Medium.ttf"
f = lambda p, s: ImageFont.truetype(p, s)
W, H = 1080, 1350
OUT = "ig/fijos"
WEB = "propiemaps.com.ar"


# ---------- íconos simples (trazo blanco) ----------
def icono(d, nombre, cx, cy, r, color=BLANCO, w=None):
    w = w or max(6, r // 7)
    L = lambda pts: d.line(pts, fill=color, width=w, joint="curve")
    if nombre == "casa":
        L([(cx - r, cy - r * .05), (cx, cy - r * .85), (cx + r, cy - r * .05)])
        L([(cx - r * .7, cy - r * .3), (cx - r * .7, cy + r * .75), (cx + r * .7, cy + r * .75), (cx + r * .7, cy - r * .3)])
        L([(cx - r * .2, cy + r * .75), (cx - r * .2, cy + r * .25), (cx + r * .2, cy + r * .25), (cx + r * .2, cy + r * .75)])
    elif nombre == "llave":
        d.ellipse((cx - r * .9, cy - r * .55, cx - r * .1, cy + r * .25), outline=color, width=w)
        L([(cx - r * .1, cy - r * .15), (cx + r * .9, cy - r * .15)])
        L([(cx + r * .55, cy - r * .15), (cx + r * .55, cy + r * .3)])
        L([(cx + r * .85, cy - r * .15), (cx + r * .85, cy + r * .2)])
    elif nombre == "pin":
        d.ellipse((cx - r * .6, cy - r * .9, cx + r * .6, cy + r * .3), outline=color, width=w)
        L([(cx - r * .5, cy), (cx, cy + r * .9), (cx + r * .5, cy)])
        d.ellipse((cx - r * .18, cy - r * .48, cx + r * .18, cy - r * .12), outline=color, width=w)
    elif nombre == "estrella":
        import math
        pts = []
        for i in range(11):
            a = -math.pi / 2 + i * math.pi / 5
            rr = r * (.9 if i % 2 == 0 else .38)
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        L(pts)
    elif nombre == "martillo":
        L([(cx - r * .7, cy + r * .8), (cx + r * .25, cy - r * .15)])
        d.polygon([(cx - r * .05, cy - r * .75), (cx + r * .85, cy + r * .15), (cx + r * .55, cy + r * .45), (cx - r * .35, cy - r * .45)], outline=color, width=w)
    elif nombre == "auto":
        d.rounded_rectangle((cx - r * .9, cy - r * .1, cx + r * .9, cy + r * .5), radius=r * .15, outline=color, width=w)
        L([(cx - r * .6, cy - r * .1), (cx - r * .35, cy - r * .6), (cx + r * .35, cy - r * .6), (cx + r * .6, cy - r * .1)])
        d.ellipse((cx - r * .65, cy + r * .35, cx - r * .25, cy + r * .75), outline=color, width=w)
        d.ellipse((cx + r * .25, cy + r * .35, cx + r * .65, cy + r * .75), outline=color, width=w)
    elif nombre == "mas":
        L([(cx, cy - r * .8), (cx, cy + r * .8)]); L([(cx - r * .8, cy), (cx + r * .8, cy)])
    elif nombre == "lupa":
        d.ellipse((cx - r * .8, cy - r * .8, cx + r * .3, cy + r * .3), outline=color, width=w)
        L([(cx + r * .15, cy + r * .15), (cx + r * .85, cy + r * .85)])
    elif nombre == "chispa":
        L([(cx, cy - r * .9), (cx, cy + r * .9)]); L([(cx - r * .9, cy), (cx + r * .9, cy)])
        L([(cx - r * .55, cy - r * .55), (cx + r * .55, cy + r * .55)]); L([(cx - r * .55, cy + r * .55), (cx + r * .55, cy - r * .55)])


def tapa(nombre, archivo):
    """Tapa de destacada: 1080x1920, el círculo central es lo que se ve en el perfil."""
    im = Image.new("RGB", (1080, 1920), NEGRO)
    d = ImageDraw.Draw(im)
    d.ellipse((240, 660, 840, 1260), fill=OSCURO, outline=ROJO, width=18)
    icono(d, nombre, 540, 960, 170)
    im.save(f"{OUT}/destacadas/{archivo}.jpg", quality=92)


def lamina(titulo_chico, titulo_grande, cuerpo, icon, n, total, cta=None):
    im = Image.new("RGB", (W, H), NEGRO)
    d = ImageDraw.Draw(im)
    d.text((80, 80), "propiemaps", font=f(F_LOGO, 46), fill=ROJO)
    d.ellipse((W - 240, 60, W - 80, 220), fill=OSCURO, outline=ROJO, width=8)
    icono(d, icon, W - 160, 140, 48, w=8)
    y = 380
    if titulo_chico:
        d.text((80, y), titulo_chico, font=f(F_REG, 62), fill=BLANCO); y += 86
    for linea in titulo_grande.split("\n"):
        d.text((80, y), linea, font=f(F_BOLD, 92), fill=BLANCO); y += 106
    d.rectangle((80, y + 24, 200, y + 34), fill=ROJO)
    y += 90
    for linea in cuerpo.split("\n"):
        d.text((80, y), linea, font=f(F_REG, 44), fill=GRIS); y += 62
    if cta:
        d.text((80, H - 210), cta, font=f(F_BOLD, 46), fill=ROJO)
    d.text((80, H - 130), WEB, font=f(F_REG, 34), fill=GRIS)
    if total > 1:
        d.text((W - 200, H - 130), f"{n}/{total}" + ("  →" if n < total else ""), font=f(F_BOLD, 38), fill=BLANCO)
    return im


POSTS = {
    "1-como-encontrar": [
        ("Cómo encontrar", "TU PRÓXIMA\nCASA EN\n2 SEGUNDOS", "todas las propiedades de rosario\ny zona, en un solo mapa", "lupa", "¡deslizá!"),
        ("", "Entrá al mapa", "link en la bio → propiemaps.com.ar\nno hace falta registrarse\nes 100% gratis", "pin", None),
        ("", "Filtrá como\nquieras", "venta o alquiler · tipo · dormitorios\nprecio · barrio · inmobiliaria\nsolo con foto · nuevas de hoy", "lupa", None),
        ("", "Tocá y\nconsultá directo", "cada propiedad te lleva al aviso\nde la inmobiliaria que la publica.\nsin intermediarios", "casa", "buscá la tuya hoy"),
    ],
    "2-publica-gratis": [
        ("Publicá", "TU PROPIEDAD\nGRATIS", "inmobiliarias y dueños de\nrosario y zona", "mas", "¡deslizá!"),
        ("", "¿Sos\ninmobiliaria?", "tus propiedades ya pueden estar\nen el mapa, actualizadas solas\ntodos los días", "casa", None),
        ("", "¿Querés\ndestacar?", "escribinos y tus propiedades\naparecen primero en el mapa\ny en nuestras redes", "estrella", None),
        ("", "Escribinos", "por mensaje directo o a\npropiemap.equipo@gmail.com", "chispa", "es sin costo"),
    ],
    "3-que-es": [
        ("Qué es", "PROPIEMAPS", "el mapa de todas las propiedades\nde rosario y zona", "pin", "¡deslizá!"),
        ("", "Todo junto,\ntodo al día", "juntamos lo que publican las\ninmobiliarias y lo actualizamos\ncada mañana", "chispa", None),
        ("", "Rosario y zona", "centro · fisherton · funes · roldán\nbaigorria · pueblo esther · vgg\ny más", "pin", None),
        ("", "Seguinos", "todos los días: lo nuevo,\nlo más barato y las mejores\noportunidades", "estrella", "activá las notificaciones"),
    ],
}

DESTACADAS = [("chispa", "nuevas-hoy"), ("casa", "ventas"), ("llave", "alquileres"), ("pin", "funes"),
              ("martillo", "flipping"), ("auto", "cocheras"), ("lupa", "como-usar"), ("mas", "publica-gratis")]

def generar():
    os.makedirs(f"{OUT}/destacadas", exist_ok=True)
    for icon, nombre in DESTACADAS:
        tapa(icon, nombre)
    for post, laminas in POSTS.items():
        os.makedirs(f"{OUT}/{post}", exist_ok=True)
        for i, (chico, grande, cuerpo, icon, cta) in enumerate(laminas, 1):
            lamina(chico, grande, cuerpo, icon, i, len(laminas), cta).save(f"{OUT}/{post}/{i:02d}.jpg", quality=92)
    print("fijos ok")


if __name__ == "__main__":
    generar()

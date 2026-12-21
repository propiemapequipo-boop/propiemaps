"""Genera los posts de Instagram del día a partir de capa_mapa.csv.

Salida en ig/hoy/:
  <tema>/01.jpg ... (carrusel 1080x1350) + <tema>/texto.txt (caption con menciones)
  reel/reel.mp4 (1080x1920, varias propiedades de distintas inmobiliarias) + reel/texto.txt
Corre en GitHub Actions (instagram.yml). Necesita Pillow y ffmpeg.
"""
import csv, os, io, re, shutil, random, subprocess, urllib.request, datetime
from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1080, 1350
RW, RH = 1080, 1920
ROJO, NEGRO, BLANCO, GRIS = (230, 30, 40), (11, 12, 14), (245, 246, 248), (150, 158, 168)
F_LOGO = "ArchivoBlack-Regular.ttf"
F_BOLD = "Inter-ExtraBold.ttf"
F_REG = "Inter-Medium.ttf"
WEB = "propiemapequipo-boop.github.io/propiemaps"
UA = "Mozilla/5.0 (Propiemaps)"

# Instagram de cada inmobiliaria (de nuestra base). Sin handle: se nombra en el texto.
IG = {
    "Paganini": "paganini.inmobiliaria", "Giaganti": "giaganti.inmobiliaria", "Vanzini": "vanzinipropiedades",
    "Uno Propiedades": "unopropiedades", "CoSa Propiedades": "cosa_propiedades", "Gana Propiedades": "gana.propiedades",
    "Imperia Propiedades": "imperiapropiedades", "Farina Inmobiliaria": "farina_inmobiliaria",
    "Ellena Propiedades": "ellenapropiedades", "Expertias": "expertias.propiedades",
    "Ferrari Propiedades": "ferraripropiedadesrosario", "Mario Puche": "mariopuchepropiedades",
    "CC Carlachiani": "cccarlachiani", "Dunod Propiedades": "dunodpropiedades", "O'Feely": "ofeelynegociosinmobiliarios",
    "MA Propiedades": "mapropiedades", "Prey Propiedades": "preypropiedades", "Aldea Propiedades": "propiedadesaldea",
    "Grupo Northline": "gruponorthline", "Criscenti": "inmobiliariacriscenti", "SI Inmobiliaria": "inmobiliaria.si",
    "Funes Inmobiliaria": "funesinmobiliaria", "Amaro Propiedades": "amaro.propiedades", "Altos de Funes": "altosdefunes",
    "Soldani Propiedades": "soldanipropiedades", "Polaris": "polaris_negociosinmobiliarios",
    "Jumito": "jumitoinmobiliaria", "Zenklussen Propiedades": "zenklussen.propiedades",
    "MTM Inmobiliaria": "mtminmobiliaria", "Norte Inmobiliaria": "norteinmobiliariagb", "Kasperki": "inmobiliaria_kasperki",
    "Almirón Propiedades": "almiron_propiedades", "Lorena Rodríguez": "inmobiliarialorenarodriguez",
    "Espacio 56": "espacio_56", "Nozzi": "nozzi_inmobiliaria", "Pinar Inmobiliaria": "pinar.inmobiliaria",
}

ROSARIO = {"Centro", "Macrocentro", "Pichincha", "Puerto Norte", "Abasto", "Lourdes", "Echesortu", "Martin",
           "República de la Sexta", "Luis Agote", "Saenz Pena", "Rosario", "Arroyito", "Alberdi", "Alta Florida",
           "Fisherton", "Alvear"}

def f(path, size): return ImageFont.truetype(path, size)

def bajar_foto(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            im = Image.open(io.BytesIO(r.read())).convert("RGB")
        return im if im.width >= 400 else None
    except Exception:
        return None

def cubrir(im, w, h):
    return ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(0.5, 0.45))

def texto(d, xy, s, font, fill, maxw=None):
    if maxw:
        while d.textlength(s, font=font) > maxw and len(s) > 4: s = s[:-2].rstrip() + "…"
    d.text(xy, s, font=font, fill=fill)

def logo(d, x, y, size=46):
    d.text((x, y), "propiemaps", font=f(F_LOGO, size), fill=ROJO)

def limpiar(ps):
    for p in ps:
        if re.match(r"(?i)\s*(usd|us\$|u\$s|\$)", p.get("direccion", "")): p["direccion"] = ""
    return ps

def datos(p):
    d = p["dormitorios"]
    dt = ("monoambiente" if p["tipo"] == "Departamento" else "") if d == "0" else (f"{d} dorm" if d else "")
    return " · ".join(x for x in [p["tipo"], dt, p["m2"]] if x)

def handle(p):
    h = IG.get(p["publica"]); return "@" + h if h else p["publica"]

# ---------- carrusel ----------
def portada(titulo, sub, n):
    im = Image.new("RGB", (W, H), NEGRO); d = ImageDraw.Draw(im)
    logo(d, 80, 90)
    y = 420
    for linea in titulo.split("\n"):
        d.text((80, y), linea, font=f(F_BOLD, 96), fill=BLANCO); y += 112
    d.rectangle((80, y + 30, 200, y + 40), fill=ROJO)
    d.text((80, y + 80), sub, font=f(F_REG, 44), fill=GRIS)
    d.text((80, H - 150), f"{n} propiedades · deslizá →", font=f(F_BOLD, 40), fill=BLANCO)
    return im

def slide(p, foto, i, n):
    im = Image.new("RGB", (W, H), NEGRO); d = ImageDraw.Draw(im)
    im.paste(cubrir(foto, W, 900), (0, 0))
    d.rounded_rectangle((40, 40, 40 + d.textlength(p["operacion"].upper(), font=f(F_BOLD, 30)) + 44, 96),
                        radius=28, fill=ROJO if p["operacion"] == "Venta" else (43, 179, 163))
    d.text((62, 48), p["operacion"].upper(), font=f(F_BOLD, 30), fill=BLANCO)
    d.text((W - 150, 50), f"{i}/{n}", font=f(F_BOLD, 34), fill=BLANCO, stroke_width=2, stroke_fill=NEGRO)
    y = 940
    texto(d, (70, y), p["precio"], f(F_BOLD, 88), BLANCO, W - 140); y += 110
    texto(d, (70, y), datos(p), f(F_REG, 40), GRIS, W - 140); y += 62
    texto(d, (70, y), p["direccion"] or "Dirección a consultar", f(F_BOLD, 44), BLANCO, W - 140); y += 58
    texto(d, (70, y), p["barrio"], f(F_REG, 40), GRIS, W - 140)
    d.line((70, H - 120, W - 70, H - 120), fill=(40, 44, 50), width=2)
    texto(d, (70, H - 95), "Publica: " + p["publica"], f(F_BOLD, 34), BLANCO, W - 420)
    logo(d, W - 330, H - 100, 40)
    return im

def cierre():
    im = Image.new("RGB", (W, H), NEGRO); d = ImageDraw.Draw(im)
    logo(d, 80, 90)
    d.text((80, 420), "Estas y 900+\npropiedades más,\nen un mapa", font=f(F_BOLD, 88), fill=BLANCO, spacing=14)
    d.text((80, 840), "link en la bio", font=f(F_BOLD, 52), fill=ROJO)
    d.text((80, 930), WEB, font=f(F_REG, 34), fill=GRIS)
    d.text((80, H - 200), "¿Sos inmobiliaria o dueño?\nPublicá gratis.", font=f(F_REG, 40), fill=BLANCO, spacing=10)
    return im

def elegir(props, n=6):
    """Variedad: primero una por inmobiliaria, después completa."""
    random.shuffle(props)
    vistos, out = set(), []
    for p in props:
        if p["publica"] not in vistos: out.append(p); vistos.add(p["publica"])
        if len(out) == n: return out
    for p in props:
        if p not in out: out.append(p)
        if len(out) == n: break
    return out

def plata_min(ps):
    us = [int(float(p["precio_num"])) for p in ps if p["moneda"] == "US$" and p["precio_num"]]
    return f"desde US$ {min(us):,}".replace(",", ".") if us else ""

def carrusel(nombre, titulo, ps, gancho):
    carpeta = f"ig/hoy/{nombre}"; os.makedirs(carpeta, exist_ok=True)
    listos = []
    for p in ps:
        foto = bajar_foto(p["foto"])
        if foto: listos.append((p, foto))
        if len(listos) == 6: break
    if len(listos) < 3: return None
    n = len(listos)
    portada(titulo, plata_min([p for p, _ in listos]) or "actualizado hoy", n).save(f"{carpeta}/01.jpg", quality=90)
    for i, (p, foto) in enumerate(listos, 1):
        slide(p, foto, i, n).save(f"{carpeta}/{i + 1:02d}.jpg", quality=90)
    cierre().save(f"{carpeta}/{n + 2:02d}.jpg", quality=90)
    lineas = [gancho, ""]
    for i, (p, _) in enumerate(listos, 1):
        lineas.append(f"{i}. {p['precio']} · {datos(p)} · {p['direccion'] or p['barrio']} ({p['barrio']}) → {handle(p)}")
    lineas += ["", "todas las propiedades de rosario y zona en un mapa, link en la bio",
               "los avisos son de cada inmobiliaria, consultales directo 🙌", "",
               "#rosario #propiedadesrosario #inmobiliariarosario " +
               " ".join("#" + re.sub(r"\W", "", p["barrio"].lower()) for p, _ in listos[:3])]
    open(f"{carpeta}/texto.txt", "w", encoding="utf-8").write("\n".join(lineas))
    open(f"{carpeta}/etiquetar.txt", "w", encoding="utf-8").write(
        "\n".join(sorted({handle(p) for p, _ in listos if p["publica"] in IG})))
    return carpeta

# ---------- reel ----------
def frame_reel(p, foto):
    im = Image.new("RGB", (RW, RH), NEGRO); d = ImageDraw.Draw(im)
    im.paste(cubrir(foto, RW, 1300), (0, 160))
    logo(d, 60, 60, 52)
    y = 1500
    texto(d, (60, y), p["precio"], f(F_BOLD, 100), BLANCO, RW - 120); y += 125
    texto(d, (60, y), datos(p), f(F_REG, 44), GRIS, RW - 120); y += 70
    texto(d, (60, y), (p["direccion"] or "") + (" · " if p["direccion"] else "") + p["barrio"], f(F_BOLD, 44), BLANCO, RW - 120); y += 70
    texto(d, (60, y), "Publica: " + p["publica"], f(F_REG, 40), GRIS, RW - 120)
    return im

def tarjeta_reel(arriba, abajo):
    im = Image.new("RGB", (RW, RH), NEGRO); d = ImageDraw.Draw(im)
    logo(d, 60, 60, 52)
    d.text((60, 700), arriba, font=f(F_BOLD, 110), fill=BLANCO, spacing=18)
    d.text((60, 1200), abajo, font=f(F_BOLD, 56), fill=ROJO, spacing=12)
    return im

def reel(props, hoy_txt):
    carpeta = "ig/hoy/reel"; os.makedirs(carpeta, exist_ok=True)
    listos = []
    for p in elegir([p for p in props if p["foto"] and p["operacion"] == "Venta"], 20):
        foto = bajar_foto(p["foto"])
        if foto: listos.append((p, foto))
        if len(listos) == 8: break
    if len(listos) < 4: return None
    cuadros = [(tarjeta_reel(f"{len(listos)} propiedades\nen venta\nen Rosario y zona", "hoy " + hoy_txt), 2.0)]
    cuadros += [(frame_reel(p, foto), 2.2) for p, foto in listos]
    cuadros.append((tarjeta_reel("Más de 900\nen un mapa", "link en la bio"), 2.5))
    lista = []
    for i, (im, dur) in enumerate(cuadros):
        ruta = f"{carpeta}/c{i:02d}.jpg"; im.save(ruta, quality=92); lista.append((ruta, dur))
    with open(f"{carpeta}/lista.txt", "w") as fh:
        for ruta, dur in lista: fh.write(f"file '{os.path.basename(ruta)}'\nduration {dur}\n")
        fh.write(f"file '{os.path.basename(lista[-1][0])}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "lista.txt",
                    "-vf", "zoompan=z='min(zoom+0.0006,1.06)':d=1:s=1080x1920:fps=30,format=yuv420p",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-r", "30", "reel.mp4"],
                   cwd=carpeta, check=True)
    for ruta, _ in lista: os.remove(ruta)
    os.remove(f"{carpeta}/lista.txt")
    lineas = ["lo nuevo en venta hoy en rosario y zona 👀", ""]
    lineas += [f"{p['precio']} · {datos(p)} · {p['barrio']} → {handle(p)}" for p, _ in listos]
    lineas += ["", "todas en el mapa, link en la bio", "", "#rosario #propiedades #inmobiliaria #funes #fisherton"]
    open(f"{carpeta}/texto.txt", "w", encoding="utf-8").write("\n".join(lineas))
    open(f"{carpeta}/etiquetar.txt", "w", encoding="utf-8").write(
        "\n".join(sorted({handle(p) for p, _ in listos if p["publica"] in IG})))
    return carpeta

def main():
    with open("capa_mapa.csv", encoding="utf-8") as fh:
        props = limpiar([p for p in csv.DictReader(fh)])
    con_foto = [p for p in props if p["foto"]]
    num = lambda p: float(p["precio_num"] or 0)
    random.seed(datetime.date.today().toordinal())
    shutil.rmtree("ig/hoy", ignore_errors=True)
    temas = [
        ("casas-funes", "Casas en venta\nen Funes",
         [p for p in con_foto if p["operacion"] == "Venta" and p["tipo"] == "Casa" and p["barrio"] == "Funes"],
         "casas en venta en funes que salieron esta semana 🏡"),
        ("para-reciclar", "Casas para\nreciclar en\nRosario",
         [p for p in con_foto if p["operacion"] == "Venta" and p["tipo"] in ("Casa", "PH") and p["moneda"] == "US$"
          and 0 < num(p) <= 75000 and p["barrio"] in ROSARIO],
         "casas y ph en rosario por menos de 75 lucas. ideales para reciclar o hacer flipping 🔨"),
        ("deptos-centro", "Deptos de 2 dorm\nen venta\nen el centro",
         [p for p in con_foto if p["operacion"] == "Venta" and p["tipo"] == "Departamento" and p["dormitorios"] == "2"
          and p["barrio"] in ("Centro", "Macrocentro", "Pichincha", "Abasto", "Lourdes", "Martin", "República de la Sexta")],
         "deptos de 2 dormitorios en venta en el centro y alrededores 🏙️"),
        ("cocheras", "Cocheras en\nventa y alquiler",
         [p for p in con_foto if p["tipo"] == "Cochera"],
         "cocheras en venta y alquiler en rosario 🚗"),
        ("alquileres-1dorm", "Alquileres\nde 1 dorm\nen Rosario",
         [p for p in con_foto if p["operacion"] == "Alquiler" and p["tipo"] == "Departamento" and p["dormitorios"] == "1"
          and p["barrio"] in ROSARIO],
         "departamentos de 1 dormitorio en alquiler en rosario 🔑"),
    ]
    hechos = []
    for nombre, titulo, ps, gancho in temas:
        c = carrusel(nombre, titulo, elegir(ps, 12), gancho)
        print(nombre, "->", c, f"({len(ps)} candidatas)")
        if c: hechos.append(c)
    r = reel(props, datetime.date.today().strftime("%d/%m"))
    print("reel ->", r)

if __name__ == "__main__":
    main()

"""Genera los posts de Instagram del día a partir de capa_mapa.csv.

Salida en ig/hoy/:
  <tema>/01.jpg ... (carrusel 1080x1350) + <tema>/texto.txt (caption con menciones)
  reel/reel.mp4 (1080x1920, varias propiedades de distintas inmobiliarias) + reel/texto.txt
Corre en GitHub Actions (instagram.yml). Necesita Pillow y ffmpeg.
"""
import csv, os, io, re, shutil, random, subprocess, urllib.request, datetime
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageStat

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
        # fuera logos y placas: casi toda la imagen de un solo color
        plano = max(n for n, _ in ImageOps.posterize(im.resize((120, 120)), 3).getcolors(14400)) / 14400
        pie = im.crop((0, int(im.height * 0.82), im.width, im.height)).resize((120, 40))   # placas con franja de texto abajo
        franja = max(n for n, _ in ImageOps.posterize(pie, 3).getcolors(4800)) / 4800
        return im if im.width >= 400 and plano < 0.55 and franja < 0.75 else None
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
        p["publica"] = p["publica"].replace("\\'", "'")
    return ps

# ===== Control de datos: un aviso dudoso no se publica en Instagram =====
DIAS_ALTA, DIAS_CAMBIO = 180, 45          # avisos cargados y actualizados hace poco
VIVIENDA = ("Casa", "PH", "Departamento")
NO_VIVIENDA = re.compile(r"\b(terrenos?|lotes?|local(es)?|oficinas?|galp[oó]n(es)?|terrazas?|industrial(es)?|baulera|dep[oó]sito|"
                         r"fondo de comercio|(?<!club de )campo|pozo|fideicomiso|consultorios?)\b", re.I)
OTRA_ZONA = re.compile(r"ca[nñ]?ada de g[oó]mez|san jer[oó]nimo|casilda|carcara[nñ]|villa constituci|gobernador g[aá]lvez|san nicol[aá]s|"
                       r"c[oó]rdoba capital|carlos paz|buenos aires|mar del plata|totoras|las rosas|firmat|venado tuerto|victoria,? entre", re.I)
NUMEROS = {"un": "1", "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6"}

def numero(x):
    try: return float(x or 0)
    except ValueError: return 0.0

def confiable(p, hoy=None):
    """True solo si precio, tipo, zona, dormitorios, fecha y anunciante son coherentes entre sí."""
    hoy = hoy or datetime.date.today()
    dias = lambda n: (hoy - datetime.timedelta(days=n)).isoformat()
    if p.get("creado") and p["creado"] < dias(DIAS_ALTA): return False
    if p.get("lastmod") and p["lastmod"][:10] < dias(DIAS_CAMBIO): return False
    if not p["ver_aviso"] or p["publica"].strip().lower() in ("", "inmobiliaria matriculada"): return False
    n, venta = numero(p["precio_num"]), p["operacion"] == "Venta"
    if n <= 0 or re.fullmatch(r"(\d)\1{4,}", str(int(n))): return False
    nombre = p.get("nombre", "") + " " + p["ver_aviso"].rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
    if OTRA_ZONA.search(nombre + " " + p["direccion"]): return False
    if venta and (p["moneda"] != "US$" or re.search(r"(?i)\balquiler\b", nombre)): return False
    if not venta and (p["moneda"] != "AR$" or re.search(r"(?i)\bventa\b", nombre)): return False
    if p["tipo"] in VIVIENDA:
        if NO_VIVIENDA.search(nombre): return False
        if re.search(r"(?i)propiedades iguales|cocheras? en (venta|alquiler)", nombre): return False
        if p["tipo"] == "Casa" and re.search(r"(?i)\b(departamentos?|deptos?|ph)\b", nombre): return False
        m = re.match(r"\s*([\d.]+)", p["m2"] or "")
        m2 = numero(m.group(1).replace(".", "")) if m else 0
        if not 18 <= m2 <= 2000: return False
        if venta and not (15000 <= n <= 4000000 and 200 <= n / m2 <= 7000): return False
        if not venta and not (150000 <= n <= 8000000 and 2500 <= n / m2 <= 60000): return False
        dichos = {NUMEROS.get(x.lower(), x) for x in re.findall(r"(?i)\b(\d|un|dos|tres|cuatro|cinco|seis)\s+dorm", nombre)}
        if dichos and p["dormitorios"] not in dichos: return False
    elif p["tipo"] == "Cochera":
        if venta and not 4000 <= n <= 60000: return False
        if not venta and not 20000 <= n <= 500000: return False
        if re.search(r"(?i)\b(terraza|baulera|local|departamento|casa)\b", nombre): return False
    elif n < 5000: return False
    return True

def sigue_publicado(p):
    """Abre el aviso original: tiene que existir y mostrar el mismo precio."""
    try:
        req = urllib.request.Request(p["ver_aviso"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            if r.status != 200: return False
            html = r.read().decode("utf-8", "ignore")
    except Exception:
        return False
    n = int(numero(p["precio_num"]))
    return any(x in html for x in (str(n), f"{n:,}".replace(",", "."), f"{n:,}"))

def foto_de(p):
    """Foto del aviso, solo si el aviso sigue publicado con ese precio."""
    return bajar_foto(p["foto"]) if p["foto"] and sigue_publicado(p) else None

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
    d.text((80, 420), f"Estas y {TOTAL}\npropiedades más,\nen un mapa", font=f(F_BOLD, 88), fill=BLANCO, spacing=14)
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

def calidad(foto):
    """Puntaje simple de 'foto linda': resolución, nitidez, contraste y luz pareja."""
    g = foto.convert("L").resize((400, int(400 * foto.height / foto.width)))
    nitidez = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).var[0] ** 0.5
    st = ImageStat.Stat(g)
    luz = 1 - abs(st.mean[0] - 135) / 135
    return min(foto.width, 1600) / 1600 * 2 + min(nitidez, 60) / 60 * 2 + min(st.stddev[0], 70) / 70 + luz * 1.5

def portada_foto(titulo, sub, foto, n):
    """Portada para la 'tira de fotos': foto a sangre, título chico abajo."""
    im = cubrir(foto, W, H).convert("RGB")
    sombra = Image.new("L", (1, H), 0)
    for y in range(H):
        sombra.putpixel((0, y), int(max(0, (y - H * 0.55) / (H * 0.45)) * 215))
    negro = Image.new("RGB", (W, H), NEGRO)
    im = Image.composite(negro, im, sombra.resize((W, H)))
    d = ImageDraw.Draw(im)
    d.text((70, 60), "propiemaps", font=f(F_LOGO, 44), fill=BLANCO)
    y = H - 330
    for linea in titulo.split("\n"):
        d.text((70, y), linea, font=f(F_BOLD, 70), fill=BLANCO); y += 82
    d.text((70, H - 110), f"{sub}  ·  {n} propiedades →", font=f(F_REG, 36), fill=(225, 228, 232))
    return im

def carrusel(nombre, titulo, ps, gancho, con_foto=False):
    carpeta = f"ig/hoy/{nombre}"; os.makedirs(carpeta, exist_ok=True)
    listos = []
    for p in ps:
        foto = foto_de(p)
        if foto: listos.append((p, foto))
        if len(listos) == 6: break
    if len(listos) < 3: return None
    n = len(listos)
    sub = plata_min([p for p, _ in listos]) or "actualizado hoy"
    listos.sort(key=lambda x: calidad(x[1]), reverse=True)   # la mejor foto va primero y es la portada
    portada_foto(titulo, sub, listos[0][1], n).save(f"{carpeta}/01.jpg", quality=92)
    for i, (p, foto) in enumerate(listos, 1):
        slide(p, foto, i, n).save(f"{carpeta}/{i + 1:02d}.jpg", quality=90)
    cierre().save(f"{carpeta}/{n + 2:02d}.jpg", quality=90)
    lineas = [gancho, ""]
    for i, (p, _) in enumerate(listos, 1):
        lineas.append(f"{i}. {p['precio']} · {datos(p)} · {p['direccion'] or p['barrio']} ({p['barrio']}) → {handle(p)}")
    lineas += ["", "propiedades de rosario y zona en un mapa: propiemaps.com.ar (link en la bio)",
               "los avisos son de cada inmobiliaria, consultales directo 🙌", "",
               "#rosario #propiedadesrosario #inmobiliariarosario " +
               " ".join(dict.fromkeys("#" + re.sub(r"\W", "", p["barrio"].lower()) for p, _ in listos[:3] if p["barrio"] != "Rosario"))]
    open(f"{carpeta}/texto.txt", "w", encoding="utf-8").write("\n".join(lineas))
    open(f"{carpeta}/etiquetar.txt", "w", encoding="utf-8").write(
        "\n".join(sorted({handle(p) for p, _ in listos if p["publica"] in IG})))
    return carpeta

# ---------- reel ----------
# Zona segura del celular: los textos van entre x 150 y 910 y entre y 250 y 1480.
# Una pantalla alta recorta unos 100 px de cada lado, y la red tapa arriba, abajo y a la derecha.
RX, RANCHO = 150, 760

def frame_reel(p, foto):
    fondo = cubrir(foto, RW // 8, RH // 8).convert("RGB").filter(ImageFilter.GaussianBlur(6)).resize((RW, RH))
    im = Image.blend(fondo, Image.new("RGB", (RW, RH), NEGRO), 0.78); d = ImageDraw.Draw(im)
    logo(d, RX, 262, 50)
    im.paste(cubrir(foto, RW, 760), (0, 350))
    y = 1145
    texto(d, (RX, y), p["precio"], f(F_BOLD, 92), BLANCO, RANCHO); y += 118
    texto(d, (RX, y), datos(p), f(F_REG, 42), BLANCO, RANCHO); y += 64
    texto(d, (RX, y), (p["direccion"] or "") + (" · " if p["direccion"] else "") + p["barrio"], f(F_BOLD, 40), BLANCO, RANCHO); y += 62
    texto(d, (RX, y), "Publica: " + p["publica"], f(F_REG, 36), GRIS, RANCHO)
    return im

def tarjeta_reel(arriba, abajo):
    im = Image.new("RGB", (RW, RH), NEGRO); d = ImageDraw.Draw(im)
    logo(d, RX, 262, 50)
    tam = 110
    while max(d.textlength(l, font=f(F_BOLD, tam)) for l in arriba.split("\n")) > RANCHO: tam -= 4
    d.text((RX, 660), arriba, font=f(F_BOLD, tam), fill=BLANCO, spacing=18)
    d.text((RX, 1120), abajo, font=f(F_BOLD, 56), fill=ROJO, spacing=12)
    return im

def clip(im, dur, ruta):
    """Una placa fija con zoom suave, a 30 cuadros por segundo, sin acelerar."""
    im.save(ruta + ".jpg", quality=92)
    n = int(dur * 30)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ruta + ".jpg", "-vf",
                    f"scale=2160:3840,zoompan=z='1+0.03*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={n}:s=1080x1920:fps=30,format=yuv420p",
                    "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", ruta + ".mp4"], check=True)
    os.remove(ruta + ".jpg")
    return ruta + ".mp4"

def reel_tema(nombre, ps, gancho, abajo, cierre_txt, caption, maximo=7):
    carpeta = f"ig/hoy/{nombre}"; os.makedirs(carpeta, exist_ok=True)
    listos = []
    for p in ps:
        foto = foto_de(p)
        if foto: listos.append((p, foto))
        if len(listos) == maximo: break
    if len(listos) < 4:
        shutil.rmtree(carpeta, ignore_errors=True); return None
    barato = miles_txt(min(numero(p["precio_num"]) for p, _ in listos))   # el "desde" es el de los avisos que salen
    abajo, caption = abajo.replace("{min}", barato), caption.replace("{min}", barato)
    cuadros = [(tarjeta_reel(gancho, abajo), 2.6)] + [(frame_reel(p, foto), 3.0) for p, foto in listos]
    cuadros.append((tarjeta_reel(cierre_txt, "propiemaps.com.ar"), 2.6))
    clips = [clip(im, d, f"{carpeta}/c{i:02d}") for i, (im, d) in enumerate(cuadros)]
    with open(f"{carpeta}/lista.txt", "w") as fh:
        for c in clips: fh.write(f"file '{os.path.basename(c)}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "lista.txt",
                    "-c", "copy", "mudo.mp4"], cwd=carpeta, check=True)
    import sys
    golpes = [2.6 + 3 * i for i in range(len(listos) + 1)]
    subprocess.run([sys.executable, "ig_musica.py", f"{carpeta}/musica.wav", f"{golpes[-1] + 2.6:.2f}", ",".join(f"{g:.1f}" for g in golpes)], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "mudo.mp4", "-i", "musica.wav", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-shortest", "-movflags", "+faststart", "reel.mp4"], cwd=carpeta, check=True)
    for c in clips + [f"{carpeta}/mudo.mp4", f"{carpeta}/musica.wav"]: os.remove(c)
    os.remove(f"{carpeta}/lista.txt")
    lineas = [caption, ""]
    lineas += [f"{p['precio']} · {datos(p)} · {p['direccion'] or p['barrio']} ({p['barrio']}) → {handle(p)}" for p, _ in listos]
    lineas += ["", "todas en el mapa 👉 propiemaps.com.ar", "los avisos son de cada inmobiliaria, consultales directo 🙌", "",
               "#rosario #propiedadesrosario #inmobiliariarosario #funes #fisherton"]
    open(f"{carpeta}/texto.txt", "w", encoding="utf-8").write("\n".join(lineas))
    open(f"{carpeta}/etiquetar.txt", "w", encoding="utf-8").write(
        "\n".join(sorted({handle(p) for p, _ in listos if p["publica"] in IG})))
    return carpeta

def reels(props, num):
    venta = [p for p in props if p["foto"] and p["operacion"] == "Venta" and p["moneda"] == "US$" and p["tipo"] in VIVIENDA]
    hechos = []
    # 1) Las más baratas (precio real, sin mentir)
    viviendas = sorted([p for p in venta if p["tipo"] in ("Casa", "PH", "Departamento")], key=num)
    if viviendas:
        tope = num(viviendas[min(6, len(viviendas) - 1)])
        tope = int(-(-tope // 5000) * 5000)
        hechos.append(reel_tema("reel-baratas", sorted(elegir(viviendas[:25], 12), key=num),
            "Casas y deptos\nbaratos en\nRosario y zona", "desde US$ {min}",
            "¿Cuál te\ncomprás?", "casas y deptos baratos en venta en rosario y zona 👀 desde US$ {min}"))
    # 2) Flipping
    flip = [p for p in venta if p["tipo"] in ("Casa", "PH") and num(p) <= 75000 and p["barrio"] in ROSARIO]
    hechos.append(reel_tema("reel-flipping", elegir(flip, 12),
        "¿Querés empezar\na hacer\nflipping?", "mirá estas", "Comprá, reciclá,\nvendé",
        "casas y ph en rosario hasta 75 lucas 🔨 para arrancar a hacer flipping"))
    # 3) Lo nuevo
    ayer = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    nuevas = [p for p in venta if p.get("nueva") == "si" or p.get("creado", "") >= ayer]
    hechos.append(reel_tema("reel-nuevas", elegir(nuevas, 12),
        "Recién salidas\na la venta en\nRosario y zona", datetime.date.today().strftime("%d/%m"),
        "Todo en\nun mapa", "recién publicadas en rosario y zona 👀 ¿cuál te gusta más?"))
    return [h for h in hechos if h]

def historia_img(p, foto):
    im = Image.new("RGB", (RW, RH), NEGRO); d = ImageDraw.Draw(im)
    logo(d, 60, 70, 52)
    d.rounded_rectangle((RW - 330, 70, RW - 60, 130), radius=30, fill=ROJO)
    d.text((RW - 305, 80), "NUEVA HOY", font=f(F_BOLD, 34), fill=BLANCO)
    im.paste(cubrir(foto, RW - 120, 1000), (60, 190))
    y = 1240
    texto(d, (60, y), p["precio"], f(F_BOLD, 100), BLANCO, RW - 120); y += 125
    texto(d, (60, y), datos(p), f(F_REG, 44), GRIS, RW - 120); y += 68
    texto(d, (60, y), (p["direccion"] + " · " if p["direccion"] else "") + p["barrio"], f(F_BOLD, 46), BLANCO, RW - 120); y += 72
    texto(d, (60, y), "Publica: " + p["publica"], f(F_REG, 40), GRIS, RW - 120)
    # abajo queda libre para el sticker de link y la mención
    return im

def historias(props):
    import json
    carpeta = "ig/hoy/historias"; os.makedirs(carpeta, exist_ok=True)
    nuevas = [p for p in props if p.get("nueva") == "si" and p["foto"] and p["precio_num"]]
    salida = []
    for p in elegir(nuevas, 20):
        foto = foto_de(p)
        if not foto: continue
        n = len(salida) + 1
        historia_img(p, foto).save(f"{carpeta}/{n:02d}.jpg", quality=90)
        salida.append({"archivo": f"{n:02d}.jpg", "link": p["ver_aviso"], "mencion": handle(p) if p["publica"] in IG else "",
                       "publica": p["publica"], "operacion": p["operacion"], "precio": p["precio"], "barrio": p["barrio"]})
        if len(salida) == 8: break
    if not salida:
        shutil.rmtree(carpeta, ignore_errors=True); return None
    json.dump(salida, open(f"{carpeta}/historias.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(f"{carpeta}/texto.txt", "w", encoding="utf-8").write("historias del día: una por propiedad nueva")
    return carpeta

def miles_txt(n): return f"{int(n):,}".replace(",", ".")


# ===== Estilo "tarjeta" (feed claro): marco blanco, tarjeta roja redondeada, título liviano + negrita =====
FONDO = (247, 247, 245); OSCURO_TXT = (20, 22, 26)
F_HEAVY = F_LOGO   # Archivo Black para los títulos fuertes

def flecha(d, x, y, color, largo=90, grosor=12):
    d.line((x, y, x + largo, y), fill=color, width=grosor)
    d.polygon([(x + largo + 6, y), (x + largo - 30, y - 26), (x + largo - 30, y + 26)], fill=color)

def icono_badge(d, cx, cy, r, nombre):
    import fijos
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=BLANCO)
    fijos.icono(d, nombre, cx, cy, int(r * 0.62), color=ROJO, w=max(5, r // 9))

def titulo_tarjeta(d, x, y, titulo, ancho, color=BLANCO):
    lineas = titulo.split("\n")
    if len(lineas) > 1:
        d.text((x, y), lineas[0], font=f(F_REG, 62), fill=color); y += 80
        lineas = lineas[1:]
    for l in lineas:
        t = l.upper(); tam = 92
        while d.textlength(t, font=f(F_HEAVY, tam)) > ancho and tam > 50: tam -= 4
        d.text((x, y), t, font=f(F_HEAVY, tam), fill=color); y += int(tam * 1.08)
    return y

ICONO_TEMA = {"casas": "casa", "funes": "pin", "reciclar": "martillo", "flipping": "martillo", "cochera": "auto",
              "alquiler": "llave", "depto": "casa", "premium": "estrella", "estrenar": "chispa"}

def icono_de(titulo):
    t = titulo.lower()
    for k, v in ICONO_TEMA.items():
        if k in t: return v
    return "casa"

def portada(titulo, sub, n):
    im = Image.new("RGB", (W, H), FONDO); d = ImageDraw.Draw(im)
    d.rounded_rectangle((60, 120, W - 60, H - 200), radius=46, fill=ROJO)
    d.text((110, 170), "PROPIEMAPS", font=f(F_BOLD, 34), fill=BLANCO)
    icono_badge(d, W - 190, 250, 88, icono_de(titulo))
    y = titulo_tarjeta(d, 110, 520, titulo, W - 240)
    d.text((110, y + 40), sub, font=f(F_REG, 40), fill=(255, 225, 228))
    d.text((110, H - 300), f"¡DESLIZÁ! · {n} PROPIEDADES", font=f(F_BOLD, 34), fill=BLANCO)
    d.line((110, H - 258, 110 + d.textlength(f"¡DESLIZÁ! · {n} PROPIEDADES", font=f(F_BOLD, 34)), H - 258), fill=BLANCO, width=3)
    flecha(d, W - 210, H - 110, ROJO)
    return im

def portada_foto(titulo, sub, foto, n):
    """Portada del feed: SOLO la foto. Marca de agua mínima abajo a la derecha."""
    im = cubrir(foto, W, H).convert("RGB")
    capa = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(capa)
    d.text((W - 250, H - 70), "propiemaps", font=f(F_LOGO, 30), fill=(255, 255, 255, 150))
    return Image.alpha_composite(im.convert("RGBA"), capa).convert("RGB")

def slide(p, foto, i, n):
    im = Image.new("RGB", (W, H), FONDO); d = ImageDraw.Draw(im)
    im.paste(cubrir(foto, W, 880), (0, 0))
    col = ROJO if p["operacion"] == "Venta" else (31, 157, 113)
    d.rounded_rectangle((40, 40, 40 + d.textlength(p["operacion"].upper(), font=f(F_BOLD, 30)) + 44, 96), radius=28, fill=col)
    d.text((62, 48), p["operacion"].upper(), font=f(F_BOLD, 30), fill=BLANCO)
    d.text((W - 150, 50), f"{i}/{n}", font=f(F_BOLD, 34), fill=BLANCO, stroke_width=2, stroke_fill=(0, 0, 0))
    y = 920
    texto(d, (70, y), p["precio"], f(F_HEAVY, 80), ROJO, W - 140); y += 110
    texto(d, (70, y), datos(p), f(F_REG, 40), (90, 96, 104), W - 140); y += 62
    texto(d, (70, y), p["direccion"] or "Dirección a consultar", f(F_BOLD, 44), OSCURO_TXT, W - 140); y += 58
    texto(d, (70, y), p["barrio"], f(F_REG, 40), (90, 96, 104), W - 140)
    d.line((70, H - 120, W - 70, H - 120), fill=(220, 222, 226), width=2)
    texto(d, (70, H - 95), "Publica: " + p["publica"], f(F_BOLD, 34), OSCURO_TXT, W - 420)
    logo(d, W - 330, H - 100, 40)
    return im

def cierre():
    im = Image.new("RGB", (W, H), FONDO); d = ImageDraw.Draw(im)
    d.rounded_rectangle((60, 120, W - 60, H - 200), radius=46, fill=ROJO)
    d.text((110, 170), "PROPIEMAPS", font=f(F_BOLD, 34), fill=BLANCO)
    icono_badge(d, W - 190, 250, 88, "pin")
    y = titulo_tarjeta(d, 110, 520, f"Estas y {TOTAL} más\nEN UN MAPA", W - 240)
    d.text((110, y + 40), "link en la bio · propiemaps.com.ar", font=f(F_REG, 40), fill=(255, 225, 228))
    d.text((110, H - 300), "¡ENTRÁ Y BUSCÁ LA TUYA!", font=f(F_BOLD, 34), fill=BLANCO)
    flecha(d, W - 210, H - 110, ROJO)
    return im

TOTAL = "miles"

ROTACION = ["foto-casas-premium", "alquileres-1dorm", "foto-deptos-premium", "casas-funes", "foto-a-estrenar", "deptos-centro"]
PLACAS = [("1-como-encontrar", "cómo encontrar tu próxima casa en rosario y zona 🔎\n\nentrás al mapa, filtrás y tocás la que te gusta. gratis y sin registrarte 👉 propiemaps.com.ar"),
          ("2-publica-gratis", "¿sos inmobiliaria o dueño? publicá gratis en propiemaps 📍\n\nescribinos por mensaje directo o a propiemap.equipo@gmail.com"),
          ("3-que-es", "propiemaps: el mapa de las propiedades de rosario y zona 📍\n\ngratis y sin registrarte 👉 propiemaps.com.ar")]

def posteo_del_dia(indice, hoy=None):
    """Un posteo por día: seis de fotos y uno de placa roja, siempre con fecha para no repetir piezas viejas."""
    hoy = hoy or datetime.date.today()
    vuelta, paso = divmod(hoy.toordinal(), 7)
    if paso == 6:
        nombre, txt = PLACAS[vuelta % len(PLACAS)]
        carpeta = f"ig/fijos/{nombre}"
        txt += "\n\n#rosario #propiedadesrosario #inmobiliariarosario #funes #roldan"
        return {"fecha": hoy.isoformat(), "carpeta": carpeta, "imagenes": ["01.jpg", "02.jpg", "03.jpg", "04.jpg"], "texto": txt}
    for nombre in ROTACION[paso:] + ROTACION[:paso]:
        if nombre in indice:
            return {"fecha": hoy.isoformat(), "carpeta": f"ig/hoy/{nombre}", "imagenes": indice[nombre],
                    "texto": open(f"ig/hoy/{nombre}/texto.txt", encoding="utf-8").read()}
    return {"fecha": hoy.isoformat(), "carpeta": None, "imagenes": [], "texto": ""}

def main():
    global TOTAL
    props = []
    for ruta in (*[f"capa_propia_{i}.txt" for i in range(4)], "capa_mapa.csv"):
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as fh:
                props += [p for p in csv.DictReader(fh)]
    props = limpiar(props)
    TOTAL = "miles"
    leidos = len(props)
    fuera = set()
    if os.path.exists("ig/excluir.txt"):   # avisos descartados a mano, un link por línea
        fuera = {l.split()[0] for l in open("ig/excluir.txt", encoding="utf-8") if l.strip() and not l.startswith("#")}
    props = [p for p in props if p["ver_aviso"] not in fuera and confiable(p)]
    print(f"avisos confiables: {len(props)} de {leidos}")
    if not props: raise SystemExit("Sin avisos confiables: no se tocan las piezas anteriores")
    con_foto = [p for p in props if p["foto"]]
    num = lambda p: float(p["precio_num"] or 0)
    random.seed(datetime.date.today().toordinal())
    shutil.rmtree("ig/hoy", ignore_errors=True)
    temas = [
        ("casas-funes", "Casas en venta\nen Funes",
         [p for p in con_foto if p["operacion"] == "Venta" and p["tipo"] == "Casa" and p["barrio"] == "Funes"],
         "casas en venta en funes 🏡"),
        ("para-reciclar", "Casas para\nreciclar en\nRosario",
         [p for p in con_foto if p["operacion"] == "Venta" and p["tipo"] in ("Casa", "PH") and p["moneda"] == "US$"
          and 0 < num(p) <= 75000 and p["barrio"] in ROSARIO],
         "casas y ph en rosario hasta 75 lucas, para reciclar o hacer flipping 🔨"),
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
    caros = lambda tipo: sorted([p for p in con_foto if p["operacion"] == "Venta" and p["moneda"] == "US$" and p["tipo"] in tipo],
                                key=num, reverse=True)[:40]
    estrenar = [p for p in con_foto if p["operacion"] == "Venta" and re.search(r"(?i)estrenar|reciclad|nueva|premium|amenities", p.get("nombre", ""))]
    for nombre, titulo, ps, gancho in [
        ("foto-casas-premium", "Casas premium\nen venta", caros(("Casa",)), "las casas más lindas en venta hoy en rosario y zona ✨"),
        ("foto-deptos-premium", "Deptos premium\nen venta", caros(("Departamento", "PH")), "deptos premium en venta en rosario 🏙️"),
        ("foto-a-estrenar", "A estrenar\ny recicladas", estrenar, "a estrenar y recicladas: listas para entrar a vivir 🔑"),
    ]:
        c = carrusel(nombre, titulo, elegir(ps, 30), gancho, con_foto=True)
        print(nombre, "->", c, f"({len(ps)} candidatas)")
    for nombre, titulo, ps, gancho in temas:
        c = carrusel(nombre, titulo, elegir(ps, 30), gancho)
        print(nombre, "->", c, f"({len(ps)} candidatas)")
        if c: hechos.append(c)
    print("reels ->", reels(props, num))
    print("historias ->", historias(props))
    import fijos; fijos.generar()
    import json
    indice = {}
    for d in sorted(os.listdir("ig/hoy")):
        ruta = f"ig/hoy/{d}"
        if not os.path.exists(f"{ruta}/texto.txt"):
            shutil.rmtree(ruta, ignore_errors=True); continue
        indice[d] = sorted(x for x in os.listdir(ruta) if x.endswith((".jpg", ".mp4")))
    json.dump(indice, open("ig/hoy/indice.json", "w"), indent=1)
    json.dump(posteo_del_dia(indice), open("ig/hoy/posteo.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()

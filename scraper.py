"""Lector diario de avisos de inmobiliarias de Rosario y zona.

Corre gratis en GitHub Actions (ver .github/workflows/diario.yml).
Lee la web propia de cada inmobiliaria de fuentes.csv, respeta su robots.txt,
y guarda en propiedades.csv solo datos del aviso + link al original.
No copia fotos: las fotos solo van en las destacadas (las mandan ellas).

Uso: python scraper.py
"""
import csv, json, re, time, sys, urllib.request, urllib.robotparser
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

UA = "PropiedadesMapsBot/0.1 (+contacto en la bio de la cuenta)"
PAUSA = 1.5
REPROCESAR = True   # volver a False después de una corrida          # segundos entre pedidos a un mismo sitio
MAX_AVISOS = 250     # por inmobiliaria y por corrida
CAMPOS = ["id", "titulo", "operacion", "tipo", "precio", "moneda", "dormitorios",
          "m2", "direccion", "zona", "ubicacion", "publica", "link", "destacada",
          "foto", "visto_primera_vez", "visto_ultima_vez"]

# ---------- red ----------
_robots = {}
def permitido(url):
    host = "{0.scheme}://{0.netloc}".format(urlparse(url))
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser(host + "/robots.txt")
        try: rp.read()
        except Exception: rp = None
        _robots[host] = rp
    rp = _robots[host]
    return True if rp is None else rp.can_fetch(UA, url)

def bajar(url):
    if not permitido(url):
        print("  robots.txt no permite:", url); return ""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")
    except Exception as e:
        print("  error", url, e); return ""
    finally:
        time.sleep(PAUSA)

# ---------- lectura de HTML ----------
class Lector(HTMLParser):
    def __init__(s):
        super().__init__(); s.links, s.meta, s.ld, s._ld, s.texto = [], {}, [], False, []
    def handle_starttag(s, t, a):
        a = dict(a)
        if t == "a" and a.get("href"): s.links.append(a["href"])
        if t == "meta":
            k = a.get("property") or a.get("name") or a.get("itemprop")
            if k and a.get("content"): s.meta[k.lower()] = a["content"]
        if t == "script" and a.get("type") == "application/ld+json": s._ld = True; s.ld.append("")
    def handle_endtag(s, t):
        if t == "script": s._ld = False
    def handle_data(s, d):
        if s._ld: s.ld[-1] += d
        elif d.strip(): s.texto.append(d.strip())

def leer(html):
    p = Lector()
    try: p.feed(html)
    except Exception: pass
    return p

NUM = lambda s: int(re.sub(r"[^\d]", "", s)) if s and re.search(r"\d", s) else ""

def extraer_aviso(url, html, inmo):
    p = leer(html)
    txt = " ".join(p.texto)
    titulo = p.meta.get("og:title") or (p.texto[0] if p.texto else "")
    desc = p.meta.get("og:description", "")
    todo = f"{titulo} {desc} {txt}"
    precio, moneda = "", ""
    # 1) datos estructurados (schema.org), si la web los tiene
    for bloque in p.ld:
        try: d = json.loads(bloque)
        except Exception: continue
        for o in (d if isinstance(d, list) else [d]):
            of = o.get("offers") if isinstance(o, dict) else None
            if isinstance(of, dict) and of.get("price"):
                precio, moneda = NUM(str(of["price"])), of.get("priceCurrency", "")
    # 2) si no, el primer precio que aparezca en el texto
    if not precio:
        m = re.search(r"(U\$S|USD|US\$|u\$s|\$)\s?([\d\.\,]{4,})", todo)
        if m: precio, moneda = NUM(m.group(2)), m.group(1)
    moneda = "US$" if moneda and moneda.upper().replace("S", "").startswith(("U", "US")) else ("$" if moneda else "")
    low = todo.lower()
    # título + URL mandan; el resto de la página (menús, pie) confunde
    cabeza = (titulo + " " + urlparse(url).path.replace("-", " ")).lower().replace(inmo["nombre"].lower(), " ")
    def primero(opciones, *textos):
        for t in textos:
            for o in opciones:
                if re.search(r"\b" + re.escape(o.lower()), t): return o
        return None
    op = {"venta": "Venta", "alquiler": "Alquiler"}.get((primero(["venta", "alquiler"], cabeza) or "venta").lower())
    tipo = primero(["Departamento", "Monoambiente", "Depto", "Casa", "PH", "Terreno", "Lote", "Local", "Oficina",
                    "Cochera", "Galpón", "Galpon", "Quinta"], cabeza, low[:600]) or "Propiedad"
    tipo = {"Monoambiente": "Departamento", "Depto": "Departamento", "Galpon": "Galpón", "Lote": "Terreno"}.get(tipo, tipo)
    # precio: si es venta, primero buscamos dólares
    if op == "Venta":
        m = re.search(r"(U\$S|USD|US\$|u\$s)\s?([\d\.\,]{4,})", todo)
        if m: precio, moneda = NUM(m.group(2)), "US$"
    # control de sentido común: los alquileres no salen cientos de miles de dólares
    # y las ventas no salen unos pocos cientos de dólares
    try:
        valor = float(precio or 0)
    except ValueError:
        valor = 0
    if moneda == "US$" and valor:
        if op == "Alquiler" and valor >= 20000: op = "Venta"
        elif op == "Venta" and valor < 5000: op = "Alquiler"
    elif moneda != "US$" and op == "Venta" and 0 < valor < 3000000 and "venta" not in cabeza:
        op = "Alquiler"
    dorm = re.search(r"(\d+)\s*(?:dorm|habitaci)", cabeza) or (re.search(r"(\d+)\s*dorm", low) if tipo in ("Departamento", "Casa", "PH") else None)
    if not dorm and "monoambiente" in cabeza: dorm = re.match(r"(0)", "0")
    m2 = re.search(r"(\d{2,5})\s*m(?:²|2)", cabeza) or re.search(r"(\d{2,5})\s*m(?:²|2)", low)
    calle = re.search(r"((?:\d{1,2}\s)?[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ\.\s]{2,30}?\s(?:al\s)?\d{2,5})", titulo)
    zona = zona_de(cabeza) or inmo["localidad"]
    zona = {"Roldan": "Roldán", "Baigorria": "Granadero Baigorria", "Sexta": "República de la Sexta",
            "Florida": "Alta Florida"}.get(zona, zona)
    direccion = calle.group(1).strip() if calle else ""
    if not direccion: direccion = calle_del_link(url)
    return {
        "id": inmo["nombre"][:12] + "-" + re.sub(r"\W", "", urlparse(url).path)[-24:],
        "titulo": titulo[:140], "operacion": op, "tipo": tipo, "precio": precio, "moneda": moneda,
        "dormitorios": dorm.group(1) if dorm else "", "m2": m2.group(1) if m2 else "",
        "direccion": direccion, "zona": zona,
        "ubicacion": ", ".join(x for x in [direccion, CIUDAD.get(zona, zona), "Santa Fe, Argentina"] if x),
        "publica": inmo["nombre"], "link": url, "destacada": "",
        "foto": urljoin(url, p.meta.get("og:image", "")) if p.meta.get("og:image") else "",
    }

NO_CALLE = set("""venta alquiler alquileres departamento departamentos depto casa casas ph terreno terrenos lote lotes
local locales oficina cochera cocheras galpon quinta dormitorio dormitorios dorm ambientes monoambiente m2 mts metros con
en de del la el los las y a al piso pb planta baja amoblado cochera amenities balcon patio rosario funes roldan fisherton
centro norte sur oeste pichincha echesortu abasto lourdes martin sexta alberdi arroyito barrio cerrado propiedad
propiedades inmobiliaria estrenar a-estrenar frente contrafrente vista rio pileta parque jardin u usd us""".split())

def calle_de_datos(p):
    for k in ("og:street-address", "place:location:street", "streetaddress"):
        if p.meta.get(k): return p.meta[k].strip()[:60]
    for bloque in p.ld:
        m = re.search(r'"streetAddress"\s*:\s*"([^"]{4,60})"', bloque)
        if m: return m.group(1).strip()
    return ""

def calle_del_link(url):
    """'departamento-en-venta-1-de-mayo-1321-rosario--1007' -> '1 de Mayo 1321'"""
    t = re.split(r"[-_/]+", urlparse(url).path.lower())
    for i, tok in enumerate(t):
        if re.fullmatch(r"\d{2,5}", tok) and i > 0:
            palabras = []
            j = i - 1
            while j >= 0 and len(palabras) < 4 and (t[j] not in NO_CALLE or (palabras and t[j] in ("de", "del", "la"))):
                if not re.fullmatch(r"[a-zñ]+|\d{1,2}", t[j]): break
                palabras.insert(0, t[j]); j -= 1
            while palabras and palabras[0] in ("de", "del", "la"): palabras.pop(0)
            if palabras and any(len(w) > 2 for w in palabras):
                return " ".join(w.capitalize() if w not in ("de", "del", "la") else w for w in palabras) + " " + tok
    return ""

ZONAS = ["Pichincha", "Puerto Norte", "Fisherton", "Echesortu", "Abasto", "Lourdes", "Arroyito", "Alberdi",
         "Martin", "Sexta", "Luis Agote", "Florida", "Saenz Pena", "Alvear", "Macrocentro", "Centro", "Funes", "Roldán", "Roldan", "Granadero Baigorria", "Baigorria", "Pérez",
         "Villa Gobernador Gálvez", "Pueblo Esther", "Ibarlucea", "Capitán Bermúdez", "Rosario"]

GEO_UA = "Propiemaps/0.1 (propiemap.equipo@gmail.com)"
CAJA = "-61.05,-32.75,-60.50,-33.15"   # Rosario y alrededores

def cargar_geo():
    try:
        with open("capa_geocache.csv", encoding="utf-8") as f:
            return {r["q"]: (r["lat"], r["lng"]) for r in csv.DictReader(f)}
    except FileNotFoundError:
        return {}

def guardar_geo(geo):
    with open("capa_geocache.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["q", "lat", "lng"])
        for q, (la, ln) in sorted(geo.items()): w.writerow([q, la, ln])

def geocodificar(q, geo, limite, centro=None):
    if q in geo: return geo[q]
    if limite[0] <= 0: return ("", "")
    limite[0] -= 1
    from urllib.parse import quote
    caja = CAJA
    if centro:
        dd = max(0.03, centro[2] / 90)
        caja = f"{centro[1]-dd:.4f},{centro[0]+dd:.4f},{centro[1]+dd:.4f},{centro[0]-dd:.4f}"
    url = (f"https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=ar"
           f"&viewbox={caja}&bounded=1&q={quote(q)}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": GEO_UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode())
        res = (d[0]["lat"], d[0]["lon"]) if d else ("", "")
    except Exception as e:
        print("  geo error", q, e); res = ("", "")
    geo[q] = res
    time.sleep(1.1)   # regla de uso de Nominatim: 1 pedido por segundo
    return res


import unicodedata
def sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()

LOCALIDADES = ["Capitán Bermúdez", "Granadero Baigorria", "Baigorria", "Fray Luis Beltrán", "San Lorenzo", "Funes",
               "Roldán", "Pérez", "Villa Gobernador Gálvez", "Pueblo Esther", "Ibarlucea", "Arroyo Seco", "Soldini",
               "Zavalla", "Alvear"]
BARRIOS = ["Puerto Norte", "Pichincha", "Fisherton", "Echesortu", "Abasto", "Lourdes", "Arroyito", "Alberdi",
           "Martin", "Sexta", "Luis Agote", "Florida", "Saenz Pena", "Macrocentro", "Centro"]

def zona_de(texto):
    t = " " + sin_tildes(texto) + " "
    # calles que se llaman como barrios o pueblos
    t = re.sub(r"(san martin|bv\.? oro[nñ]o|cordoba|santa fe|alvear al|calle \w+|pje\.? \w+)", " ", t)
    for o in LOCALIDADES + BARRIOS:
        if re.search(r"\b" + re.escape(sin_tildes(o)) + r"\b", t):
            return {"Baigorria": "Granadero Baigorria"}.get(o, o)
    return None

# centro aproximado y radio (km) de cada localidad/barrio, para validar la geolocalización
CENTROS = {
    "Rosario": (-32.9468, -60.6393, 11), "Funes": (-32.9167, -60.8100, 7), "Roldán": (-32.8987, -60.9067, 6),
    "Granadero Baigorria": (-32.8567, -60.7068, 5), "Capitán Bermúdez": (-32.8266, -60.7184, 5),
    "Fray Luis Beltrán": (-32.7900, -60.7290, 5), "San Lorenzo": (-32.7450, -60.7360, 6), "Pérez": (-32.9983, -60.7686, 5),
    "Villa Gobernador Gálvez": (-33.0300, -60.6333, 6), "Pueblo Esther": (-33.0725, -60.5786, 5),
    "Ibarlucea": (-32.8530, -60.7870, 5), "Arroyo Seco": (-33.1550, -60.5100, 5), "Soldini": (-33.0230, -60.7560, 4),
    "Zavalla": (-33.0200, -60.8800, 4), "Alvear": (-33.0590, -60.6170, 4),
    # barrios de Rosario (centro aproximado)
    "Centro": (-32.9470, -60.6370, 2.5), "Macrocentro": (-32.9470, -60.6420, 3.5), "Pichincha": (-32.9380, -60.6460, 2),
    "Puerto Norte": (-32.9300, -60.6560, 2), "Fisherton": (-32.9270, -60.7370, 4), "Echesortu": (-32.9520, -60.6640, 2.5),
    "Abasto": (-32.9570, -60.6430, 2), "Lourdes": (-32.9430, -60.6520, 2), "Arroyito": (-32.9150, -60.6720, 3),
    "Alberdi": (-32.8960, -60.6890, 3), "Martin": (-32.9530, -60.6260, 2), "República de la Sexta": (-32.9610, -60.6280, 2),
    "Luis Agote": (-32.9400, -60.6630, 2), "Alta Florida": (-32.8890, -60.6960, 3), "Saenz Pena": (-32.9900, -60.6600, 3),
}

def km(a, b, c, d):
    import math
    R = 6371; p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))

def ubicar(r, geo, limite):
    """Devuelve (lat, lng, exacta). Solo acepta la dirección si cae dentro de su localidad/barrio."""
    zona = r["zona"]; ciudad = CIUDAD.get(zona, zona)
    centro = CENTROS.get(zona) or CENTROS.get(ciudad) or CENTROS["Rosario"]
    cc = CENTROS.get(ciudad) or centro
    if r["direccion"]:
        calle = re.sub(r"\s+al\s+", " ", r["direccion"], flags=re.I)
        q = f"{calle}, {ciudad}, Santa Fe, Argentina"
        la, ln = geocodificar(q, geo, limite, cc)
        try:
            la, ln = float(la), float(ln)
            ref, radio = (centro, centro[2] * 1.6) if zona in CENTROS and zona != ciudad else (cc, cc[2])
            if km(ref[0], ref[1], la, ln) <= radio:
                return f"{la:.6f}", f"{ln:.6f}", "si"
        except (TypeError, ValueError):
            pass
    return f"{centro[0]:.6f}", f"{centro[1]:.6f}", ""

# barrios de Rosario: para ubicar en el mapa se usa la ciudad
CIUDAD = {z: "Rosario" for z in ["Pichincha", "Puerto Norte", "Fisherton", "Echesortu", "Abasto", "Lourdes", "Arroyito",
          "Alberdi", "Martin", "República de la Sexta", "Luis Agote", "Alta Florida", "Saenz Pena", "Alvear",
          "Macrocentro", "Centro"]}

GENERICO = r"/(?:propiedad|propiedades|p|properties|site/properties|ficha|inmueble|inmuebles|detalle)[/-][^?#]*\d{4,}"
LISTADOS_TIPICOS = ["", "/propiedades", "/venta", "/Venta", "/alquiler", "/Alquiler", "/propiedades/todas/venta",
                    "/propiedades/todas/alquileres", "/site/properties", "/propiedades?operation=Venta",
                    "/propiedades?operation=Alquiler"]

def links_de_avisos(inmo):
    """Recorre las páginas de listado de la inmobiliaria y junta links a avisos."""
    patron = re.compile(inmo.get("patron_aviso") or GENERICO)
    listados = (inmo.get("listados") or "").strip()
    if not listados:
        base = inmo["web"].rstrip("/")
        listados = "|".join(base + p for p in LISTADOS_TIPICOS)
        if not inmo.get("paginacion"): inmo["paginacion"] = base + "/propiedades?page={n}"
    host = urlparse(listados.split("|")[0]).netloc.replace("www.", "")
    vistos, cola = set(), [u.strip() for u in listados.split("|") if u.strip()]
    for pagina in range(1, 30):
        if not cola: break
        url = cola.pop(0)
        html = bajar(url)
        if not html: continue
        nuevos = 0
        for h in leer(html).links:
            u = urljoin(url, h).split("#")[0]
            if patron.search(u) and u not in vistos and urlparse(u).netloc.replace("www.", "") == host:
                vistos.add(u); nuevos += 1
        # paginación simple: ?page=N
        if nuevos and "{n}" in inmo.get("paginacion", ""):
            cola.append(inmo["paginacion"].replace("{n}", str(pagina + 1)))
        if len(vistos) >= MAX_AVISOS: break
    return sorted(vistos)[:MAX_AVISOS]

def main():
    hoy = time.strftime("%Y-%m-%d")
    previas = {}
    try:
        with open("propiedades.csv", encoding="utf-8") as f:
            previas = {r["link"]: r for r in csv.DictReader(f)}
    except FileNotFoundError: pass
    with open("fuentes.csv", encoding="utf-8") as f:
        fuentes = [r for r in csv.DictReader(f) if r.get("activa", "si") == "si"]
    salida = {}
    from concurrent.futures import ThreadPoolExecutor
    def una(inmo):
        out = {}
        try:
            links = links_de_avisos(inmo)
        except Exception as e:
            print("!!", inmo["nombre"], e); return out
        print("==", inmo["nombre"], len(links), "avisos")
        for url in links:
            if url in previas and not REPROCESAR:  # ya la conocíamos: no la volvemos a bajar
                r = dict(previas[url]); r["visto_ultima_vez"] = hoy; out[url] = r; continue
            html = bajar(url)
            if not html: continue
            try: r = extraer_aviso(url, html, inmo)
            except Exception as e: print("  no se pudo leer", url, e); continue
            r["visto_primera_vez"] = previas.get(url, {}).get("visto_primera_vez") or hoy
            r["visto_ultima_vez"] = hoy
            out[url] = r
        return out
    with ThreadPoolExecutor(10) as ex:
        for out in ex.map(una, fuentes): salida.update(out)
    # Las destacadas las cargamos a mano en destacadas.csv (mismas columnas + foto)
    try:
        with open("destacadas.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["destacada"] = "si"; salida[r["link"]] = {k: r.get(k, "") for k in CAMPOS}
    except FileNotFoundError: pass
    from publicar import leer_bajas, es_baja   # inmobiliarias que pidieron no estar
    bajas = leer_bajas()
    salida = {u: r for u, r in salida.items() if not es_baja(r, bajas)}
    filas = sorted(salida.values(), key=lambda r: (r["destacada"] != "si", r["visto_primera_vez"]), reverse=False)
    with open("propiedades.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS); w.writeheader(); w.writerows(filas)
    # Un CSV por zona, porque My Maps acepta hasta 2.000 filas por capa
    grupos = {"centro": ["Centro", "Macrocentro", "Pichincha", "Puerto Norte", "Abasto", "Lourdes", "Echesortu", "Martin",
                         "República de la Sexta", "Luis Agote", "Saenz Pena", "Rosario"],
              "oeste": ["Fisherton", "Funes", "Roldán", "Roldan", "Pérez"],
              "norte": ["Arroyito", "Alberdi", "Alta Florida", "Granadero Baigorria", "Baigorria", "Ibarlucea", "Capitán Bermúdez"],
              "sur": ["Villa Gobernador Gálvez", "Pueblo Esther", "Alvear"]}
    for g, zs in grupos.items():
        with open(f"capa_{g}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CAMPOS); w.writeheader()
            w.writerows([r for r in filas if r["zona"] in zs][:2000])
    # capa_mapa.csv: solo lo que ve la gente en la ficha de My Maps
    def plata(r):
        # "AR$" y no "$": Google Sheets en español lee "$ 800.000" como el número 800
        try: return f'{"AR$" if r["moneda"] == "$" else r["moneda"]} {int(float(r["precio"])):,}'.replace(",", ".")
        except Exception: return "Consultar"
    geo = cargar_geo(); limite = [2500]
    with open("capa_mapa.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["nombre", "precio", "operacion", "tipo", "dormitorios", "m2", "direccion", "barrio",
                    "publica", "ver_aviso", "destacada", "ubicacion", "lat", "lng", "exacta", "foto",
                    "precio_num", "moneda", "nueva"])
        for r in filas:
            la, ln, exacta = ubicar(r, geo, limite)
            d = r["dormitorios"]
            dtxt = ("monoambiente" if r["tipo"] == "Departamento" else "") if str(d) == "0" else (f"{d} dorm" if d != "" else "")
            nombre = " · ".join(x for x in [plata(r), r["tipo"], dtxt] if x)
            w.writerow([nombre, plata(r), r["operacion"], r["tipo"], d, f'{r["m2"]} m²' if r["m2"] else "",
                        r["direccion"], r["zona"], r["publica"], r["link"], r["destacada"], r["ubicacion"],
                        la, ln, exacta, r.get("foto", ""), r["precio"], r["moneda"],
                        "si" if r["visto_primera_vez"] == hoy else ""])
    guardar_geo(geo)
    nuevas = sum(1 for r in filas if r["visto_primera_vez"] == hoy)
    print(f"Total {len(filas)} avisos, {nuevas} nuevos hoy")

if __name__ == "__main__":
    sys.exit(main())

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
PAUSA = 2.0          # segundos entre pedidos a un mismo sitio
MAX_AVISOS = 300     # por inmobiliaria y por corrida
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
    op = "Alquiler" if re.search(r"\balquiler\b", low[:400]) else "Venta"
    tipo = next((t for t in ["Departamento", "Casa", "PH", "Terreno", "Lote", "Local", "Oficina", "Cochera", "Galpón"]
                 if t.lower() in low[:400]), "Propiedad")
    dorm = re.search(r"(\d+)\s*dorm", low); m2 = re.search(r"(\d{2,5})\s*m(?:²|2)", low)
    calle = re.search(r"([A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ\.\s]{2,30}?\s(?:al\s)?\d{2,5})", titulo)
    zona = inmo["localidad"]
    for z in ZONAS:
        if z.lower() in low[:600]: zona = z; break
    direccion = calle.group(1).strip() if calle else ""
    return {
        "id": inmo["nombre"][:12] + "-" + re.sub(r"\W", "", urlparse(url).path)[-24:],
        "titulo": titulo[:140], "operacion": op, "tipo": tipo, "precio": precio, "moneda": moneda,
        "dormitorios": dorm.group(1) if dorm else "", "m2": m2.group(1) if m2 else "",
        "direccion": direccion, "zona": zona,
        "ubicacion": f"{direccion}, {zona}, Santa Fe, Argentina" if direccion else f"{zona}, Santa Fe, Argentina",
        "publica": inmo["nombre"], "link": url, "destacada": "", "foto": "",
    }

ZONAS = ["Pichincha", "Puerto Norte", "Fisherton", "Echesortu", "Abasto", "Lourdes", "Arroyito", "Alberdi",
         "Centro", "Barrio Martin", "Funes", "Roldán", "Roldan", "Granadero Baigorria", "Baigorria", "Pérez",
         "Villa Gobernador Gálvez", "Pueblo Esther", "Ibarlucea", "Capitán Bermúdez", "Rosario"]

def links_de_avisos(inmo):
    """Recorre las páginas de listado de la inmobiliaria y junta links a avisos."""
    patron = re.compile(inmo["patron_aviso"])
    vistos, cola = set(), [u.strip() for u in inmo["listados"].split("|") if u.strip()]
    for pagina in range(1, 30):
        if not cola: break
        url = cola.pop(0)
        html = bajar(url)
        if not html: continue
        nuevos = 0
        for h in leer(html).links:
            u = urljoin(url, h).split("#")[0]
            if patron.search(u) and u not in vistos:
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
    for inmo in fuentes:
        print("==", inmo["nombre"])
        for url in links_de_avisos(inmo):
            if url in previas:            # ya la conocíamos: no la volvemos a bajar
                r = dict(previas[url]); r["visto_ultima_vez"] = hoy; salida[url] = r; continue
            html = bajar(url)
            if not html: continue
            r = extraer_aviso(url, html, inmo)
            r["visto_primera_vez"] = r["visto_ultima_vez"] = hoy
            salida[url] = r
    # Las destacadas las cargamos a mano en destacadas.csv (mismas columnas + foto)
    try:
        with open("destacadas.csv", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                r["destacada"] = "si"; salida[r["link"]] = {k: r.get(k, "") for k in CAMPOS}
    except FileNotFoundError: pass
    filas = sorted(salida.values(), key=lambda r: (r["destacada"] != "si", r["visto_primera_vez"]), reverse=False)
    with open("propiedades.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS); w.writeheader(); w.writerows(filas)
    # Un CSV por zona, porque My Maps acepta hasta 2.000 filas por capa
    grupos = {"centro": ["Centro", "Pichincha", "Puerto Norte", "Abasto", "Lourdes", "Echesortu", "Barrio Martin", "Rosario"],
              "oeste": ["Fisherton", "Funes", "Roldán", "Roldan", "Pérez"],
              "norte": ["Arroyito", "Alberdi", "Granadero Baigorria", "Baigorria", "Ibarlucea", "Capitán Bermúdez"],
              "sur": ["Villa Gobernador Gálvez", "Pueblo Esther"]}
    for g, zs in grupos.items():
        with open(f"capa_{g}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CAMPOS); w.writeheader()
            w.writerows([r for r in filas if r["zona"] in zs][:2000])
    nuevas = sum(1 for r in filas if r["visto_primera_vez"] == hoy)
    print(f"Total {len(filas)} avisos, {nuevas} nuevos hoy")

if __name__ == "__main__":
    sys.exit(main())

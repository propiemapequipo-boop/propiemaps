"""Páginas para Google: una por búsqueda real (tipo + operación + zona), sitemap.xml y robots.txt.
Se corre en cada build de Cloudflare Pages: python3 seo.py  (escribe en public/)."""
import csv, html, os, re, unicodedata, datetime, json

SITIO = "https://propiemaps.com.ar"
OUT = "public"
HOY = datetime.date.today().isoformat()

def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")

GRUPOS = [("departamentos", "Departamentos", r"^(departamento|duplex|monoambiente|loft|triplex)$"),
          ("ph-y-pasillos", "PH y departamentos de pasillo", r"^(ph|departamento de pasillo)$"),
          ("casas", "Casas", r"^(casa|quinta|chalet)$"),
          ("terrenos", "Terrenos y lotes", r"^(terreno|terreno o lote|terrenos industriales|lote|campo)$"),
          ("cocheras", "Cocheras", r"^(cochera)$"),
          ("locales", "Locales comerciales", r"^(local|local comercial|negocio o fondo de comercio)$"),
          ("oficinas", "Oficinas", r"^(oficina|consultorio)$")]
LOCALIDADES = {"funes", "roldan", "san lorenzo", "granadero baigorria", "pueblo esther", "ibarlucea", "villa gobernador galvez", "perez",
               "capitan bermudez", "fray luis beltran", "arroyo seco", "alvarez", "soldini", "zavalla", "ricardone", "puerto general san martin",
               "timbues", "oliveros", "acebal", "coronel dominguez", "pinero", "fighiera", "general lagos", "alvear", "villa constitucion", "carcarana"}
POPULAR = {"alberto olmedo": "Pichincha", "nuestra sra. de lourdes": "Lourdes", "republica la 6ta.": "La Sexta",
           "las malvinas": "Refinería y Puerto Norte", "barrio del abasto": "Abasto", "espana y hospitales": "España y Hospitales"}

def leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            r = list(csv.DictReader(f))
        return r if r and "ver_aviso" in r[0] else []
    except FileNotFoundError:
        return []

def grupo(t):
    n = norm(t)
    for k, nombre, rx in GRUPOS:
        if re.match(rx, n):
            return k
    return ""

def main():
    filas, vistos = [], set()
    for p in [p for i in range(4) for p in leer(f"capa_propia_{i}.txt")] + leer("capa_mapa.csv"):
        u = p.get("ver_aviso")
        k = (u, p.get("direccion"), p.get("precio"), p.get("m2"))
        if not u or k in vistos:
            continue
        vistos.add(k)
        p["g"] = grupo(p.get("tipo", ""))
        b = norm(p.get("barrio"))
        p["ciudad"] = p.get("ciudad") or (p.get("barrio") if b in LOCALIDADES else "Rosario")
        p["zona"] = p["ciudad"] if p["ciudad"] != "Rosario" else (POPULAR.get(b) or (p.get("barrio") if b and b != "rosario" else ""))
        filas.append(p)
    os.makedirs(f"{OUT}/p", exist_ok=True)
    paginas = []
    def pagina(nombre_archivo, titulo, h1, intro, lista, q):
        lista = sorted(lista, key=lambda p: (not p.get("foto"), p.get("creado", "")), reverse=False)[:40]
        items = "".join(
            f'<li><a href="{html.escape(p["ver_aviso"])}" rel="nofollow noopener" target="_blank">'
            f'{"<img src=" + chr(34) + html.escape(p["foto"]) + chr(34) + " alt=" + chr(34) + chr(34) + " loading=lazy referrerpolicy=no-referrer>" if p.get("foto") else ""}'
            f'<b>{html.escape(p.get("precio") or "Consultar")}</b> · {html.escape(p.get("tipo", ""))}'
            f'{" · " + p["dormitorios"] + " dorm." if p.get("dormitorios") else ""}{" · " + html.escape(p["m2"]) if p.get("m2") else ""}<br>'
            f'{html.escape(p.get("direccion") or "")} {("· " + html.escape(p["barrio"])) if p.get("barrio") else ""}<br><small>Publica: {html.escape(p.get("publica", ""))}</small></a></li>'
            for p in lista)
        ld = {"@context": "https://schema.org", "@type": "ItemList", "name": h1, "numberOfItems": len(lista),
              "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": p["ver_aviso"]} for i, p in enumerate(lista[:20])]}
        doc = f"""<!DOCTYPE html><html lang="es-AR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(titulo)}</title><meta name="description" content="{html.escape(intro[:155])}">
<link rel="canonical" href="{SITIO}/p/{nombre_archivo}"><meta property="og:title" content="{html.escape(titulo)}"><meta property="og:description" content="{html.escape(intro[:155])}">
<meta name="robots" content="index,follow"><script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
<style>body{{margin:0;background:#0b0c0e;color:#eef0f2;font:16px/1.5 system-ui,sans-serif}}main{{max-width:860px;margin:auto;padding:20px}}a{{color:inherit}}
.top{{display:flex;justify-content:space-between;align-items:center}}.logo{{color:#e31e2a;font-weight:900;font-size:24px;text-decoration:none}}
.cta{{display:inline-block;background:#e31e2a;color:#fff;padding:12px 18px;border-radius:12px;font-weight:800;text-decoration:none;margin:10px 0}}
ul{{list-style:none;padding:0;display:grid;gap:12px}}li a{{display:block;background:#15171a;border:1px solid #262a30;border-radius:14px;padding:12px;text-decoration:none;overflow:hidden}}
li img{{float:left;width:110px;height:80px;object-fit:cover;border-radius:10px;margin-right:12px}}small{{color:#9aa1a9}}h1{{line-height:1.15}}</style></head>
<body><main><div class="top"><a class="logo" href="/">propiemaps</a><a href="/">Ver el mapa</a></div>
<h1>{html.escape(h1)}</h1><p>{html.escape(intro)}</p><a class="cta" href="/?q={html.escape(q)}">Ver las {len(lista) if len(lista) < 40 else "+40"} en el mapa →</a>
<ul>{items}</ul><p><small>Avisos de todas las inmobiliarias de Rosario y zona, actualizados todos los días ({HOY}). Propiemaps es gratis: consultás directo con la inmobiliaria.</small></p>
<p><a href="/p/">Más búsquedas</a></p></main></body></html>"""
        with open(f"{OUT}/p/{nombre_archivo}", "w", encoding="utf-8") as f:
            f.write(doc)
        paginas.append((nombre_archivo, h1))

    combos = {}
    for p in filas:
        if not p["g"] or not p["zona"] or p.get("operacion") not in ("Venta", "Alquiler"):
            continue
        combos.setdefault((p["g"], p["operacion"], p["zona"]), []).append(p)
        combos.setdefault((p["g"], p["operacion"], "Rosario y zona"), []).append(p)
    nombres = {k: n for k, n, _ in GRUPOS}
    for (g, op, zona), lista in combos.items():
        if len(lista) < 5:
            continue
        opn = "en venta" if op == "Venta" else "en alquiler"
        h1 = f"{nombres[g]} {opn} en {zona}"
        intro = (f"{len(lista)} {nombres[g].lower()} {opn} en {zona}, de todas las inmobiliarias, en un solo mapa. "
                 f"Precios, fotos y contacto directo con la inmobiliaria, sin intermediarios.")
        q = f"{g.split('-')[0]} {'alquiler' if op == 'Alquiler' else 'venta'} {zona if zona != 'Rosario y zona' else ''}".strip()
        pagina(f"{g}-{'venta' if op == 'Venta' else 'alquiler'}-{slug(zona)}.html", f"{h1} | Propiemaps", h1, intro, lista, q)
    # páginas para dueños
    for archivo, h1, intro in [("vender-mi-casa-en-rosario.html", "Vender mi casa en Rosario",
                                "¿Querés vender tu casa o departamento en Rosario o zona? Mirá a qué precio se publican propiedades parecidas en tu barrio y contactá a una inmobiliaria matriculada. Tasación sin costo."),
                               ("tasar-mi-propiedad-en-rosario.html", "Tasar mi propiedad en Rosario",
                                "Pedí la tasación de tu propiedad en Rosario y zona sin costo, con inmobiliarias y corredores matriculados que ya publican en Propiemaps.")]:
        pagina(archivo, f"{h1} | Propiemaps", h1, intro, [p for p in filas if p.get("operacion") == "Venta" and p.get("foto")][:20], "venta")
    # índice, sitemap y robots
    lis = "".join(f'<li><a href="/p/{a}">{html.escape(t)}</a></li>' for a, t in sorted(paginas, key=lambda x: x[1]))
    with open(f"{OUT}/p/index.html", "w", encoding="utf-8") as f:
        f.write(f'<!DOCTYPE html><html lang="es-AR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Búsquedas de propiedades en Rosario y zona | Propiemaps</title>'
                f'<style>body{{background:#0b0c0e;color:#eef0f2;font:16px/1.6 system-ui;max-width:860px;margin:auto;padding:20px}}a{{color:#eef0f2}}</style></head><body><a href="/" style="color:#e31e2a;font-weight:900;font-size:24px;text-decoration:none">propiemaps</a><h1>Búsquedas de propiedades en Rosario y zona</h1><ul>{lis}</ul></body></html>')
    urls = [f"{SITIO}/", f"{SITIO}/p/"] + [f"{SITIO}/p/{a}" for a, _ in paginas]
    with open(f"{OUT}/sitemap.xml", "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                + "".join(f"<url><loc>{u}</loc><lastmod>{HOY}</lastmod></url>" for u in urls) + "</urlset>")
    with open(f"{OUT}/robots.txt", "w", encoding="utf-8") as f:
        f.write("User-agent: *\nAllow: /\nDisallow: /*.csv$\n\n"
                + "".join(f"User-agent: {b}\nDisallow: /\n\n" for b in ["GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "anthropic-ai", "PerplexityBot", "Bytespider", "Applebot-Extended"])
                + f"Sitemap: {SITIO}/sitemap.xml\n")
    print(len(paginas), "páginas")

if __name__ == "__main__":
    main()

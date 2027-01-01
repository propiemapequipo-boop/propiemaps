"""Lee los avisos de propia.com.ar (portal del Colegio de Corredores Inmobiliarios de Rosario,
donde publican todas las inmobiliarias matriculadas de la región).

Respeta robots.txt: usa el sitemap público y las páginas /propiedad/... (no toca /api/).
Es incremental: solo baja avisos nuevos o modificados (lastmod del sitemap) y saca del mapa
los que ya no están en el sitemap. La primera carga se reparte en varios días.

Salida:
  capa_propia_0..3.txt   -> avisos dentro de Rosario y zona, mismo formato (csv) que capa_mapa.csv
  det/000..255.txt       -> fotos, resumen y datos de cada aviso; la web baja solo la parte que necesita
  Van en partes porque Cloudflare no publica archivos de más de 25 MB, y en .txt porque así viajan comprimidos.
  capa_propia_resto.csv  -> avisos fuera de la zona o sin datos (para no volver a bajarlos)
"""
import csv, json, re, time, datetime, urllib.request, urllib.error, os, html as H
from publicar import leer_bajas, es_baja, publicar

BASE = "https://propia.com.ar"
UA = "PropiemapsBot/0.2 (+https://propiemapequipo-boop.github.io/propiemaps; propiemap.equipo@gmail.com)"
PAUSA = 1.2
TIEMPO_MAX = 5 * 3600 + 15 * 60      # GitHub corta a las 6 h
ZONA = (-33.40, -32.60, -61.30, -60.30)   # lat_min, lat_max, lng_min, lng_max
RESTO = "capa_propia_resto.csv"
SALIDA, N_SALIDA = "capa_propia_{}.txt", 4      # si cambian, cambiar también index.html
DETALLE, N_DETALLE = "det/{:03d}.txt", 256
SIN_NOMBRE = "Inmobiliaria matriculada"
DET = ["ver_aviso", "fotos", "resumen", "banos", "cocheras", "cubierta", "expensas", "extras"]
CAMPOS = ["nombre", "precio", "operacion", "tipo", "dormitorios", "m2", "direccion", "barrio", "publica",
          "ver_aviso", "destacada", "ubicacion", "lat", "lng", "exacta", "foto", "precio_num", "moneda",
          "nueva", "lastmod", "creado", "claves", "autor", "tags", "ciudad", "v", "empresa"]
INICIO = time.time()


def bajar(url, intentos=3):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return None
            time.sleep(5 * (i + 1))
        except Exception:
            time.sleep(5 * (i + 1))
    return ""


def sitemap():
    idx = bajar(BASE + "/sitemap_index.xml") or ""
    urls = {}
    for loc in re.findall(r"<loc>([^<]+properties\d+\.xml)</loc>", idx):
        xml = bajar(loc) or ""
        for bloque in re.findall(r"<url>(.*?)</url>", xml, re.S):
            u = re.search(r"<loc>([^<]+)</loc>", bloque)
            m = re.search(r"<lastmod>([^<]+)</lastmod>", bloque)
            if u and "/propiedad/" in u.group(1):
                urls[u.group(1).strip()] = m.group(1).strip() if m else ""
        time.sleep(PAUSA)
    return urls


def nuxt(html):
    m = re.search(r'id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None, None
    a = json.loads(m.group(1))
    for o in a:
        if isinstance(o, dict) and "latitude" in o and "company_id" in o:
            return a, o
    return a, None


def val(a, i, prof=0, lim=40):
    """Resuelve un valor del formato 'devalue' que usa Nuxt."""
    if not isinstance(i, int) or i < 0 or i >= len(a) or prof > 4:
        return None
    v = a[i]
    if isinstance(v, list):
        if v and isinstance(v[0], str) and v[0] in ("Reactive", "ShallowReactive", "Ref", "ShallowRef"):
            return val(a, v[1], prof + 1, lim)
        return [val(a, x, prof + 1, lim) for x in v[:lim]]
    if isinstance(v, dict):
        return {k: val(a, x, prof + 1, lim) for k, x in v.items()}
    return v


def nombre_de(a, o, campo):
    d = val(a, o.get(campo))
    return (d or {}).get("name") or "" if isinstance(d, dict) else ""


def miles(n):
    return f"{int(n):,}".replace(",", ".")


def titulo_lindo(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s.title() if s.isupper() else s


def leer(url, lastmod):
    html = bajar(url)
    if html is None:
        return "borrar", None
    if not html:
        return "error", None
    a, o = nuxt(html)
    if not o:
        return "resto", None
    g = lambda k: val(a, o.get(k))
    lat, lng = g("latitude"), g("longitude")
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        lat = lng = 0.0
    if not (ZONA[0] <= lat <= ZONA[1] and ZONA[2] <= lng <= ZONA[3]):
        return "resto", None
    op = nombre_de(a, o, "operation_id")
    op = "Alquiler" if "lquiler" in op else ("Venta" if "enta" in op else op or "Venta")
    tipo = nombre_de(a, o, "type_id") or "Propiedad"
    cur = val(a, o.get("currency_id")) or {}
    sim = (cur.get("symbol") or "") if isinstance(cur, dict) else ""
    moneda = "US$" if ("U" in sim or "D" in sim) else "AR$"
    precio_num = ""
    try:
        p = float(g("price") or 0)
        if p > 0 and not g("hide_price"):
            precio_num = str(int(p))
    except (TypeError, ValueError):
        pass
    precio = f"{moneda} {miles(precio_num)}" if precio_num else "Consultar"
    n, tit = int(precio_num or 0), (g("title") or "").lower()
    if op == "Alquiler" and moneda == "US$" and n >= 20000:
        op = "Venta"
    elif op == "Venta" and n and "venta" not in tit and ((moneda == "US$" and n < 5000) or (moneda != "US$" and n < 3000000)):
        op = "Alquiler"
    dorm = g("bedrooms")
    dorm = str(int(dorm)) if isinstance(dorm, (int, float)) and tipo in ("Departamento", "Casa", "PH", "Dúplex", "Duplex") else ""
    m2 = g("area") or g("covered_area") or 0
    try:
        m2 = f"{round(float(m2))} m²" if float(m2) > 0 else ""
    except (TypeError, ValueError):
        m2 = ""
    ciudad = nombre_de(a, o, "location_city_id")
    barrio = nombre_de(a, o, "location_neighborhood_id")
    barrio = barrio if ciudad == "Rosario" and barrio else (ciudad or barrio)
    comp = val(a, o.get("company_id")) or {}
    comp = comp if isinstance(comp, dict) else {}
    empresa = str(comp.get("slug") or comp.get("id") or "-")   # "jesus-inmobiliaria-2043"
    publica = (titulo_lindo(comp.get("name")) or re.sub(r"[-\s]*\d+$", "", empresa).replace("-", " ").strip().title() or SIN_NOMBRE)
    foto = re.search(r'<meta property="og:image" content="([^"]+)"', html)
    creado = (g("date_created") or "")[:10]
    hoy = datetime.date.today()
    try:
        nueva = "si" if (hoy - datetime.date.fromisoformat(creado)).days <= 1 else ""
    except ValueError:
        nueva = ""
    desc = ""
    for k in ("description", "descripcion", "body", "text", "observations"):
        v = g(k)
        if isinstance(v, str) and len(v) > len(desc):
            desc = v
    desc = re.sub(r"<[^>]+>", " ", H.unescape(desc))
    nombres = re.findall(r"(?i:edificio|torres?|complejo|condominio|barrio cerrado|barrio privado|country|emprendimiento|desarrollo)\s+((?:[A-ZÁÉÍÓÚÑ][\wáéíóúñ'-]+\s?){1,3})", desc)
    claves = " ".join(dict.fromkeys(n.strip() for n in nombres))[:80]
    texto = (g("title") or "") + " " + desc
    extra = ""
    for k in ("conforts", "services", "extra_attributes", "amenities", "features", "environments"):
        try:
            extra += " " + json.dumps(val(a, o.get(k)), ensure_ascii=False, default=str)
        except Exception:
            pass
    t = sin_tildes((texto + " " + extra).lower())
    TAGS = {"pileta": r"pileta|piscina", "cochera": r"cochera|garage|garaje", "patio": r"\bpatio", "jardin": r"jardin|parque propio",
            "terraza": r"terraza", "balcon": r"balcon", "parrilla": r"parrilla|quincho|asador", "amenities": r"amenities|gimnasio|solarium|\bsum\b",
            "condominio barrio cerrado": r"barrio cerrado|barrio privado|country|condominio|club de campo",
            "a estrenar": r"a estrenar|estrenar", "pozo": r"en pozo|desde el pozo|en construccion", "apto credito": r"apto credito|apto banco|apto para credito",
            "mascotas": r"mascota|pet friendly", "vista al rio": r"vista al rio|vista rio|frente al rio|vista al parana",
            "pasillo interno": r"\bpasillo\b|\binterno\b|al fondo", "reciclar": r"a reciclar|para reciclar|a refaccionar|para refaccionar",
            "reciclado": r"reciclad", "luminoso": r"luminos", "al frente": r"al frente", "amoblado": r"amoblad|amueblad"}
    tags = " ".join(k for k, rx in TAGS.items() if re.search(rx, t))
    autor = "si" if re.search(r"(?i)(de autor(?!es)|dise[ñn]o de arquitect|estudio de arquitectura|proyectad[oa] por|dise[ñn]ad[oa] por (el |la )?(arq|estudio)|obra (del|de la) arq|firmad[oa] por|arquitectura contempor[aá]nea|premiad[oa]|arq\. [A-ZÁÉÍÓÚ][a-zá-ú]+ [A-ZÁÉÍÓÚ])", texto) else ""
    # ficha corta para ver sin salir de la página: hasta 6 fotos, resumen y datos clave
    fotos = []
    for im in sorted([x for x in (val(a, o.get("images"), lim=12) or []) if isinstance(x, dict)], key=lambda x: x.get("order") or 99):
        u = im.get("url_external") or im.get("url_do") or ""
        if u.startswith("http") and u not in fotos:
            fotos.append(u)
    resumen = re.sub(r"\s+", " ", desc).strip()
    if len(resumen) > 320:
        resumen = resumen[:320].rsplit(" ", 1)[0] + "…"
    nombres = []
    for k, sub in (("environments", "environment_id"), ("conforts", "confort_id"), ("extra_attributes", None)):
        for x in (val(a, o.get(k)) or []):
            nm = (x.get(sub) or {}).get("name") if sub and isinstance(x, dict) and isinstance(x.get(sub), dict) else (x.get("name") if isinstance(x, dict) else None)
            if isinstance(nm, str) and nm not in nombres:
                nombres.append(nm)
    num = lambda v: (str(int(float(v))) if str(v).replace(".", "", 1).isdigit() and float(v) > 0 else "")
    det = {"fotos": "|".join(fotos[:6]), "resumen": resumen, "banos": num(g("bathrooms") or 0), "cocheras": num(g("garages") or 0),
           "cubierta": num(g("covered_area") or 0), "expensas": num(g("expenses") or 0), "extras": " · ".join(nombres[:12])}
    return "ok", {
        **det,
        "claves": claves, "autor": autor, "tags": tags, "ciudad": ciudad or "", "v": "3", "empresa": empresa,
        "nombre": titulo_lindo(g("title") or "")[:90], "precio": precio, "operacion": op, "tipo": tipo,
        "dormitorios": dorm, "m2": m2, "direccion": titulo_lindo(g("address_to_show") or "")[:60],
        "barrio": barrio, "publica": publica, "ver_aviso": url, "destacada": "", "ubicacion": "",
        "lat": f"{lat:.6f}", "lng": f"{lng:.6f}", "exacta": "si",
        "foto": H.unescape(foto.group(1)) if foto and "logo" not in foto.group(1) else "",
        "precio_num": precio_num, "moneda": moneda if precio_num else "", "nueva": nueva,
        "lastmod": lastmod, "creado": creado,
    }


def sin_tildes(x):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", x) if unicodedata.category(c) != "Mn")


def subir_parcial(n):
    """En GitHub Actions: guarda y sube lo hecho hasta ahora, para que la web lo vea sin esperar al final."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    import subprocess
    g = ["git", "-c", "user.name=propiemaps-bot", "-c", "user.email=propiemap.equipo@gmail.com"]
    try:
        subprocess.run(g + ["add", RESTO, "det", "capa_propia.csv", "capa_detalle.csv"] + [SALIDA.format(i) for i in range(N_SALIDA)], check=True)
        if subprocess.run(g + ["commit", "-m", f"Propia parcial ({n})"]).returncode == 0:
            subprocess.run(g + ["pull", "--rebase", "-X", "theirs"], check=True)
            subprocess.run(g + ["push"], check=True)
            print("subido parcial", n)
    except Exception as e:
        print("no se pudo subir parcial:", e)
        subprocess.run(["git", "rebase", "--abort"])


def cargar(ruta):
    if not os.path.exists(ruta):
        return {}
    with open(ruta, encoding="utf-8") as f:
        return {r["ver_aviso"]: r for r in csv.DictReader(f)}


def guardar(ruta, filas, campos):
    with open(ruta, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(filas, key=lambda r: r.get("creado", ""), reverse=True))


def parte(url, n):
    """En qué parte va cada aviso. La misma cuenta está en index.html."""
    h = 0
    for c in url:
        h = (h * 31 + ord(c)) % 4294967296
    return h % n


def cargar_partes(ruta, n):
    filas = {}
    for i in range(n):
        filas.update(cargar(ruta.format(i)))
    return filas


def guardar_partes(ruta, n, filas, campos):
    partes = [[] for _ in range(n)]
    for r in filas:
        partes[parte(r["ver_aviso"], n)].append(r)
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    for i, p in enumerate(partes):
        guardar(ruta.format(i), p, campos)


def guardar_todo(hechos, resto):
    b = leer_bajas()
    for u in [u for u, r in hechos.items() if es_baja(r, b)]:   # pidieron la baja: no se muestran ni se vuelven a bajar
        resto[u] = {"ver_aviso": u, "lastmod": hechos.pop(u).get("lastmod", "")}
    guardar_partes(SALIDA, N_SALIDA, hechos.values(), CAMPOS)
    guardar_partes(DETALLE, N_DETALLE, hechos.values(), DET)
    guardar(RESTO, resto.values(), ["ver_aviso", "lastmod"])
    publicar(hechos.values())


def cargar_hechos():
    hechos = cargar_partes(SALIDA, N_SALIDA)
    for u, d in cargar_partes(DETALLE, N_DETALLE).items():   # la ficha corta vive en otro archivo
        if u in hechos:
            hechos[u].update({k: d.get(k, "") for k in DET[1:]})
    return hechos


def main():
    urls = sitemap()
    if len(urls) < 1000:
        print("Sitemap vacío o caído, no toco nada:", len(urls))
        return
    hechos, resto = cargar_hechos(), cargar(RESTO)
    # Lo que ya no está en el sitemap se dio de baja: sale del mapa.
    bajas = [u for u in hechos if u not in urls]
    for u in bajas:
        del hechos[u]
    for u in [u for u in resto if u not in urls]:
        del resto[u]
    hoy = datetime.date.today()
    for r in hechos.values():   # "Nueva" solo dura 2 días
        try:
            r["nueva"] = "si" if (hoy - datetime.date.fromisoformat(r["creado"])).days <= 1 else ""
        except ValueError:
            r["nueva"] = ""
    pend = [(u, lm) for u, lm in urls.items()
            if (hechos.get(u) or resto.get(u) or {}).get("lastmod") != lm
            or (u in hechos and hechos[u].get("publica") == SIN_NOMBRE and not hechos[u].get("empresa"))   # para saber de quién es
            or (u in hechos and hechos[u].get("v") != "3")]   # una vez: re-lee los viejos para sumar descripción/autor
    pend.sort(key=lambda x: x[1], reverse=True)   # primero lo más reciente
    print(f"sitemap {len(urls)} · en mapa {len(hechos)} · bajas {len(bajas)} · pendientes {len(pend)}")
    n = errores = 0
    for u, lm in pend:
        if time.time() - INICIO > TIEMPO_MAX:
            break
        estado, fila = leer(u, lm)
        n += 1
        if estado == "ok":
            hechos[u] = fila
            resto.pop(u, None)
        elif estado == "resto":
            resto[u] = {"ver_aviso": u, "lastmod": lm}
            hechos.pop(u, None)
        elif estado == "borrar":
            hechos.pop(u, None)
        else:
            errores += 1
            if errores > 200 and errores > n * 0.5:
                print("Demasiados errores, corto para no molestar al sitio")
                break
        if n % 500 == 0:
            print(n, "leídos", len(hechos), "en mapa")
            guardar_todo(hechos, resto)
            if n % 1500 == 0:
                subir_parcial(n)
        time.sleep(PAUSA)
    guardar_todo(hechos, resto)
    print(f"listo: leídos {n}, errores {errores}, en mapa {len(hechos)}, quedan {len(pend) - n}")


if __name__ == "__main__":
    main()

"""Prepara lo que lee la página y aplica las bajas pedidas por las inmobiliarias.

bajas.csv (una fila por pedido; alcanza con completar una de las tres primeras columnas):
  inmobiliaria -> nombre tal como figura en "Publica:" (da igual mayúsculas, tildes o "Propiedades")
  empresa      -> ficha de la inmobiliaria en Propia, por ejemplo jesus-inmobiliaria-2043 (o solo 2043)
  aviso        -> link de un aviso puntual
  fecha        -> cuándo lo pidió

Cloudflare solo publica index.html, capa_propia.csv, capa_mapa.csv y capa_detalle.csv, de hasta 25 MB. Por eso:
  capa_propia.csv  -> todos los avisos de Propia, comprimidos con gzip, sin la foto
  capa_detalle.csv -> la foto de cada aviso, en el mismo orden, comprimida con gzip
"""
import csv, gzip, hashlib, io, os, re, subprocess, unicodedata

CAMPOS_WEB = ["nombre", "ver_aviso", "precio", "operacion", "tipo", "dormitorios", "m2", "direccion", "barrio", "publica",
              "lat", "lng", "exacta", "precio_num", "moneda", "nueva", "creado", "claves", "autor", "tags", "ciudad"]
RUBRO = r"\b(propiedades|propiedad|inmobiliaria|inmobiliarios|inmobiliario|negocios|servicios|bienes raices|grupo|estudio|srl|s\.r\.l\.?|s\.a\.?|sa|sociedad|corredor|corredora|inmuebles|desarrollos|emprendimientos|operaciones)\b"


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "").lower()) if unicodedata.category(c) != "Mn")


def clave(s):
    """Mismo criterio que index.html para juntar 'Prey' y 'Prey Propiedades'."""
    k = re.sub(r"[^a-z0-9]", "", re.sub(RUBRO, " ", norm(s)))
    return k if len(k) >= 3 else re.sub(r"[^a-z0-9]", "", norm(s))


def num_empresa(s):
    m = re.search(r"(\d+)/?\s*$", str(s or ""))
    return m.group(1) if m else ""


def leer_bajas():
    texto = ""
    if os.environ.get("GITHUB_ACTIONS"):   # el robot puede estar corriendo hace horas: se mira la lista de ahora
        try:
            subprocess.run(["git", "fetch", "-q", "origin", "main"], check=True, timeout=60)
            texto = subprocess.run(["git", "show", "FETCH_HEAD:bajas.csv"], check=True, capture_output=True, timeout=30).stdout.decode("utf-8")
        except Exception as e:
            print("bajas.csv: uso la copia local:", e)
    if not texto and os.path.exists("bajas.csv"):
        with open("bajas.csv", encoding="utf-8") as f:
            texto = f.read()
    b = {"nombres": set(), "empresas": set(), "avisos": set()}
    for r in csv.DictReader(io.StringIO(texto.lstrip("\ufeff"))):
        if clave(r.get("inmobiliaria")):
            b["nombres"].add(clave(r["inmobiliaria"]))
        if num_empresa(r.get("empresa")):
            b["empresas"].add(num_empresa(r["empresa"]))
        if (r.get("aviso") or "").strip():
            b["avisos"].add(r["aviso"].strip().rstrip("/"))
    return b


def es_baja(r, b):
    return (clave(r.get("publica")) in b["nombres"] or num_empresa(r.get("empresa")) in b["empresas"]
            or (r.get("ver_aviso") or r.get("link") or "").rstrip("/") in b["avisos"])


def publicar(filas):
    filas = sorted(filas, key=lambda r: (r.get("publica", ""), r["ver_aviso"]))
    sello = hashlib.sha1("\n".join(r["ver_aviso"] + r.get("foto", "") for r in filas).encode()).hexdigest()[:12]
    t = io.StringIO()
    w = csv.writer(t, lineterminator="\n")
    w.writerow(CAMPOS_WEB + [sello])
    for r in filas:
        w.writerow([r.get(k, "") for k in CAMPOS_WEB] + ["1" if r.get("foto") else ""])
    fotos = "\n".join([sello] + [re.sub(r"\s", "", r.get("foto", "")) for r in filas])
    for ruta, texto in (("capa_propia.csv", t.getvalue()), ("capa_detalle.csv", fotos)):
        with open(ruta, "wb") as f:
            f.write(gzip.compress(texto.encode("utf-8"), 9, mtime=0))
        print(ruta, len(filas), "avisos,", round(os.path.getsize(ruta) / 1e6, 1), "MB")


def limpiar_csv(ruta, b):
    if not os.path.exists(ruta):
        return
    with open(ruta, encoding="utf-8", newline="") as f:
        d = csv.DictReader(f)
        campos, filas = d.fieldnames, list(d)
    quedan = [r for r in filas if not es_baja(r, b)]
    if len(quedan) != len(filas):
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            w.writerows(quedan)
        print(ruta, "bajas:", len(filas) - len(quedan))


if __name__ == "__main__":   # cuando cambia bajas.csv: saca los avisos enseguida
    import propia
    for ruta in ["propiedades.csv"] + [f"capa_{z}.csv" for z in ("mapa", "centro", "norte", "oeste", "sur")]:
        limpiar_csv(ruta, leer_bajas())
    propia.guardar_todo(propia.cargar_hechos(), propia.cargar(propia.RESTO))

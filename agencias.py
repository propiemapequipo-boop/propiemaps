"""Directorio de inmobiliarias matriculadas (Colegio de Corredores de Rosario) desde las fichas
públicas de propia.com.ar/inmobiliaria/<slug> (listadas en su sitemap).
Salida: inmobiliarias.csv con nombre, localidad, email, teléfono, WhatsApp, web, Instagram y Facebook.
Sirve para etiquetarlas en Instagram, invitarlas por mail y armar la sección de tasaciones."""
import csv, json, re, time, urllib.request, urllib.error

BASE = "https://propia.com.ar"
UA = "PropiemapsBot/0.2 (+https://propiemaps.com.ar; propiemap.equipo@gmail.com)"
PAUSA = 1.2
CAMPOS = ["nombre", "localidad", "direccion", "email", "telefono", "whatsapp", "web", "instagram", "facebook", "ficha"]


def bajar(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return ""
            time.sleep(5 * (i + 1))
        except Exception:
            time.sleep(5 * (i + 1))
    return ""


def val(a, i, prof=0):
    if not isinstance(i, int) or i < 0 or i >= len(a) or prof > 3:
        return None
    v = a[i]
    if isinstance(v, list) and v and isinstance(v[0], str) and v[0] in ("Reactive", "ShallowReactive", "Ref", "ShallowRef"):
        return val(a, v[1], prof + 1)
    if isinstance(v, dict):
        return {k: val(a, x, prof + 1) for k, x in v.items()}
    return v


def handle(ig):
    ig = (ig or "").strip()
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]+)", ig)
    ig = m.group(1) if m else ig.lstrip("@")
    return ig if re.fullmatch(r"[A-Za-z0-9_.]{2,30}", ig) else ""


def ficha(url):
    html = bajar(url)
    m = re.search(r'id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None
    a = json.loads(m.group(1))
    for i, o in enumerate(a):
        if isinstance(o, dict) and "whatsapp" in o and "email" in o and "name" in o:
            c = val(a, i)
            ciudad = c.get("city")
            ciudad = (ciudad or {}).get("name", "") if isinstance(ciudad, dict) else (ciudad or "")
            nombre = (c.get("fantasy_name") or c.get("name") or "").strip()
            if not nombre or c.get("enabled") is False:
                return None
            direccion = " ".join(str(x) for x in [c.get("address"), c.get("address_number")] if x)
            return {
                "nombre": nombre.title() if nombre.isupper() else nombre, "localidad": ciudad, "direccion": direccion,
                "email": (c.get("email") or "").strip().lower(), "telefono": c.get("phone") or c.get("cellphone") or "",
                "whatsapp": c.get("whatsapp") or "", "web": c.get("website") or "", "instagram": handle(c.get("instagram")),
                "facebook": c.get("facebook") or "", "ficha": url,
            }
    return None


def main():
    idx = bajar(BASE + "/sitemap_index.xml")
    urls = []
    for loc in re.findall(r"<loc>([^<]+companies-\d+\.xml)</loc>", idx):
        urls += [u for u in re.findall(r"<loc>([^<]+)</loc>", bajar(loc)) if "/inmobiliaria/" in u]
        time.sleep(PAUSA)
    print("fichas:", len(urls))
    filas = []
    for n, u in enumerate(urls, 1):
        f = ficha(u)
        if f and "test" not in f["nombre"].lower():
            filas.append(f)
        if n % 200 == 0:
            print(n, "leídas,", len(filas), "válidas")
        time.sleep(PAUSA)
    filas.sort(key=lambda r: (r["localidad"], r["nombre"]))
    with open("inmobiliarias.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS)
        w.writeheader()
        w.writerows(filas)
    print("listo:", len(filas), "inmobiliarias,", sum(1 for r in filas if r["email"]), "con email,",
          sum(1 for r in filas if r["instagram"]), "con Instagram")


if __name__ == "__main__":
    main()

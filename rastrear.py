"""Busca vacantes y genera ofertas.json. Lo ejecuta GitHub cada pocas horas."""
import html, json, re, sys, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent

# ---------- Lo que puedes ajustar ----------
ROLES = {
    "Agil": r"scrum master|delivery (manager|lead)|agile (coach|delivery|lead|project manager|program manager)|iteration manager|release train engineer|product owner|technical program manager",
    "Datos": r"data analyst|analista de datos|analytics engineer|(business intelligence|bi|product|analytics) analyst",
}
# Mínimos (solo si la oferta publica salario): 3.000 USD al mes, o más de 18 USD si paga por hora
MIN_USD = 3000 * 12
MIN_HORA_USD = 18
USD_POR = {"USD": 1, "EUR": 1.0695, "CAD": 1 / 1.4344}   # tasas de diciembre de 2026
# Referencias anuales para visa (2026; verifícalas). Italia no tiene referencia cargada
VISA_ESPANA_EUR = 41356
VISA_FRANCIA_EUR = 59373           # Tarjeta Azul UE
HORA_CANADA_CAD = {                # umbral "high-wage" por provincia
    "ontario": 36.92, "toronto": 36.92, "ottawa": 36.92,
    "british columbia": 38.40, "vancouver": 38.40,
    "alberta": 37.50, "calgary": 37.50, "edmonton": 37.50,
    "quebec": 36.00, "montreal": 36.00,
}
HORA_CANADA_DEFECTO = 38.40
MAX_DIAS = 7                       # solo ofertas publicadas en la última semana
# -------------------------------------------

PAISES = {
    "España": r"\b(spain|espana|madrid|barcelona|valencia|malaga|sevilla|seville|bilbao)\b",
    "Francia": r"\b(france|francia|paris|lyon|toulouse|nantes|lille|bordeaux|grenoble|marseille|montpellier|rennes|strasbourg|valbonne|sophia antipolis|velizy|aubervilliers)\b",
    "Canadá": r"\b(canada|toronto|vancouver|montreal|ottawa|calgary|edmonton|ontario|quebec|british columbia|alberta)\b",
    "Italia": r"\b(italy|italia|milan|milano|rome|roma|turin|torino|bologna|florence|naples)\b",
}
ABIERTO = r"\b(worldwide|anywhere|global|globally|latam|latin america|latinoamerica|colombia|bogota|medellin|south america|americas)\b"
JUNIOR = r"\b(junior|jr|entry.level|trainee)\b"
# Producer (videojuegos): solo si la oferta habla de Scrum o Agile; la app exige además más de 85% de afinidad
PRODUCER = r"\bproducer\b"
NO_PRODUCER = r"\b(video|marketing|audio|music|art|cinematic|content|creative|social|capture)\b"
SIN_PATROCINIO = r"(no|not|unable to|cannot|can't)[^.]{0,40}(visa )?sponsor"
RESTRICCION = r"(must|need to|required to) (be )?(based|located|reside|live)|authori[sz]ed to work in"


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode()
    return t.lower()


def texto(h):
    return re.sub(r"<[^>]+>", " ", html.unescape(h or ""))


def pedir(url, extra=None):
    req = urllib.request.Request(url, headers={"User-Agent": "radar-empleo/1.0", **(extra or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def anual(minimo, moneda, intervalo, maximo=None):
    if not minimo or not moneda:
        return None
    i = norm(str(intervalo))
    factor = 2080 if "hour" in i else 12 if "month" in i else 1 if ("year" in i or "annu" in i) else None
    return {"min": minimo * factor, "max": (maximo or minimo) * factor, "moneda": moneda.upper(),
            "por_hora": factor == 2080} if factor else None


# Cada lector devuelve ofertas con el mismo formato
def greenhouse(c):
    for j in pedir(f"https://boards-api.greenhouse.io/v1/boards/{c}/jobs?content=true")["jobs"]:
        yield dict(titulo=j["title"], url=j["absolute_url"], lugares=[(j.get("location") or {}).get("name", "")],
                   remoto=False, fecha=j.get("first_published") or j.get("updated_at"),
                   desc=texto(j.get("content")), salario=None)


def lever(c):
    for j in pedir(f"https://api.lever.co/v0/postings/{c}?mode=json"):
        cat, s = j.get("categories") or {}, j.get("salaryRange") or {}
        fecha = j.get("createdAt")
        yield dict(titulo=j["text"], url=j["hostedUrl"],
                   lugares=cat.get("allLocations") or [cat.get("location", "")],
                   remoto=j.get("workplaceType") == "remote",
                   fecha=datetime.fromtimestamp(fecha / 1000, timezone.utc).isoformat() if fecha else None,
                   desc=j.get("descriptionPlain", ""),
                   salario=anual(s.get("min"), s.get("currency"), s.get("interval"), s.get("max")))


def ashby(c):
    for j in pedir(f"https://api.ashbyhq.com/posting-api/job-board/{c}?includeCompensation=true")["jobs"]:
        if j.get("isListed") is False:
            continue
        salario = None
        for s in (j.get("compensation") or {}).get("summaryComponents") or []:
            if s.get("compensationType") == "Salary":
                salario = anual(s.get("minValue"), s.get("currencyCode"), s.get("interval"), s.get("maxValue"))
        lugares = [j.get("location", "")] + [x.get("location", "") for x in j.get("secondaryLocations") or []]
        yield dict(titulo=j["title"], url=j["jobUrl"], lugares=lugares, remoto=bool(j.get("isRemote")) and j.get("workplaceType") not in ("Hybrid", "OnSite"),
                   fecha=j.get("publishedAt"), desc=j.get("descriptionPlain", ""), salario=salario)


def smartrecruiters(c):
    inicio = 0
    while True:
        d = pedir(f"https://api.smartrecruiters.com/v1/companies/{c}/postings?limit=100&offset={inicio}")
        for j in d["content"]:
            u = j.get("location") or {}
            pais = {"es": "Spain", "fr": "France", "ca": "Canada", "it": "Italy", "co": "Colombia"}.get(u.get("country"), u.get("country", ""))
            yield dict(titulo=j["name"], url=f"https://jobs.smartrecruiters.com/{c}/{j['id']}",
                       lugares=[f"{u.get('city', '')}, {pais}"], remoto=bool(u.get("remote")),
                       fecha=j.get("releasedDate"), desc="", salario=None, detalle=j.get("ref"))
        inicio += 100
        if inicio >= d.get("totalFound", 0):
            return


LECTORES = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby, "smartrecruiters": smartrecruiters}


def tarifa_en_texto(t, lugares):
    """Lee tarifas como '$25 - $30 USD per hour' cuando la oferta no trae el salario aparte."""
    m = re.search(r"\$ ?(\d+(?:\.\d+)?)(?: ?(usd|cad))?(?: ?(?:-|–|—|to) ?\$? ?(\d+(?:\.\d+)?))?(?: ?(usd|cad))? ?(?:/ ?|per |an )(?:hour|hr)\b", norm_tarifa(t))
    if not m:
        return None
    moneda = m[2] or m[4] or ("cad" if re.search(PAISES["Canadá"], norm(" ".join(lugares))) else "usd")
    return anual(float(m[1]), moneda, "hour", float(m[3]) if m[3] else None)


def norm_tarifa(t):
    return (t or "").replace("–", "-").replace("—", "-").replace("\xa0", " ").lower()


def nivel_salario(s):
    """'cumple', 'parcial' (solo la parte alta del rango), 'bajo' o None si no se puede saber."""
    if not s or s["moneda"] not in USD_POR:
        return None
    cambio = USD_POR[s["moneda"]]
    bajo, alto = s["min"] * cambio, s.get("max", s["min"]) * cambio
    if s.get("por_hora"):  # la tarifa debe ser SUPERIOR a 18 USD
        cumple = lambda v: v / 2080 > MIN_HORA_USD + 0.001
    else:
        cumple = lambda v: v >= MIN_USD
    return "cumple" if cumple(bajo) else "parcial" if cumple(alto) else "bajo"


def clasificar(o):
    """Devuelve (grupo, motivo) o None si no te sirve. grupo: 'ok' o 'verificar'."""
    resultados = []
    desc = norm(o["desc"])
    s = o["salario"] or tarifa_en_texto(o["desc"], o["lugares"])
    nivel = nivel_salario(s)
    if nivel == "bajo":
        return None
    for lugar in o["lugares"]:
        l = norm(lugar)
        hibrido = "hybrid" in l or "hibrido" in l
        if not hibrido and (o["remoto"] or "remote" in l or "remoto" in l):
            resto = re.sub(r"\b(fully|100%|remote|remoto|work from home)\b|[^a-z ]", " ", l).strip()
            if re.search(ABIERTO, l) and "north america" not in l:
                if re.search(RESTRICCION, desc):
                    resultados.append(("verificar", "Remoto: el texto menciona requisitos de ubicación"))
                elif nivel == "parcial":
                    resultados.append(("verificar", "Remoto: el rango empieza bajo tu mínimo"))
                else:
                    resultados.append(("ok", "Remoto abierto a tu región"))
            elif not resto:
                resultados.append(("verificar", "Remoto sin país indicado"))
            continue
        if re.search(ABIERTO, l) and not re.search(r"colombia|bogota|medellin", l):
            resultados.append(("verificar", "Ubicación amplia; confirma si es remoto"))
            continue
        for pais, patron in PAISES.items():
            if not re.search(patron, l) or re.search(SIN_PATROCINIO, desc):
                continue
            visa = None
            if pais == "Canadá":
                hora = next((v for k, v in HORA_CANADA_CAD.items() if k in l), HORA_CANADA_DEFECTO)
                visa = ("CAD", hora * 2080)
            elif pais in ("España", "Francia"):
                visa = ("EUR", VISA_ESPANA_EUR if pais == "España" else VISA_FRANCIA_EUR)
            if nivel is None:
                resultados.append(("verificar", f"{pais}: confirma salario y visa"))
            elif nivel == "parcial":
                resultados.append(("verificar", f"{pais}: el rango empieza bajo tu mínimo"))
            elif visa and s["min"] * USD_POR[s["moneda"]] < visa[1] * USD_POR[visa[0]]:
                resultados.append(("verificar", f"{pais}: supera tu mínimo, pero puede no alcanzar para la visa"))
            else:
                resultados.append(("ok", f"{pais}: salario sobre tu mínimo; confirma la visa"))
    if not resultados:
        return None
    grupo, motivo = min(resultados, key=lambda r: r[0] != "ok")
    # Un cargo junior solo entra en "Para aplicar" si publica un salario que cumple el mínimo
    if nivel is None and re.search(JUNIOR, norm(o.get("titulo", ""))):
        return "verificar", "Junior sin salario publicado: confirma que cumple tu mínimo. " + motivo
    return grupo, motivo


def dias(fecha):
    """Días desde la publicación, o None si no hay una fecha legible."""
    try:
        f = datetime.fromisoformat(fecha.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    if not f.tzinfo:
        f = f.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - f).total_seconds() / 86400


def reciente(o):
    d = dias(o.get("fecha"))
    return d is not None and d <= MAX_DIAS


def rol_de(titulo):
    return next((r for r, p in ROLES.items() if re.search(rf"\b({p})\b", norm(titulo))), None)


# Palabras clave ATS: nombre visible -> formas en que puede aparecer
CLAVES = {
    "Scrum": "scrum", "Kanban": "kanban", "Agile": "agile|agil", "SAFe": "scaled agile|safe agilist|safe (framework|certification)",
    "Scrum Master": "scrum master", "Agile coaching": "agile coach(ing)?|coach(ing)? teams", "Jira": "jira", "Confluence": "confluence",
    "Sprint planning": "sprint planning", "Retrospectives": "retrospectives?", "Backlog": "backlog", "Roadmap": "roadmaps?",
    "Stakeholder management": "stakeholders?", "Risk management": "risk (management|mitigation)|risks", "Budget": "budgets?|budgeting",
    "Continuous improvement": "continuous improvement|kaizen", "Servant leadership": "servant leader(ship)?",
    "Facilitation": "facilitat(e|ed|ion|ing)", "Impediments": "impediments?|blockers?", "Metrics": "velocity|metrics|kpis?|burndown",
    "DevOps": "devops", "CI/CD": "ci ?/ ?cd|continuous (integration|delivery)", "PSM": "psm( i|1)?|professional scrum master",
    "CSM": "csm|certified scrum ?master", "PMP": "pmp", "Product ownership": "product owner(ship)?",
    "SQL": "sql", "Python": "python", "Excel": "excel", "Power BI": "power ?bi", "Tableau": "tableau", "Statistics": "statistics|statistical",
    "English": "english", "Spanish": "spanish", "French": "french", "Fintech": "fintech", "Regulated industries": "regulated|compliance",
}


def claves_de(t):
    t = norm(t)
    return [k for k, p in CLAVES.items() if re.search(rf"\b({p})\b", t)]


def config():
    t = (BASE / "config.js").read_text(encoding="utf-8")
    g = lambda n: (re.search(n + r':\s*"([^"]*)"', t) or [None, ""])[1]
    return g("url").rstrip("/"), g("key")


def empresas():
    lista = json.loads((BASE / "empresas.json").read_text(encoding="utf-8"))
    url, key = config()
    if url and key:  # empresas agregadas desde la app
        try:
            for f in pedir(f"{url}/rest/v1/empresas?select=ats,id", {"apikey": key}):
                e = {"ats": f["ats"], "id": f["id"]}
                if e["ats"] in LECTORES and re.fullmatch(r"[A-Za-z0-9_.-]+", e["id"]) and e not in lista:
                    lista.append(e)
        except Exception as ex:
            print("No se pudo leer Supabase:", ex)
    return lista


def una(e):
    try:
        return e, list(LECTORES[e["ats"]](e["id"])), None
    except Exception as ex:
        return e, [], f"{e['id']} ({e['ats']}): {ex}"


def rastrear(anteriores):
    lista = empresas()
    with ThreadPoolExecutor(5) as pool:
        res = list(pool.map(una, lista))
    for e, ofertas, err in res:
        print("Leída", e["id"], len(ofertas), err or "")
    ahora = datetime.now(timezone.utc).isoformat()
    previas = {o["url"]: o for o in anteriores}
    nuevas = {}
    for e, ofertas, err in res:
        if err:  # si una fuente falla, se conservan sus ofertas anteriores
            nuevas.update({u: o for u, o in previas.items() if o["empresa"] == e["id"] and reciente(o)})
        for o in ofertas:
            rol, titulo = rol_de(o["titulo"]), norm(o["titulo"])
            productor = not rol and bool(re.search(PRODUCER, titulo)) and not re.search(NO_PRODUCER, titulo)
            if productor:
                rol = "Agil"
            if not rol or not o["url"].startswith("https://"):
                continue
            if o.get("detalle"):
                try:
                    partes = pedir(o["detalle"])["jobAd"]["sections"]
                    o["desc"] = texto(" ".join(s.get("text", "") for s in partes.values() if isinstance(s, dict)))
                except Exception as ex:
                    print("Sin descripción:", o["url"], ex)
            if productor and not re.search(r"\b(scrum|agile)\b", norm(o["desc"])):
                continue
            fit = clasificar(o)
            # Registro para revisar los filtros: cada cargo de tu perfil, su antigüedad y si pasa
            d = dias(o["fecha"])
            motivo = "pasa" if fit else "salario bajo" if nivel_salario(o["salario"] or tarifa_en_texto(o["desc"], o["lugares"])) == "bajo" else "ubicacion"
            print("CARGO |", "sin fecha" if d is None else f"{d:.0f}d", "|", motivo, "|", e["id"], "|", o["titulo"], "|", " · ".join(x for x in o["lugares"] if x))
            if not fit or not reciente(o):
                continue
            nuevas[o["url"]] = dict(
                url=o["url"], titulo=o["titulo"], empresa=e["id"], rol=rol, grupo=fit[0], motivo=fit[1],
                lugar=" · ".join(x for x in o["lugares"] if x), fecha=o["fecha"], claves=claves_de(o["desc"]),
                vista=previas.get(o["url"], {}).get("vista", ahora), productor=productor)
    return {"actualizado": ahora, "empresas": [e["id"] for e in lista], "errores": [r[2] for r in res if r[2]],
            "patrones": CLAVES, "ofertas": list(nuevas.values())}


if __name__ == "__main__":
    salida = Path(sys.argv[1] if len(sys.argv) > 1 else "public/ofertas.json")
    anterior = []
    if len(sys.argv) > 2 and sys.argv[2]:  # dirección de la versión ya publicada
        try:
            anterior = pedir(sys.argv[2].rstrip("/") + "/ofertas.json")["ofertas"]
        except Exception as ex:
            print("Sin historial previo:", ex)
    datos = rastrear(anterior)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    print(len(datos["ofertas"]), "ofertas;", "errores:", datos["errores"])
    for o in datos["ofertas"]:
        print("-", o["empresa"], "|", o["titulo"], "|", o["lugar"], "|", o["grupo"], "|", o["motivo"], "| CLAVES=" + ",".join(o["claves"]) if o.get("productor") else "")

"""Comprueba qué empresas de candidatas.txt tienen un portal que rastrear.py sabe leer."""
import json, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import rastrear as R

actuales = {e["id"].lower() for e in json.loads((R.BASE / "empresas.json").read_text(encoding="utf-8"))}


def formas(nombre):
    p = re.sub(r"[^a-z0-9 ]", " ", R.norm(nombre)).split()
    return list(dict.fromkeys(["".join(p), "-".join(p), nombre.replace(" ", "")]))


def primera(ats, s):
    if ats == "smartrecruiters":  # solo la primera página para saber si existe
        d = R.pedir(f"https://api.smartrecruiters.com/v1/companies/{s}/postings?limit=100")
        return [dict(titulo=j["name"], lugares=[f"{j['location'].get('city')}, {j['location'].get('country')}"]) for j in d["content"]]
    return list(R.LECTORES[ats](s))


def probar(nombre):
    for s in formas(nombre):
        if s.lower() in actuales or not re.fullmatch(r"[A-Za-z0-9_.-]+", s):
            continue
        for ats in ("greenhouse", "ashby", "lever", "smartrecruiters"):
            try:
                o = primera(ats, s)
            except Exception:
                continue
            if o:
                ej = "; ".join(f"{x['titulo'][:40]} @ {x['lugares'][0][:30]}" for x in o[:3])
                return f'SI | {nombre} | {ats} | {s} | {len(o)} | {ej}'
    return f"NO | {nombre}"


nombres = [n.strip() for n in (R.BASE / "candidatas.txt").read_text(encoding="utf-8").splitlines() if n.strip()]
with ThreadPoolExecutor(6) as pool:
    for r in pool.map(probar, nombres):
        print(r)

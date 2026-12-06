#!/usr/bin/env python3
"""Espelho dos dados abertos da CVM (DFP/ITR/FCA), fatiado por companhia.

Para cada CNPJ grava cia/<cnpj só dígitos>/{dfp,itr}_cia_aberta_AAAA.zip com o MESMO layout dos zips
oficiais (mesmos nomes de CSV, cabeçalho, ';', latin-1), contendo só as linhas daquela companhia e só as
demonstrações usadas pelo pf-modelo (BPA, BPP, DRE, DFC_MD, DFC_MI, DVA; con e ind) + composição do capital. Na raiz:
fca_cia_aberta_AAAA.zip (só o CSV de valores mobiliários, p/ achar o CNPJ pelo ticker) e index.json.
Zips determinísticos (data fixa): conteúdo igual -> blob igual no git.

Uso: python3 build_mirror.py --out dados --anos 2016-2026 [--cache ~/.cache/pf-cvm]
"""
import argparse, csv, io, json, os, re, sys, urllib.request, zipfile
from collections import defaultdict
from datetime import date, datetime, timezone

BASE = "https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC"
STMTS = ["BPA", "BPP", "DRE", "DFC_MD", "DFC_MI", "DVA"]
EPOCH = (1980, 1, 1, 0, 0, 0)
csv.field_size_limit(10**8)


def fetch(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=600) as r, open(dest + ".part", "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    os.replace(dest + ".part", dest)
    return dest


def write_zip(path, members):
    """members: {nome_csv: bytes}. Zip determinístico."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(members):
            zi = zipfile.ZipInfo(name, EPOCH)
            zi.compress_type, zi.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(zi, members[name])


def split_year(src, kind, year, out):
    """Fatia um zip anual da CVM por CNPJ. Devolve o conjunto de CNPJs (só dígitos) encontrados."""
    per = defaultdict(dict)                      # cnpj -> {member: [linhas bytes]}
    zf = zipfile.ZipFile(src)
    names = set(zf.namelist())
    members = [f"{kind}_cia_aberta_{st}_{cons}_{year}.csv" for st in STMTS for cons in ("con", "ind")]
    members.append(f"{kind}_cia_aberta_composicao_capital_{year}.csv")     # nº de ações (ON/PN/tesouraria)
    for m in members:
        if m not in names:
            continue
        with zf.open(m) as fh:
            header = fh.readline()
            cols = header.decode("latin-1").rstrip("\r\n").split(";")
            ic = cols.index("CNPJ_CIA")
            for line in fh:
                cnpj = line.split(b";", ic + 1)[ic].decode("latin-1")
                per[re.sub(r"\D", "", cnpj)].setdefault(m, [header]).append(line)
    for cnpj, members in per.items():
        write_zip(os.path.join(out, "cia", cnpj, f"{kind}_cia_aberta_{year}.zip"),
                  {k: b"".join(v) for k, v in members.items()})
    return set(per)


def fca(year, cache, out):
    src = fetch(f"{BASE}/FCA/DADOS/fca_cia_aberta_{year}.zip", os.path.join(cache, f"fca_cia_aberta_{year}.zip"))
    if not src:
        return None
    m = f"fca_cia_aberta_valor_mobiliario_{year}.csv"
    data = zipfile.ZipFile(src).read(m)
    write_zip(os.path.join(out, f"fca_cia_aberta_{year}.zip"), {m: data})
    return csv.DictReader(io.StringIO(data.decode("latin-1")), delimiter=";")


def main():
    ap = argparse.ArgumentParser()
    y = date.today().year
    ap.add_argument("--out", default="dados")
    ap.add_argument("--anos", default=f"2016-{y}")
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/pf-cvm"))
    a = ap.parse_args()
    y0, y1 = (int(x) for x in a.anos.split("-"))
    anos = defaultdict(set)
    for year in range(y0, y1 + 1):
        for kind in ("dfp", "itr"):
            src = fetch(f"{BASE}/{kind.upper()}/DADOS/{kind}_cia_aberta_{year}.zip",
                        os.path.join(a.cache, f"{kind}_cia_aberta_{year}.zip"))
            if not src:
                print(f"-- {kind} {year}: não publicado")
                continue
            got = split_year(src, kind, year, a.out)
            for c in got:
                anos[c].add(year)
            print(f"ok {kind} {year}: {len(got)} companhias", flush=True)
    index = {}
    for year in (y1, y1 - 1):                    # FCA do ano corrente e anterior (virada de ano)
        rows = fca(year, a.cache, a.out)
        for r in rows or []:
            c = re.sub(r"\D", "", r["CNPJ_Companhia"])
            e = index.setdefault(c, {"nome": r["Nome_Empresarial"], "tickers": []})
            t = (r.get("Codigo_Negociacao") or "").strip().upper()
            if t and t not in e["tickers"]:
                e["tickers"].append(t)
    for c, ys in anos.items():
        index.setdefault(c, {"nome": "", "tickers": []})["anos"] = f"{min(ys)}-{max(ys)}"
    meta = {"fonte": "CVM - Portal de Dados Abertos (dados.cvm.gov.br)", "atualizado": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "anos": f"{y0}-{y1}", "demonstracoes": STMTS + ["composicao_capital"]}
    with open(os.path.join(a.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "companhias": dict(sorted(index.items()))}, f, ensure_ascii=False, indent=0)
    print(f"index.json: {len(index)} companhias")


if __name__ == "__main__":
    sys.exit(main())

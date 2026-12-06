#!/usr/bin/env python3
"""Barra a publicação se o espelho vier incompleto (CVM fora do ar, layout mudou etc.)."""
import json, os, sys, zipfile
from datetime import date

d = sys.argv[1]
idx = json.load(open(os.path.join(d, "index.json"), encoding="utf-8"))["companhias"]
y = date.today().year
erros = []
if len(idx) < 500:
    erros.append(f"só {len(idx)} companhias no index")
if not any(os.path.exists(os.path.join(d, f"fca_cia_aberta_{a}.zip")) for a in (y, y - 1)):
    erros.append("FCA ausente")
for cnpj, ticker in (("60840055000131", "FLRY3"), ("33000167000101", "PETR4"), ("33592510000154", "VALE3")):
    pasta = os.path.join(d, "cia", cnpj)
    if ticker not in idx.get(cnpj, {}).get("tickers", []):
        erros.append(f"{ticker} fora do index")
    zips = sorted(os.listdir(pasta)) if os.path.isdir(pasta) else []
    if len([z for z in zips if z.startswith("dfp")]) < 5:
        erros.append(f"{ticker}: poucos DFP ({len(zips)} zips)")
    for z in zips:
        zipfile.ZipFile(os.path.join(pasta, z)).testzip()
# Macro e SEC são opcionais (o workflow reaproveita a última versão boa), mas se existirem têm de estar íntegros
mp = os.path.join(d, "macro.json")
if os.path.exists(mp):
    m = json.load(open(mp, encoding="utf-8"))
    for k in ("ipca", "selic", "pib", "brlusd", "igpm", "tjlp"):
        if len(m["series"].get(k, {})) < 10:
            erros.append(f"macro: série {k} incompleta")
sp = os.path.join(d, "sec_index.json")
if os.path.exists(sp):
    import gzip
    si = json.load(open(sp, encoding="utf-8"))["tickers"]
    if len(si) < 3000:
        erros.append(f"SEC: só {len(si)} tickers")
    for t in ("AAPL", "GOOG", "MELI"):
        if t not in si:
            erros.append(f"SEC: {t} ausente")
        else:
            f = json.loads(gzip.open(os.path.join(d, "sec", si[t][0] + ".json.gz")).read())
            if "us-gaap:Assets" not in f["fatos"]:
                erros.append(f"SEC: {t} sem balanço")
if erros:
    sys.exit("ESPELHO REPROVADO: " + "; ".join(erros))
print(f"ok: {len(idx)} companhias")

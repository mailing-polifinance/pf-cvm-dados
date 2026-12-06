#!/usr/bin/env python3
"""Macro automática para o pf-modelo: realizado do Banco Central (SGS) + projeções do Boletim Focus (mediana)
+ EUA pelo FRED. Grava macro.json no mesmo formato de pf-modelo/assets/macro_sirius.json.

Séries (frações, ex.: 0.045 = 4,5%):
  ipca, igpm   variação no ano (realizado: SGS 433/189 mensais compostos; projeção: Focus)
  selic        meta Selic no fim do ano (SGS 432; Focus "Selic")
  pib          crescimento real (SGS 7326; Focus "PIB Total")
  brlusd       R$/US$ média de dezembro (SGS 3698; Focus "Câmbio", fim de ano)
  tjlp         TJLP no fim do ano (SGS 256; projeção = último valor)
  fed_funds    Fed Funds efetivo em dezembro (FRED FEDFUNDS; projeção = arquivo da casa ou último valor)
  us_cpi       CPI EUA dez/dez (FRED CPIAUCSL; projeção = arquivo da casa ou 2,5%)
Uso: python3 build_macro.py --out dados/macro.json [--casa macro_sirius.json] [--ate 2032]
"""
import argparse, csv, io, json, sys, urllib.parse, urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone

SGS = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{}/dados?formato=json&dataInicial=01/01/{}&dataFinal=31/12/{}"
FOCUS = "https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/ExpectativasMercadoAnuais"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
UA = {"User-Agent": "pf-cvm-dados macro (github.com/mailing-polifinance/pf-cvm-dados)"}


def http(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read().decode("utf-8")


def sgs(code, y0, y1):
    """[(date, valor)] em blocos de 10 anos (limite da API para séries diárias)."""
    out = []
    for a in range(y0, y1 + 1, 10):
        for r in json.loads(http(SGS.format(code, a, min(a + 9, y1)))):
            d, m, y = r["data"].split("/")
            out.append((date(int(y), int(m), int(d)), float(r["valor"])))
    return sorted(set(out))


def annual_compound(rows):                 # variação mensal % → ano (só anos completos ou o corrente parcial)
    acc, meses = defaultdict(lambda: 1.0), defaultdict(int)
    for d, v in rows:
        acc[d.year] *= 1 + v / 100
        meses[d.year] += 1
    return {y: acc[y] - 1 for y in acc if meses[y] == 12}


def year_end(rows, scale=100, month=None):
    out = {}
    for d, v in rows:
        if month is None or d.month == month:
            out[d.year] = v / scale              # sobrescreve: fica o último do ano
    return out


def focus(indicador):
    q = {"$filter": f"Indicador eq '{indicador}' and baseCalculo eq 0", "$orderby": "Data desc", "$top": "60",
         "$format": "json", "$select": "Data,DataReferencia,Mediana"}
    rows = json.loads(http(FOCUS + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)))["value"]
    if not rows:
        return {}, None
    last = max(r["Data"] for r in rows)
    return {int(r["DataReferencia"]): float(r["Mediana"]) for r in rows if r["Data"] == last}, last


def fred(series):
    rows = list(csv.reader(io.StringIO(http(FRED.format(series)))))[1:]
    return [(datetime.strptime(d, "%Y-%m-%d").date(), float(v)) for d, v in rows if v not in ("", ".")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="macro.json")
    ap.add_argument("--casa", help="macro da casa (fallback para EUA e anos sem Focus)")
    ap.add_argument("--ate", type=int, default=date.today().year + 6)
    a = ap.parse_args()
    y0, hoje = 2015, date.today()
    casa = json.load(open(a.casa, encoding="utf-8"))["series"] if a.casa else {}
    real = {
        "ipca": annual_compound(sgs(433, y0, hoje.year)),
        "igpm": annual_compound(sgs(189, y0, hoje.year)),
        "selic": year_end(sgs(432, y0, hoje.year)),
        "pib": year_end(sgs(7326, y0, hoje.year)),
        "brlusd": year_end(sgs(3698, y0, hoje.year), scale=1, month=12),
        "tjlp": year_end(sgs(256, y0, hoje.year)),
    }
    proj, data_focus = {}, None
    for k, ind, esc in (("ipca", "IPCA", 100), ("igpm", "IGP-M", 100), ("selic", "Selic", 100),
                        ("pib", "PIB Total", 100), ("brlusd", "Câmbio", 1)):
        f, data_focus = focus(ind)
        proj[k] = {y: v / esc for y, v in f.items()}
    us_fonte = "FRED"
    try:
        real["fed_funds"] = year_end(fred("FEDFUNDS"), month=12)
        cpi = {d.year: v for d, v in fred("CPIAUCSL") if d.month == 12}
        real["us_cpi"] = {y: cpi[y] / cpi[y - 1] - 1 for y in cpi if y - 1 in cpi}
    except Exception as e:                       # FRED fora: usa a casa
        us_fonte = f"casa (FRED indisponível: {e.__class__.__name__})"
        real["fed_funds"], real["us_cpi"] = {}, {}
    # primeiro ano projetado = primeiro ano sem realizado completo de IPCA
    p0 = max(real["ipca"]) + 1
    series = {}
    for k in ("ipca", "igpm", "brlusd", "selic", "tjlp", "pib", "fed_funds", "us_cpi"):
        s, last = {}, None
        for y in range(y0, a.ate + 1):
            v = None
            if y < p0 or k in ("selic", "tjlp", "brlusd", "fed_funds"):
                v = real[k].get(y) if y < p0 or y < hoje.year else None
            if v is None and y >= p0:
                v = proj.get(k, {}).get(y)
            if v is None and y <= hoje.year and real[k]:          # ano corrente sem Focus (TJLP, EUA): valor vigente
                v = real[k].get(y)
            if v is None:                                          # EUA/TJLP projetados ou fonte fora: casa
                v = casa.get(k, {}).get(str(y))
            if v is None:
                v = last
            if v is not None:
                s[str(y)] = round(v, 6)
                last = v
        series[k] = s
    out = {"fonte": f"Banco Central (SGS realizado + Focus mediana de {data_focus}); EUA: {us_fonte}",
           "versao": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "primeiro_ano_projetado": p0, "series": series}
    for k in ("ipca", "selic", "pib", "brlusd"):
        if not series[k] or str(p0) not in series[k]:
            sys.exit(f"macro incompleta: {k}")
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"macro.json: 1º ano projetado {p0}; Focus {data_focus}; " +
          ", ".join(f"{k} {series[k].get(str(p0))}" for k in ("ipca", "selic", "pib", "brlusd")))


if __name__ == "__main__":
    sys.exit(main())

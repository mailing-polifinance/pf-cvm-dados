#!/usr/bin/env python3
"""Espelho da SEC (EDGAR XBRL companyfacts) para empresas fora da CVM (EUA, BDRs).

Baixa o arquivo consolidado companyfacts.zip (1 download por semana, conforme as regras de acesso da SEC)
e grava, para cada empresa listada em bolsa americana, só os conceitos usados pelo pf-modelo:
  sec/<CIK 10 dígitos>.json.gz   {"cik","nome","fatos":{"us-gaap:Revenues":{"USD":[[ini,fim,valor,fp,form,arquivado],...]}}}
  sec_index.json                 {"meta":{...},"tickers":{"GOOG":["0001652044","Alphabet Inc.","Nasdaq"],...}}
A SEC exige identificação com e-mail de contato: variável de ambiente SEC_CONTATO (ex.: "Org email@dominio").
Sem ela o script sai sem erro (o espelho CVM continua sendo publicado).

Uso: SEC_CONTATO="..." python3 build_sec.py --out dados --cache cache
"""
import argparse, gzip, io, json, os, sys, urllib.request, zipfile
from datetime import datetime, timezone

ZIP_URL = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
BOLSAS = {"NYSE", "Nasdaq", "CBOE"}
DESDE = "2014-01-01"
FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A", "20-F", "20-F/A", "40-F", "40-F/A", "6-K", "8-K", "10-KT"}

US = """Revenues RevenueFromContractWithCustomerExcludingAssessedTax RevenueFromContractWithCustomerIncludingAssessedTax
SalesRevenueNet SalesRevenueGoodsNet SalesRevenueServicesNet RevenuesNetOfInterestExpense
CostOfRevenue CostOfGoodsAndServicesSold CostOfGoodsSold CostOfServices CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization
GrossProfit SellingGeneralAndAdministrativeExpense SellingAndMarketingExpense MarketingAndAdvertisingExpense
GeneralAndAdministrativeExpense ResearchAndDevelopmentExpense OtherCostAndExpenseOperating RestructuringCharges
GoodwillImpairmentLoss AssetImpairmentCharges OperatingExpenses CostsAndExpenses OperatingIncomeLoss
IncomeLossFromEquityMethodInvestments InterestExpense InterestExpenseNonoperating InterestExpenseDebt
InvestmentIncomeInterest InvestmentIncomeInterestAndDividend InterestIncomeOther InterestAndOtherIncome
NonoperatingIncomeExpense OtherNonoperatingIncomeExpense
IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest
IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments
IncomeTaxExpenseBenefit IncomeLossFromContinuingOperations IncomeLossFromDiscontinuedOperationsNetOfTax
IncomeLossFromDiscontinuedOperationsNetOfTaxAttributableToReportingEntity ProfitLoss NetIncomeLoss
NetIncomeLossAttributableToNoncontrollingInterest
DepreciationDepletionAndAmortization DepreciationAndAmortization DepreciationAmortizationAndAccretionNet Depreciation
AmortizationOfIntangibleAssets ShareBasedCompensation AllocatedShareBasedCompensationExpense DeferredIncomeTaxExpenseBenefit
Assets AssetsCurrent CashAndCashEquivalentsAtCarryingValue Cash ShortTermInvestments MarketableSecuritiesCurrent
AvailableForSaleSecuritiesDebtSecuritiesCurrent AccountsReceivableNetCurrent ReceivablesNetCurrent InventoryNet
PropertyPlantAndEquipmentNet OperatingLeaseRightOfUseAsset Goodwill IntangibleAssetsNetExcludingGoodwill
LongTermInvestments MarketableSecuritiesNoncurrent EquityMethodInvestments
Liabilities LiabilitiesCurrent AccountsPayableCurrent AccountsPayableAndAccruedLiabilitiesCurrent
LongTermDebtCurrent DebtCurrent ShortTermBorrowings CommercialPaper LongTermDebtNoncurrent LongTermDebt
OperatingLeaseLiabilityCurrent OperatingLeaseLiabilityNoncurrent FinanceLeaseLiabilityCurrent FinanceLeaseLiabilityNoncurrent
StockholdersEquity StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest MinorityInterest
LiabilitiesAndStockholdersEquity CommitmentsAndContingencies
NetCashProvidedByUsedInOperatingActivities NetCashProvidedByUsedInOperatingActivitiesContinuingOperations
NetCashProvidedByUsedInInvestingActivities NetCashProvidedByUsedInInvestingActivitiesContinuingOperations
NetCashProvidedByUsedInFinancingActivities NetCashProvidedByUsedInFinancingActivitiesContinuingOperations
EffectOfExchangeRateOnCashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents EffectOfExchangeRateOnCashAndCashEquivalents
CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents CashAndCashEquivalentsPeriodIncreaseDecrease
CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalentsPeriodIncreaseDecreaseIncludingExchangeRateEffect
PaymentsToAcquirePropertyPlantAndEquipment PaymentsToAcquireProductiveAssets PaymentsToAcquireIntangibleAssets
PaymentsToDevelopSoftware PaymentsOfDividends PaymentsOfDividendsCommonStock PaymentsForRepurchaseOfCommonStock
InterestPaidNet InterestPaid FinanceLeasePrincipalPayments RepaymentsOfLongTermDebt ProceedsFromIssuanceOfLongTermDebt
WeightedAverageNumberOfDilutedSharesOutstanding WeightedAverageNumberOfSharesOutstandingBasic CommonStockSharesOutstanding
EarningsPerShareDiluted CommonStockDividendsPerShareDeclared""".split()

IFRS = """Revenue RevenueFromContractsWithCustomers CostOfSales GrossProfit SellingGeneralAndAdministrativeExpense
DistributionCosts AdministrativeExpense ResearchAndDevelopmentExpense OtherIncome OtherExpenseByNature
ProfitLossFromOperatingActivities ShareOfProfitLossOfAssociatesAndJointVenturesAccountedForUsingEquityMethod
FinanceIncome FinanceCosts ProfitLossBeforeTax IncomeTaxExpenseContinuingOperations ProfitLoss
ProfitLossAttributableToOwnersOfParent ProfitLossAttributableToNoncontrollingInterests
ProfitLossFromDiscontinuedOperations DepreciationAndAmortisationExpense DepreciationAmortisationAndImpairmentLossReversalOfImpairmentLossRecognisedInProfitOrLoss
AdjustmentsForDepreciationAndAmortisationExpense AdjustmentsForSharebasedPayments
Assets CurrentAssets CashAndCashEquivalents CurrentFinancialAssetsAtFairValueThroughProfitOrLoss OtherCurrentFinancialAssets
TradeAndOtherCurrentReceivables CurrentTradeReceivables Inventories PropertyPlantAndEquipment RightofuseAssets Goodwill
IntangibleAssetsOtherThanGoodwill InvestmentsAccountedForUsingEquityMethod Liabilities CurrentLiabilities
TradeAndOtherCurrentPayables CurrentBorrowings NoncurrentBorrowings CurrentPortionOfLongtermBorrowings LongtermBorrowings
CurrentLeaseLiabilities NoncurrentLeaseLiabilities LeaseLiabilities Equity EquityAttributableToOwnersOfParent
NoncontrollingInterests EquityAndLiabilities CashFlowsFromUsedInOperatingActivities CashFlowsFromUsedInInvestingActivities
CashFlowsFromUsedInFinancingActivities EffectOfExchangeRateChangesOnCashAndCashEquivalents
IncreaseDecreaseInCashAndCashEquivalents PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities
PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities DividendsPaidClassifiedAsFinancingActivities
InterestPaidClassifiedAsFinancingActivities InterestPaidClassifiedAsOperatingActivities
PaymentsOfLeaseLiabilitiesClassifiedAsFinancingActivities PaymentsToAcquireOrRedeemEntitysShares
WeightedAverageShares AdjustedWeightedAverageShares NumberOfSharesOutstanding""".split()

DEI = ["EntityCommonStockSharesOutstanding"]
WANT = {"us-gaap": set(US), "ifrs-full": set(IFRS), "dei": set(DEI)}


def get(url, dest, ua):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=1800) as r, open(dest + ".part", "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    os.replace(dest + ".part", dest)
    return dest


def compact(facts):
    """Filtra conceitos/unidades/datas e deduplica (ini, fim) ficando com o valor arquivado por último."""
    out, recente = {}, ""
    for tax, wanted in WANT.items():
        for name, body in (facts.get(tax) or {}).items():
            if name not in wanted:
                continue
            for unit, rows in body.get("units", {}).items():
                if not (unit in ("shares", "USD/shares") or (len(unit) == 3 and unit.isalpha() and unit.isupper())):
                    continue
                best = {}
                for r in rows:
                    end = r.get("end", "")
                    if end < DESDE or r.get("form") not in FORMS or "val" not in r:
                        continue
                    k = (r.get("start", ""), end)
                    if k not in best or r.get("filed", "") > best[k][5]:
                        best[k] = [k[0], end, r["val"], r.get("fp", ""), r.get("form", ""), r.get("filed", "")]
                    if tax != "dei" and end > recente:
                        recente = end
                if best:
                    out.setdefault(f"{tax}:{name}", {})[unit] = [best[k] for k in sorted(best)]
    return out, recente


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="dados")
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/pf-sec"))
    a = ap.parse_args()
    ua = os.environ.get("SEC_CONTATO", "").strip()
    if "@" not in ua:
        print("SEC_CONTATO não definido (a SEC exige e-mail de contato) — espelho SEC pulado.")
        return 0
    tick = json.load(open(get(TICKERS_URL, os.path.join(a.cache, "tickers.json"), ua), encoding="utf-8"))
    by_cik = {}
    for cik, nome, ticker, bolsa in tick["data"]:
        if bolsa in BOLSAS and ticker:
            by_cik.setdefault(int(cik), [nome, bolsa, []])[2].append(ticker.upper())
    src = get(ZIP_URL, os.path.join(a.cache, "companyfacts.zip"), ua)
    os.makedirs(os.path.join(a.out, "sec"), exist_ok=True)
    index, n, corte = {}, 0, f"{datetime.now().year - 3}-01-01"
    with zipfile.ZipFile(src) as z:
        for member in z.namelist():
            try:
                cik = int(member.replace("CIK", "").replace(".json", ""))
            except ValueError:
                continue
            if cik not in by_cik:
                continue
            d = json.loads(z.read(member))
            fatos, recente = compact(d.get("facts", {}))
            if recente < corte:                     # sem balanço recente: deslistada/fora de uso
                continue
            nome, bolsa, tickers = by_cik[cik]
            c10 = f"{cik:010d}"
            raw = json.dumps({"cik": c10, "nome": d.get("entityName") or nome, "fatos": fatos},
                             ensure_ascii=False, separators=(",", ":")).encode()
            with open(os.path.join(a.out, "sec", f"{c10}.json.gz"), "wb") as fh:
                with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, compresslevel=9) as g:   # determinístico
                    g.write(raw)
            for t in tickers:
                index[t] = [c10, nome, bolsa]
            n += 1
    meta = {"fonte": "SEC EDGAR XBRL companyfacts", "atualizado": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "empresas": n}
    with open(os.path.join(a.out, "sec_index.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "tickers": dict(sorted(index.items()))}, f, ensure_ascii=False, indent=0)
    print(f"SEC: {n} empresas, {len(index)} tickers")
    return 0


if __name__ == "__main__":
    sys.exit(main())

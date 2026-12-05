# pf-cvm-dados

Espelho público dos **dados abertos da CVM** (DFP, ITR e FCA de companhias abertas), fatiado por companhia, usado pela skill `pf-modelo` da Poli Finance quando `dados.cvm.gov.br` não está acessível (ex.: execução de código do claude.ai, que só libera alguns domínios como o GitHub).

- **Dados:** branch [`dados`](../../tree/dados) — um commit só, substituído toda semana.
- **Atualização:** GitHub Action [`espelho.yml`](.github/workflows/espelho.yml), segundas 06:17 (Brasília), ou manual em *Actions → Atualizar espelho CVM → Run workflow*.
- **Gerador:** [`tools/build_mirror.py`](tools/build_mirror.py) baixa os zips anuais da CVM (2016+), mantém só as demonstrações usadas (BPA, BPP, DRE, DFC, DVA) e grava, por CNPJ, zips com o mesmo layout dos oficiais. Zips determinísticos: o push semanal só envia o que mudou.
- **Conferência:** [`tools/check_mirror.py`](tools/check_mirror.py) reprova a publicação se faltar companhia, FCA ou histórico.

Uso a partir da skill (baixa só a companhia pedida, ~3 MB):
```bash
git clone --depth 1 --filter=blob:none --no-checkout --branch dados https://github.com/mailing-polifinance/pf-cvm-dados cvm
git -C cvm sparse-checkout set --no-cone /*.zip /index.json /cia/60840055000131/
git -C cvm checkout dados
```

**Fonte:** CVM — Portal de Dados Abertos (https://dados.cvm.gov.br). Dados públicos, redistribuídos sem alteração de conteúdo. Este repositório não contém código nem material da Poli Finance além dos scripts de espelhamento.

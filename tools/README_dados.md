# Espelho CVM (branch `dados`)

Gerado automaticamente por `.github/workflows/espelho.yml` (branch `main`). Não edite à mão: cada execução substitui esta branch.

- `cia/<CNPJ só dígitos>/{dfp,itr}_cia_aberta_AAAA.zip`: os zips oficiais da CVM filtrados para uma companhia (BPA, BPP, DRE, DFC_MD, DFC_MI, DVA; consolidado e individual) e a composição do capital (nº de ações).
- `fca_cia_aberta_AAAA.zip`: cadastro de valores mobiliários (ticker → CNPJ).
- `index.json`: CNPJ → nome, tickers, anos disponíveis; `meta.atualizado` = data da última atualização.

Fonte: CVM — Portal de Dados Abertos (https://dados.cvm.gov.br). Dados públicos, redistribuídos sem alteração de conteúdo.

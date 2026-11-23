# Auditoria das fichas e markdowns da biblioteca (23/11/2026)

Somente leitura sobre `~/lipedema/artigos.db`; nada na biblioteca foi alterado.

- `fichas_numeros_ausentes.{md,csv}`: 183 fichas com 3+ números de `principais_resultados` que não aparecem nem no markdown nem no texto do PDF (pdftotext). Ainda inclui contas derivadas e tabelas que só existem como imagem: é lista para revisão, não veredito.
- `markdowns_defeituosos.{md,csv}`: 53 markdowns (todos do Marker) com decimal perdido ou tabela quebrada por `<br>`. Re-extraídos pelo PyMuPDF, 52 saem limpos.

Os scripts geradores ficaram no histórico da sessão; o critério está descrito no cabeçalho de cada `.md`.

## Aplicado na biblioteca (23/11/2026)

- `tools/refaz_markdown_marker_numeros.py` (em `~/lipedema`): **50 markdowns refeitos pelo PyMuPDF**. Antes de cada troca o md5 do PDF foi conferido com a ficha. O markdown antigo foi para `<Tema>/markdown/_marker_numeros/`, com LEIA-ME, e a ficha recebeu `markdown_metodo: pymupdf` e o registro em `verificacoes`.
- `markdowns_para_revisar.md`: o que a ferramenta não trocou.
  - **Recusados** (texto do PyMuPDF curto demais, PDF com o mesmo defeito, extração parcial, ou PDF de outro documento: `amato_2025_cancer-nhanes` e `amato_2020_quasil-validation`).
  - **Possível tabela descartada (42):** são só lista. O sinal também pega rótulo de eixo de figura (Burton 2018) e ± perdido (Fries 2005; o mesmo defeito existe no PyMuPDF, e só o pdftotext preserva o glifo).

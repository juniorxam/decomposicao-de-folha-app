# Sistema de Tratamento de Dados — Ergon

Aplicação Streamlit para consolidar, analisar e exportar relatórios de folha de pagamento e cadastro de ativos.

## Requisitos

Python 3.10 ou superior. Dependências listadas em requirements.txt.

## Execução

No Windows, execute executar app.bat. Instalação manual:

~~~bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
~~~

## Importação e privacidade

Envie um arquivo Ergon de folha (FOLHA) ou cadastro de ativos e a planilha de apoio de setores. O tipo é reconhecido pelas colunas. Arquivos carregados e dados processados ficam na sessão do aplicativo e não fazem parte deste repositório.

data/cargos.json contém somente nomes de cargos e a classificação institucional por tipo de bata. Dados de folha, cadastro de pessoas, identificadores funcionais e confirmações locais de vacância não são distribuídos.

## Relatórios

O painel distingue folha de pagamento e cadastro de ativos. Inclui filtros globais para competência, vacâncias e tipo de bata, análises de cargo e relatórios de hospitais e superintendências. Relatórios podem ser exportados em Excel ou PDF.

A folha mantém valores a empenhar, encargos patronais e valores totais. O cadastro de ativos calcula idade, faixas salariais e limites quando os campos necessários estão presentes.

## Estrutura

- app.py e ui/: interface Streamlit.
- services/: processamento, classificação de cargos e geração de relatórios.
- utils/: importação, validação e formatação.
- data/cargos.json: classificação institucional dos cargos.

Atualize a classificação em data/cargos.json, usando Bata branca ou Bata cinza.

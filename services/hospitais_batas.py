"""Números funcionais distintos e custos por unidade, sem divulgar os identificadores."""
import pandas as pd

from services.cargos import BATA

NOTA = ("Cada número funcional distinto (NUMFUNC + NUMVINC) conta uma vez no total, "
        "mesmo quando o CPF é igual. Todos os lançamentos compõem o custo.")
GRUPOS = {"BRANCA": "Bata branca", "CINZA": "Bata cinza", "PENDENTE": "Sem classificação", "GERAL": "Total"}


def por_bata(df: pd.DataFrame, custo: str) -> pd.DataFrame | None:
    if not {"LOCAL", "SETOR_AJUSTADO", custo}.issubset(df):
        return None
    h = df.loc[df["LOCAL"].eq("HOSPITAL")].copy()
    if h.empty:
        return None
    h["HOSPITAL"] = h["SETOR_AJUSTADO"].astype("string").str.strip().replace("", pd.NA).fillna("Unidade não informada")
    def identificador(campo: str) -> pd.Series:
        return h[campo].astype("string").str.strip().replace("", pd.NA)

    if {"NUMFUNC", "NUMVINC"}.issubset(h):
        funcional = identificador("NUMFUNC") + "-" + identificador("NUMVINC")
    elif "NUMERO FUNCIONAL" in h:
        funcional = identificador("NUMERO FUNCIONAL")
    elif "NUMFUNC" in h:
        funcional = identificador("NUMFUNC")
    else:
        funcional = pd.Series(pd.NA, index=h.index, dtype="string")
    h["_funcional"] = funcional
    h["_valor"] = h[custo].fillna(0).mul(1_000_000).round().astype("int64")
    tipos = h[BATA] if BATA in h else pd.Series("", index=h.index)
    h["_bata"] = tipos.map({"Bata branca": "BRANCA", "Bata cinza": "CINZA"}).fillna("PENDENTE")
    linhas = []
    def adicionar(nome, grupo):
        linha = {"HOSPITAL": nome}
        for chave in GRUPOS:
            if chave == "PENDENTE" and not pendentes:
                continue
            fatia = grupo if chave == "GERAL" else grupo.loc[grupo["_bata"].eq(chave)]
            linha[chave + "_QTD"] = fatia["_funcional"].nunique()
            linha[chave + "_CUSTO"] = int(fatia["_valor"].sum()) / 1_000_000
        linhas.append(linha)

    pendentes = h["_bata"].eq("PENDENTE").any()
    for nome, grupo in h.groupby("HOSPITAL"):
        adicionar(nome, grupo)
    linhas.sort(key=lambda linha: -linha["GERAL_CUSTO"])
    adicionar("TOTAL GERAL", h)
    tabela = pd.DataFrame(linhas)
    nota = NOTA
    if funcional.isna().any():
        nota += f" Sem identificação: {funcional.isna().sum()} registro(s) incluídos só no custo."
    if "MES_ANO_FOLHA" not in df:
        nota += " Inclui todos os vínculos, inclusive requisitados."
    tabela.attrs["nota"] = nota
    return tabela


def aba_batas(writer, tabela):
    if tabela is None:
        return
    livro = writer.book
    aba = livro.add_worksheet("Servidores por bata")
    aba.hide_gridlines(2)
    aba.set_landscape()
    aba.fit_to_pages(1, 0)
    aba.freeze_panes(3, 1)
    aba.repeat_rows(0, 2)
    aba.set_column(0, 0, 62)
    def estilo(fundo, cor="white", tamanho=11):
        return livro.add_format({"bold": True, "bg_color": fundo, "font_color": cor,
                                 "align": "center", "valign": "vcenter", "font_size": tamanho})
    azul = estilo("#143452")
    verde = estilo("#007C79")
    fim = len(tabela.columns) - 1
    aba.merge_range(0, 0, 0, fim, "Servidores e custos por hospital e tipo de bata", estilo("#143452", tamanho=15))
    aba.set_row(0, 32)
    aba.set_row(1, 24)
    aba.set_row(2, 22)
    aba.merge_range(1, 0, 2, 0, "Hospital", azul)
    for i in range(1, fim, 2):
        grupo = tabela.columns[i].split("_")[0]
        fmt = verde if grupo in ("BRANCA", "GERAL") else azul
        aba.merge_range(1, i, 1, i+1, GRUPOS[grupo], fmt)
        aba.write(2, i, "Servidores", fmt)
        aba.write(2, i+1, "Custo (R$)", fmt)
        aba.set_column(i, i, 14)
        aba.set_column(i+1, i+1, 23)
    estilos = {}
    for j, fundo in enumerate(["#FFFFFF", "#EFF5FA", "#CEEFEB"]):
        for tipo, formato in enumerate(["General", "#,##0", '"R$" #,##0.00']):
            estilos[j,tipo] = livro.add_format({"bg_color": fundo, "bold": j == 2, "font_color": "#143452",
                                               "num_format": formato, "valign": "vcenter"})
    for i, linha in enumerate(tabela.itertuples(index=False, name=None)):
        aba.set_row(i+3, 22)
        for k, valor in enumerate(linha):
            aba.write(i+3, k, valor, estilos[2 if i == len(tabela)-1 else i%2, 0 if not k else 1 if k%2 else 2])
    rodape = len(tabela)+3
    aba.set_row(rodape, 36)
    aba.merge_range(rodape, 0, rodape, fim, tabela.attrs["nota"],
                    livro.add_format({"text_wrap": True, "font_color": "#435C70", "valign": "vcenter"}))

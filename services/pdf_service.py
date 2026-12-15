"""Relatórios institucionais gerados em memória, sem arquivos de dados temporários."""
from io import BytesIO
from datetime import date

import pandas as pd
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from config import COLUNAS_MOEDA, formatar_numero_completo, quantidade_br

NOMES = {"BRANCA_QTD": "Branca · serv.", "BRANCA_CUSTO": "Bata branca · custo",
         "CINZA_QTD": "Cinza · serv.", "CINZA_CUSTO": "Bata cinza · custo",
         "PENDENTE_QTD": "Pend. · serv.", "PENDENTE_CUSTO": "Sem classif. · custo",
         "GERAL_QTD": "Servidores", "GERAL_CUSTO": "Custo total","CONTRATADO_QTD": "Contrat.", "COMISSIONADO_QTD": "Comiss.", "EFETIVO_QTD": "Efetivos",
         "CONTRATADO_CUSTO": "R$ contratados", "COMISSIONADO_CUSTO": "R$ comiss.",
         "EFETIVO_CUSTO": "R$ efetivos","CARGO": "Cargo", "HOSPITAL": "Hospital", "SUPERINTENDENCIA": "Superintendência",
         "TOTAL_QTD": "Registros", "MAIOR_VALOR": "Maior lançamento", "TOTAL_CUSTO": "Custo total",
         "PATRONAL": "Encargos patronais", "A_EMPENHAR": "Valor a empenhar"}
AZUL, VERDE = "#143452", "#007C79"


def dinheiro(campo: str) -> bool:
    return campo in COLUNAS_MOEDA or campo.endswith("_CUSTO") or campo in ("PATRONAL", "A_EMPENHAR", "MAIOR_VALOR")


def rotulo(campo: str) -> str:
    return NOMES.get(campo, campo.replace("_", " ").capitalize())


def gerar_pdf(df: pd.DataFrame, titulo: str, referencia: str, *, relatorio: bool = True, batas: pd.DataFrame | None = None) -> bytes:
    """Repete cabeçalhos e agrupa relatórios detalhados por unidade."""
    saida = BytesIO()
    w, h = landscape(A4)
    pdf = Canvas(saida, pagesize=(w, h), pageCompression=1)
    pdf.setTitle(titulo)
    pdf.setAuthor("Gerência de Planejamento e Dimensionamento da Força de Trabalho na Saúde")
    margem, largura = 30, w - 60

    def texto(x, y, valor, tamanho=9, cor=AZUL, forte=False, direita=False):
        pdf.setFillColor(cor)
        pdf.setFont("Helvetica-Bold" if forte else "Helvetica", tamanho)
        (pdf.drawRightString if direita else pdf.drawString)(x, y, str(valor))

    def faixa(y, altura, cor):
        pdf.setFillColor(cor)
        pdf.rect(margem, y - altura, largura, altura, fill=1, stroke=0)

    def linhas(valor, fonte, tamanho, limite):
        partes = simpleSplit(str(valor), fonte, tamanho, limite) or [""]
        resultado = []
        for parte in partes:
            while pdf.stringWidth(parte, fonte, tamanho) > limite:
                n = max(1, int(len(parte) * limite / pdf.stringWidth(parte, fonte, tamanho)))
                while n > 1 and pdf.stringWidth(parte[:n], fonte, tamanho) > limite:
                    n -= 1
                resultado.append(parte[:n])
                parte = parte[n:]
            resultado.append(parte)
        return resultado

    def pagina(subtitulo, campos, larguras):
        if pagina.iniciada:
            pdf.showPage()
        pagina.iniciada = True
        faixa(h - 23, 4, VERDE)
        texto(margem, h - 44, "GESTÃO DE PESSOAS    /    SAÚDE", 9, VERDE, True)
        texto(w - margem, h - 44, date.today().strftime("Emitido em %d/%m/%Y"), direita=True)
        y = h - 69
        titulo_pagina = "Servidores e custos por hospital e tipo de bata" if por_bata else titulo
        for linha in linhas(titulo_pagina, "Helvetica-Bold", 19, largura):
            texto(margem, y, linha, 19, AZUL, True)
            y -= 21
        for linha in linhas(referencia, "Helvetica", 10, largura):
            texto(margem, y, linha, 10, "#465D73")
            y -= 14
        if subtitulo:
            for linha in linhas(subtitulo, "Helvetica-Bold", 11, largura):
                texto(margem, y - 3, linha, 11, VERDE, True)
                y -= 15
        texto(margem, 28, "Gerência de Planejamento e Dimensionamento da Força de Trabalho na Saúde", 8, AZUL, True)
        texto(margem, 16, "Fonte: Sistema de Gestão de Recursos Humanos e Folha de Pagamento Ergon", 8)
        texto(w - margem, 21, f"Página {pdf.getPageNumber()}", 9, VERDE, True, True)
        grupos_colunas = {"BRANCA": "Bata branca", "CINZA": "Bata cinza",
                          "PENDENTE": "Sem classificação", "GERAL": "Total da unidade",
                          "CONTRATADO": "Contratados", "EFETIVO": "Efetivos",
                          "COMISSIONADO": "Comissionados", "TOTAL": "Total da unidade"}
        if relatorio and (por_bata or "CONTRATADO_QTD" in campos):
            y -= 5
            faixa(y, 36, AZUL)
            texto(margem + 7, y - 21, rotulo(campos[0]), 9, "#FFFFFF", True)
            x = margem + larguras[0]
            for i in range(1, len(campos), 2):
                grupo = campos[i].split("_")[0]
                par = larguras[i] + larguras[i+1]
                pdf.setFillColor(VERDE if grupo in ("GERAL", "TOTAL") else "#255373")
                pdf.rect(x, y - 18, par, 18, fill=1, stroke=0)
                pdf.setFillColor("#FFFFFF")
                pdf.setFont("Helvetica-Bold", 9)
                pdf.drawCentredString(x + par/2, y - 12, grupos_colunas[grupo])
                texto(x + larguras[i] - 6, y - 30, "Servidores" if por_bata else "Registros", 8, "#FFFFFF", True, True)
                texto(x + par - 6, y - 30, "Custo (R$)", 8, "#FFFFFF", True, True)
                pdf.setStrokeColor("#668598")
                pdf.line(x, y, x, y - 36)
                x += par
            return y - 36
        return linha_tabela(y - 5, campos, larguras, [rotulo(c) for c in campos], True, False, 0)

    pagina.iniciada = False

    def linha_tabela(y, campos, larguras, valores, cab, total, indice):
        fonte = "Helvetica-Bold" if cab or total else "Helvetica"
        blocos = [linhas(v, fonte, 8.5, tam - 12) for v, tam in zip(valores, larguras)]
        altura = max(map(len, blocos)) * 10 + 10
        if y - altura < 42 and not cab:
            y = pagina(subtitulo, campos, larguras)
        faixa(y, altura, AZUL if cab else "#CEEFEB" if total else "#EFF5FA" if indice % 2 else "#FFFFFF")
        x = margem
        for campo, tam, bloco in zip(campos, larguras, blocos):
            direita = dinheiro(campo) or campo.endswith("_QTD")
            for n, linha in enumerate(bloco):
                texto(x + tam - 6 if direita else x + 6, y - 13 - 10*n, linha, 8.5,
                      "#FFFFFF" if cab else VERDE if total else AZUL, cab or total, direita)
            x += tam
        return y - altura

    unidade = next((c for c in ("HOSPITAL", "SUPERINTENDENCIA") if c in df), None)
    detalhado = relatorio and unidade and "CARGO" in df
    grupos = df.groupby(unidade, sort=False, dropna=False) if detalhado else [("", df)]
    if batas is not None:
        from itertools import chain
        grupos = chain([("", batas)], grupos)
    for nome, dados in grupos:
        por_bata = relatorio and "GERAL_QTD" in dados
        if detalhado and not por_bata:
            dados = dados.drop(columns=unidade)
        colunas = list(dados.columns)
        passo = len(colunas) if relatorio else 6
        for inicio in range(0, len(colunas), passo):
            campos = colunas[inicio:inicio + passo]
            subtitulo = str(nome)
            if len(colunas) > passo:
                subtitulo = f"Colunas {inicio+1} a {inicio+len(campos)} de {len(colunas)}"
            pesos = [4.1 if c in ("CARGO", "HOSPITAL", "SUPERINTENDENCIA") else
                     0.96 if c.endswith("_QTD") else 1.74 for c in campos]
            if por_bata:
                pesos = [4.6] + [1.35 if c.endswith("_QTD") else 1.95 for c in campos[1:]]
            larguras = [largura * p / sum(pesos) for p in pesos]
            y = pagina(subtitulo, campos, larguras)
            for idx, registro in enumerate(dados[campos].itertuples(index=False, name=None)):
                total = relatorio and str(registro[0]) in ("TOTAL", "TOTAL GERAL")
                valores = [("—" if pd.isna(v) else formatar_numero_completo(v) if dinheiro(c)
                            else quantidade_br(v) if c.endswith("_QTD") else str(v))
                           for c, v in zip(campos, registro)]
                if len(colunas) > passo:
                    valores[0] = f"#{idx+1}   {valores[0]}"
                y = linha_tabela(y, campos, larguras, valores, False, total, idx)
            if por_bata:
                if y < 78:
                    y = pagina(subtitulo, campos, larguras)
                for frase in linhas(dados.attrs["nota"], "Helvetica", 8, largura):
                    texto(margem, y-12, frase, 8, "#465D73")
                    y -= 10
    pdf.save()
    return saida.getvalue()

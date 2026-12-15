"""Critérios comuns ao painel e às exportações da folha."""
import json
from pathlib import Path

import pandas as pd
from services.cargos import BATA


CONFIRMACOES = Path(__file__).resolve().parents[1] / "uploads" / "vacancias_confirmadas.json"
CONFIRMADA = "VACÂNCIA CONFIRMADA NO ERGON"


def aplicar_confirmacoes(df: pd.DataFrame) -> None:
    """Registra conferências manuais por competência sem alterar as datas do arquivo."""
    if not {"MES_ANO_FOLHA", "NUMERO FUNCIONAL"}.issubset(df) or not CONFIRMACOES.exists():
        return
    cadastro = json.loads(CONFIRMACOES.read_text(encoding="utf-8-sig"))
    candidatos = df["NUMERO FUNCIONAL"].isin({v for lista in cadastro.values() for v in lista})
    if not candidatos.any():
        return
    meses = pd.to_datetime(df.loc[candidatos, "MES_ANO_FOLHA"], format="mixed",
                           dayfirst=True, errors="coerce").dt.strftime("%Y-%m")
    for mes, vinculos in cadastro.items():
        indices = meses.index[meses.eq(mes) & df.loc[candidatos, "NUMERO FUNCIONAL"].isin(vinculos)]
        if len(indices):
            df.loc[indices, CONFIRMADA] = "SIM"


def vacancias(df: pd.DataFrame) -> pd.Series:
    """Combina o critério original da folha com as confirmações do Ergon."""
    mascara = pd.Series(False, index=df.index)
    for campo in ("DTVAC", "FORMAVAC"):
        if campo in df:
            mascara = df[campo].astype("string").fillna("").str.strip().ne("")
            break
    if CONFIRMADA in df:
        mascara = mascara | df[CONFIRMADA].eq("SIM").fillna(False)
    return mascara


def ranking_cargos(df: pd.DataFrame) -> pd.DataFrame:
    """Maior lançamento e soma por cargo, com precisão de seis casas."""
    dados = df.dropna(subset=["VALOR_TOTAL"]).copy()
    dados["CARGO"] = dados["CARGO"].astype("string").str.strip().replace("", pd.NA).fillna("Sem cargo informado")
    dados["_valor"] = dados["VALOR_TOTAL"].mul(1_000_000).round().astype("int64")
    chaves = ["CARGO", BATA] if BATA in dados else ["CARGO"]
    tabela = dados.groupby(chaves)["_valor"].agg(["size", "max", "sum"]).reset_index()
    tabela[["max", "sum"]] = tabela[["max", "sum"]] / 1_000_000
    tabela.columns = [*chaves, "TOTAL_QTD", "MAIOR_VALOR", "TOTAL_CUSTO"]
    return tabela.sort_values(["MAIOR_VALOR", "TOTAL_CUSTO"], ascending=False).reset_index(drop=True)

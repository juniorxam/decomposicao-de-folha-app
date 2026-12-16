"""Classificação institucional dos cargos do Ergon."""
from pathlib import Path
import unicodedata
import re
import json
from datetime import datetime
from utils.file_handlers import FileHandler

import pandas as pd

CADASTRO = Path(__file__).resolve().parents[1] / "data" / "cargos.json"
BATA = "TIPO DE BATA"


def chave_cargo(valor: str) -> str:
    texto = unicodedata.normalize("NFD", " ".join(valor.upper().split()))
    return "".join(c for c in texto if not unicodedata.combining(c))


def identificar_batas(cargos: pd.Series) -> pd.Series:
    """Consulta a aba Cargos, sem inferir profissões nem alterar o cargo de origem."""
    if not CADASTRO.is_file():
        raise ValueError("Cadastro público de cargos ausente em data/cargos.json.")
    cadastro = json.loads(CADASTRO.read_text(encoding="utf-8"))
    mapa = {}
    for registro in cadastro:
        cargo, bata = registro.get("cargo"), registro.get("tipo_de_bata")
        if not cargo or not bata or bata.strip() not in ("Bata branca", "Bata cinza"):
            raise ValueError("Confira os cargos e classificações em data/cargos.json.")
        chave = chave_cargo(cargo)
        if not chave or mapa.setdefault(chave, bata.strip()) != bata.strip():
            raise ValueError("Cadastro vazio ou conflitante em Cargos.xlsx.")
    if not mapa:
        raise ValueError("Nenhum cargo encontrado em Cargos.xlsx.")
    nomes = cargos.astype("string").fillna("").str.strip()
    categorias = {nome: mapa.get(chave_cargo(nome), "Fora do cadastro") for nome in nomes.unique()}
    categorias[""] = "Sem cargo informado"
    return nomes.map(categorias)


HISTORICO = CADASTRO.parent / "ATIVOS"
ORIGEM = "ORIGEM DO CARGO"


def _texto(df: pd.DataFrame, campo: str) -> pd.Series:
    if campo not in df:
        return pd.Series(pd.NA, index=df.index, dtype="string")
    return df[campo].astype("string").str.strip().replace("", pd.NA)


def _cpf(df: pd.DataFrame) -> pd.Series:
    return (_texto(df, "CPF").str.replace(r"\.0+$", "", regex=True)
            .str.replace(r"\D", "", regex=True).replace("", pd.NA).str.zfill(11))


def _arquivos_ativos():
    """Agrupa os arquivos pela data do relatório, independentemente da data de cópia."""
    arquivos = {}
    for caminho in HISTORICO.glob("*"):
        if caminho.suffix.lower() not in {".csv", ".xlsx", ".xls"}:
            continue
        data = re.fullmatch(r"ATIVOS[ _-]+(\d{2}[-_]\d{2}[-_]\d{4})", caminho.stem, re.I)
        if data:
            try:
                dia = datetime.strptime(data[1].replace("_", "-"), "%d-%m-%Y")
            except ValueError:
                continue
            arquivos.setdefault(dia, []).append(caminho)
    return sorted(arquivos.items(), reverse=True)


def identificar_cargos(df: pd.DataFrame) -> None:
    """Preenche CARGO no resultado do processamento e conserva o valor de entrada."""
    df["CARGO ORIGINAL"] = df["CARGO"] if "CARGO" in df else pd.NA
    cargo = _texto(df, "CARGO")
    funcao = _texto(df, "CARGO_COMISSAO_OU_FUNCAO")
    df[ORIGEM] = "CARGO"
    df.loc[cargo.isna() & funcao.notna(), ORIGEM] = "CARGO_COMISSAO_OU_FUNCAO"
    df["CARGO"] = cargo.fillna(funcao)
    vazio = df["CARGO"].isna()
    df.loc[vazio, ORIGEM] = "Conferência manual"
    if not vazio.any() or not {"MES_ANO_FOLHA", "NUMFUNC", "NUMVINC"}.issubset(df):
        return

    faltantes = df.loc[vazio]
    mes = pd.to_datetime(_texto(faltantes, "MES_ANO_FOLHA"), format="mixed", dayfirst=True, errors="coerce")
    limite = mes + pd.offsets.MonthEnd(0)
    vac = pd.to_datetime(_texto(faltantes, "DTVAC"), format="mixed", dayfirst=True, errors="coerce")
    limite = limite.where(~(vac < limite), vac)
    limite = limite.mask(_texto(faltantes, "DTVAC").notna() & vac.isna())
    cpfs = _cpf(faltantes)
    pendentes = {i: (linha.NUMFUNC, linha.NUMVINC) for i, linha in
                 faltantes.dropna(subset=["NUMFUNC", "NUMVINC"]).iterrows()
                 if linha.NUMFUNC and linha.NUMVINC and pd.notna(limite[i])}
    for dia, arquivos in _arquivos_ativos():
        if not pendentes:
            break
        elegiveis = {i: chave for i, chave in pendentes.items() if dia <= limite[i]}
        if not elegiveis:
            continue
        chaves = set(elegiveis.values())
        candidatos = {}
        for caminho in arquivos:
            with caminho.open("rb") as arquivo:
                ativos = FileHandler.ler_arquivo(arquivo)
            if not {"NUMFUNC", "NUMVINC", "CARGO"}.issubset(ativos):
                continue
            ids = [_texto(ativos, c).str.replace(r"^([0-9]+)\.0+$", r"\1", regex=True)
                   for c in ("NUMFUNC", "NUMVINC")]
            selecao = ativos.loc[pd.MultiIndex.from_arrays(ids).isin(chaves)]
            for num, vinc, nome, cpf in zip(ids[0].loc[selecao.index], ids[1].loc[selecao.index],
                                             _texto(selecao, "CARGO"), _cpf(selecao)):
                if pd.notna(nome):
                    candidatos.setdefault((num, vinc), []).append((nome, cpf))
        for i, chave in elegiveis.items():
            opcoes = candidatos.get(chave, [])
            if not opcoes:
                continue
            # Não recorrer a um registro mais antigo para ocultar conflito no mais recente.
            del pendentes[i]
            if len({chave_cargo(nome) for nome, _ in opcoes}) != 1:
                continue
            if pd.notna(cpfs[i]) and any(pd.notna(cpf) and cpf != cpfs[i] for _, cpf in opcoes):
                continue
            df.at[i, "CARGO"] = opcoes[0][0]
            df.at[i, ORIGEM] = f"Histórico de ativos de {dia:%d/%m/%Y}"

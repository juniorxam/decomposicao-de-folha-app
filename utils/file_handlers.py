# utils/file_handlers.py
"""
Manipulação de arquivos: leitura, escrita e validação
"""

import csv
from pathlib import Path
import io
from typing import Any

import pandas as pd

from config import EXTENSOES_SUPORTADAS, COLUNAS_MOEDA


class FileHandler:
    """Classe para manipulação de arquivos"""

    # Largura máxima aplicada às colunas ao salvar Excel.
    _LARGURA_MAXIMA_COLUNA: int = 50

    @staticmethod
    def ler_arquivo(uploaded_file: Any) -> pd.DataFrame:
        """
        Lê o upload sem modificar o arquivo e preserva códigos textuais.
        """
        extensao = Path(uploaded_file.name).suffix.lower()
        if extensao not in EXTENSOES_SUPORTADAS:
            raise ValueError("Formato não suportado. Use CSV, XLS ou XLSX.")
        uploaded_file.seek(0)
        if extensao == ".csv":
            return FileHandler._ler_csv(uploaded_file)
        # object preserva a distinção entre números e textos em planilhas mistas.
        return pd.read_excel(
            uploaded_file, engine="openpyxl" if extensao == ".xlsx" else "xlrd",
            dtype={c: object for c in [*COLUNAS_MOEDA, "NUMFUNC", "NUMVINC", "SETOR", "LOTACAO"]},
            keep_default_na=False, na_values=[""],
        )

    @staticmethod
    def _ler_csv(uploaded_file: Any) -> pd.DataFrame:
        """Identifica o delimitador no cabeçalho, respeitando campos entre aspas."""
        for encoding in ("utf-8-sig", "latin-1"):
            uploaded_file.seek(0)
            try:
                cabecalho = next((linha.decode(encoding) for linha in uploaded_file if linha.strip()), "")
                if not cabecalho:
                    raise ValueError("CSV vazio.")
                tamanhos = {
                    sep: len(next(csv.reader([cabecalho], delimiter=sep))) for sep in (";", ",")
                }
                if tamanhos[";"] == tamanhos[","] > 1:
                    raise ValueError("Separador CSV ambíguo.")
                sep = max(tamanhos, key=tamanhos.get)
                uploaded_file.seek(0)
                tabela = pd.read_csv(
                    uploaded_file, encoding=encoding, sep=sep, low_memory=False, keep_default_na=False,
                    na_values=[""], dtype={c: "string" for c in [
                        *COLUNAS_MOEDA, "NUMFUNC", "NUMVINC", "SETOR", "LOTACAO"
                    ]},
                )
                # Quando há campos excedentes, pandas pode inferir um índice
                # e deslocar os valores sem gerar ParserError.
                if not isinstance(tabela.index, pd.RangeIndex):
                    raise ValueError("CSV com mais campos que o cabeçalho.")
                return tabela
            except UnicodeDecodeError:
                continue
            except (pd.errors.ParserError, csv.Error) as erro:
                raise ValueError("Confira a estrutura do CSV.") from erro
        raise ValueError("Codificação de CSV inválida.")

    @staticmethod
    def salvar_excel(df: pd.DataFrame, nome_planilha: str = "Dados") -> bytes:
        """
        Salva DataFrame em Excel com formatação básica.

        Escreve o DataFrame em uma única aba (``nome_planilha``) sem
        índice e ajusta automaticamente a largura de cada coluna para
        o maior valor entre o cabeçalho e o conteúdo (limitado a
        :attr:`_LARGURA_MAXIMA_COLUNA` caracteres).

        Args:
            df: DataFrame a ser salvo.
            nome_planilha: Nome da aba (sheet) no arquivo Excel.

        Returns:
            Bytes do arquivo ``.xlsx`` pronto para download.
        """
        output = io.BytesIO()

        with pd.ExcelWriter(
            output, engine="xlsxwriter",
            engine_kwargs={"options": {"strings_to_formulas": False, "strings_to_urls": False}},
        ) as writer:
            df.to_excel(writer, sheet_name=nome_planilha, index=False)

            # Ajustar largura das colunas
            worksheet = writer.sheets[nome_planilha]
            for i, col in enumerate(df.columns):
                largura = max(df[col].astype(str).map(len).max(), len(col)) + 2
                worksheet.set_column(i, i, min(largura, FileHandler._LARGURA_MAXIMA_COLUNA))

        return output.getvalue()

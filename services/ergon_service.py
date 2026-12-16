# services/ergon_service.py
"""
Serviço principal de processamento de dados Ergon
"""

from dataclasses import dataclass
from typing import Any, Dict, List

import pandas as pd

from utils.data_processors import DataProcessor
from services.analise_folha import aplicar_confirmacoes
from services.cargos import BATA, identificar_batas, identificar_cargos
from utils.validators import DataValidator
from config import FORMATOS_DATA


@dataclass(frozen=True)
class ResultadoProcessamento:
    """
    Resultado imutável do processamento de dados Ergon.

    Encapsula o DataFrame processado e o dicionário de metadados
    gerados por ``ErgonService.processar_dados``. Substitui a tupla
    ``(df, info)`` anterior, oferecendo acesso nomeado e propriedades
    convenientes para os campos mais usados do dicionário ``info``.

    Attributes:
        df: DataFrame processado, com vínculos mapeados, idades
            calculadas (quando aplicável) e teto salarial aplicado.
        info: Dicionário com metadados do processamento, contendo
            as chaves 'eh_relatorio_ativos' (bool), 'total_registros'
            (int) e 'colunas' (List[str]).
    """
    df: pd.DataFrame
    info: Dict[str, Any]

    @property
    def eh_relatorio_ativos(self) -> bool:
        """Indica se o relatório processado é de servidores ativos."""
        return bool(self.info.get('eh_relatorio_ativos', False))

    @property
    def total_registros(self) -> int:
        """Total de registros no DataFrame processado."""
        return int(self.info.get('total_registros', 0))

    @property
    def colunas(self) -> List[str]:
        """Lista de nomes das colunas do DataFrame processado."""
        return list(self.info.get('colunas', []))


class ErgonService:
    """Serviço para processamento de dados do Ergon"""

    def __init__(self) -> None:
        self.processor: DataProcessor = DataProcessor()
        self.validator: DataValidator = DataValidator()

    def processar_dados(
        self,
        df_ergon: pd.DataFrame,
        df_apoio: pd.DataFrame
    ) -> ResultadoProcessamento:
        """
        Processa os dados do Ergon com a planilha de apoio.

        Pipeline executado (na ordem):
          1. Identifica o tipo de relatório (FOLHA ou ATIVOS).
          2. Remove linhas totalmente vazias.
          3. Cria a coluna 'NUMERO FUNCIONAL' a partir de NUMFUNC-NUMVINC.
          4. Normaliza vínculos preservando categorias desconhecidas.
          5. Realiza merge com a planilha de apoio via coluna de setor.
          6. Converte colunas de moeda e inteiro para tipos numéricos.
          7. Calcula idade e faixa etária (apenas para ativos).
          8. Aplica teto salarial e cria colunas de situação (apenas
             para ativos).
          9. Preserva todos os lançamentos para revisão manual.
         10. Adiciona coluna ORDEM numerada.
         11. Monta o dicionário ``info`` com metadados.

        Args:
            df_ergon: DataFrame com dados brutos do Ergon.
            df_apoio: DataFrame com a planilha de apoio (deve conter
                a coluna 'SETOR').

        Returns:
            ``ResultadoProcessamento`` com o DataFrame processado e
            os metadados.

        Raises:
            ValueError: Se ocorrer qualquer erro durante o
                processamento (a mensagem inclui o erro original).
        """
        try:
            # 1. Identificar tipo de relatório
            coluna_setor, coluna_vinculo, eh_ativos = self.validator.identificar_tipo_relatorio(df_ergon)

            df_ergon = df_ergon.dropna(how="all").copy()
            df_apoio = df_apoio.dropna(how="all").copy()
            if df_ergon.empty or df_apoio.empty:
                raise ValueError("Informe arquivos com registros.")
            for tabela, chave in ((df_ergon, coluna_setor), (df_apoio, "SETOR")):
                if chave not in tabela:
                    raise ValueError(f"Coluna obrigatória ausente: {chave}.")
                valores = tabela[chave].astype("string").str.strip()
                valores = valores.replace("", pd.NA)
                if tabela is df_apoio and valores.isna().any():
                    raise ValueError("Há registros sem SETOR na planilha de apoio.")
                if tabela is df_ergon and eh_ativos and valores.isna().any():
                    raise ValueError("Há registros sem LOTACAO no cadastro de ativos.")
                tabela[chave] = valores

            if {"NUMFUNC", "NUMVINC"}.issubset(df_ergon):
                for chave in ("NUMFUNC", "NUMVINC"):
                    ids = df_ergon[chave].astype("string").str.strip()
                    df_ergon[chave] = ids.str.replace(r"^([0-9]+)\.0+$", r"\1", regex=True)
                df_ergon["NUMERO FUNCIONAL"] = df_ergon["NUMFUNC"] + "-" + df_ergon["NUMVINC"]

            if coluna_vinculo in df_ergon:
                original = df_ergon[coluna_vinculo].astype("string").str.strip().str.upper()
                categorias = original.map(self.processor.mapear_vinculo)
                df_ergon["VINCULO"] = categorias.where(categorias != "OUTROS", original)

            # Repetições idênticas do apoio não multiplicam linhas da folha.
            df_apoio = df_apoio.drop_duplicates()
            if df_apoio["SETOR"].duplicated().any():
                raise ValueError("Há cadastros divergentes para o mesmo SETOR no apoio.")
            setores = df_ergon[coluna_setor]
            pendentes = setores.notna() & ~setores.isin(df_apoio["SETOR"])
            if eh_ativos and pendentes.any():
                raise ValueError("Há setores sem correspondência na planilha de apoio.")
            if not eh_ativos:
                # Na folha, preservar o lançamento e a chave original sem inventar unidade.
                df_ergon["SITUAÇÃO DO SETOR"] = "IDENTIFICADO"
                df_ergon.loc[setores.isna(), "SITUAÇÃO DO SETOR"] = "DESLIGADO SEM SETOR"
                df_ergon.loc[pendentes, "SITUAÇÃO DO SETOR"] = "SEM CORRESPONDÊNCIA NO APOIO"
            df_merged = pd.merge(
                df_ergon, df_apoio, left_on=coluna_setor, right_on="SETOR",
                how="left", validate="many_to_one"
            )

            if not eh_ativos or "CARGO" in df_merged or "CARGO_COMISSAO_OU_FUNCAO" in df_merged:
                identificar_cargos(df_merged)
                df_merged[BATA] = identificar_batas(df_merged["CARGO"])

            if not eh_ativos:
                aplicar_confirmacoes(df_merged)

            # 7. Converter colunas
            df_merged = self.processor.converter_colunas_moeda(df_merged)
            df_merged = self.processor.converter_colunas_inteiro(df_merged)

            # 8. Calcular idade (apenas para ativos)
            if eh_ativos and 'DTNASC' in df_merged.columns:
                df_merged = self._calcular_idades(df_merged)

            # 9. Aplicar teto salarial (apenas para ativos)
            if eh_ativos:
                df_merged = self.processor.aplicar_teto_salarial(df_merged)

            # Um vínculo pode ter várias competências, rubricas e lançamentos iguais.
            # Somente a ação explícita na interface remove linhas repetidas.
            # 11. Adicionar ordem
            df_merged = self.processor.adicionar_coluna_ordem(df_merged)

            # 12. Informações do processamento
            info = {
                'eh_relatorio_ativos': eh_ativos,
                'total_registros': len(df_merged),
                'colunas': list(df_merged.columns)
            }

            return ResultadoProcessamento(df=df_merged, info=info)

        except (ValueError, KeyError) as erro:
            raise ValueError(f"Erro no processamento: {erro}") from erro

    def _calcular_idades(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calcula idade, faixa etária e indicação de servidor idoso de forma
        vetorizada, substituindo o loop `iterrows` original para ganho
        expressivo de desempenho e redução de uso de memória.

        Comportamento preservado em relação à implementação anterior:
          - Valores vazios/NaN em 'DTNASC' geram idade ausente (pd.NA) e
            faixa 'SEM INFORMACAO'.
          - Os formatos de data são tentados na ordem definida em
            FORMATOS_DATA; valores não resolvidos passam por um fallback
            genérico com `dayfirst=True` (equivalente ao último recurso
            de `_converter_data`).
          - As faixas etárias seguem as constantes FAIXAS_ETARIAS do
            `config`, produzindo os mesmos rótulos da versão original.
          - 'SERVIDOR IDOSO' = 'SIM' apenas quando a idade é válida e
            maior ou igual a 60; caso contrário, 'NAO'.

        Args:
            df: DataFrame contendo a coluna 'DTNASC' com as datas de
                nascimento dos servidores.

        Returns:
            Novo DataFrame com as colunas 'IDADE', 'FAIXA ETARIA' e
            'SERVIDOR IDOSO' preenchidas.
        """
        df = df.copy()

        # Inicializa colunas com valores padrão (mesmo comportamento do
        # original para linhas que não receberão atualização).
        df['IDADE'] = pd.Series(pd.NA, index=df.index, dtype='Int64')
        df['FAIXA ETARIA'] = 'SEM INFORMACAO'
        df['SERVIDOR IDOSO'] = 'NAO'

        # Sem DTNASC, nada a calcular — mantém defaults.
        if 'DTNASC' not in df.columns:
            return df

        serie_dtnasc = df['DTNASC']

        # Máscara de valores reconhecidamente vazios (não tenta converter).
        mascara_vazia = serie_dtnasc.isna() | (
            serie_dtnasc.astype(str).str.strip() == ''
        )

        # Se todos os valores forem vazios, nada a fazer.
        if mascara_vazia.all():
            return df

        # ===== Conversão vetorizada de datas =====
        # Tenta cada formato específico em ordem; o que falhar fica para
        # o próximo formato ou para o fallback genérico ao final.
        datas: pd.Series = pd.Series(
            pd.NaT, index=df.index, dtype='datetime64[ns]'
        )

        for fmt in FORMATOS_DATA:
            pendentes = datas.isna() & ~mascara_vazia
            if not pendentes.any():
                break
            datas.loc[pendentes] = pd.to_datetime(
                serie_dtnasc[pendentes],
                format=fmt,
                errors='coerce'
            )

        # Fallback final: parsing genérico (dayfirst=True prioriza DD/MM).
        pendentes = datas.isna() & ~mascara_vazia
        if pendentes.any():
            datas.loc[pendentes] = pd.to_datetime(
                serie_dtnasc[pendentes],
                errors='coerce',
                dayfirst=True
            )

        mask_validas = datas.notna()
        if not mask_validas.any():
            return df

        # ===== Cálculo vetorizado da idade =====
        # Equivalente a relativedelta(hoje, data).years: anos completos
        # considerando se o aniversário já ocorreu no ano corrente.
        hoje = pd.Timestamp.now().normalize()
        anos_brutos = hoje.year - datas.dt.year
        aniversario_ocorreu = (datas.dt.month < hoje.month) | (
            (datas.dt.month == hoje.month) & (datas.dt.day <= hoje.day)
        )
        df['IDADE'] = (
            anos_brutos - (~aniversario_ocorreu).astype(int)
        ).astype('Int64')

        # ===== Faixa etária vetorizada via pd.cut =====
        # Bins e labels correspondem exatamente às constantes
        # FAIXAS_ETARIAS e ao método `_determinar_faixa_etaria` do
        # DataProcessor (após o replace '_' -> ' ' e 'A' -> 'a').
        bins: list = [-1, 17, 29, 39, 49, 54, 59, float('inf')]
        labels: list = [
            'MENOR DE 18',
            '18 a 29',
            '30 a 39',
            '40 a 49',
            '50 a 54',
            '55 a 59',
            '60 OU MAIS'
        ]
        faixas = pd.cut(
            df['IDADE'].astype('float'),
            bins=bins,
            labels=labels,
            right=True
        )
        # Atribui faixas apenas às linhas com data válida; idades
        # negativas (datas futuras por erro de cadastro) caem fora dos
        # bins e também viram 'SEM INFORMACAO'.
        df.loc[mask_validas, 'FAIXA ETARIA'] = (
            faixas[mask_validas].astype(object).fillna('SEM INFORMACAO')
        )

        # ===== Servidor idoso (vetorizado) =====
        # 'SIM' apenas quando idade é válida e >= 60.
        mask_idosos = mask_validas & (df['IDADE'].fillna(-1) >= 60)
        df.loc[mask_idosos, 'SERVIDOR IDOSO'] = 'SIM'

        return df

# ui/pages.py - Início do arquivo

import streamlit as st
import datetime
import logging
import pandas as pd
from typing import Optional

from services.ergon_service import ErgonService
from services.hospitais_batas import por_bata, GRUPOS
from services.cargos import BATA
from services.analise_folha import CONFIRMADA, vacancias, ranking_cargos
from services.pdf_service import gerar_pdf, rotulo
from services.report_service import ReportService, coluna_custo
from utils.file_handlers import FileHandler
from utils.validators import DataValidator
from utils.formatters import ExcelFormatter
from config import (
    quantidade_br, percentual_br,
    SALARIO_MINIMO,
    TETO_ESTADUAL,
    formatar_numero_abreviado,
    formatar_numero_completo,
    formatar_numero
)

from .components import UIComponents
from .styles import aplicar_estilos, toggle_tema


class MainPage:
    """Página principal da aplicação"""

    def __init__(self):
        self.ergon_service = ErgonService()
        self.report_service = ReportService()
        self.ui = UIComponents()
        self.validator = DataValidator()
        self.formatter = ExcelFormatter()
        self.file_handler = FileHandler()

        # Inicializar session_state
        self._init_session_state()

    def _init_session_state(self):
        """Inicializa variáveis de sessão"""
        defaults = {
            'df_completo': None,
            'df_filtrado': None,
            'df_resultado': None,
            'df_relatorio_hospitais': None,
            'df_relatorio_superintendencias': None,
            'df_relatorio_hospitais_resumido': None,
            'df_relatorio_superintendencias_resumido': None,
            'colunas_selecionadas': [],
            'info': None,
            'processado': False,
            'active_tab': "📊 Dashboard",
            'tema': 'claro',
            'dashboard_filtro_local': 'TODOS',
            'dashboard_filtro_vinculo': 'TODOS',
            'dashboard_filtro_situacao': 'TODAS',
            'dashboard_filtro_sexo': 'TODOS',
            'dashboard_filtro_cargo': 'TODOS'
        }

        for key, value in defaults.items():
            if key not in st.session_state:
                st.session_state[key] = value

    def render(self):
        """Renderiza a página principal"""
        aplicar_estilos()

        # Cabeçalho
        self.ui.header(
            "Sistema de Tratamento de Dados",
            "Consolide, filtre e gere relatórios a partir dos dados do Ergon",
            "📊"
        )

        if st.session_state.processado:
            self._aplicar_recorte()
        # Sidebar
        self._render_sidebar()

        # Conteúdo principal
        self._render_main_content()

        # Rodapé
        self._render_footer()

    def _render_sidebar(self):
        """Renderiza a barra lateral"""
        with st.sidebar:
            st.markdown("## 📋 Painel de Controle")

            # Alternar Tema
            st.markdown("### 🎨 Aparência")
            col1, col2 = st.columns([1, 2])
            with col1:
                if st.session_state.get('tema', 'claro') == 'claro':
                    st.markdown("☀️")
                else:
                    st.markdown("🌙")
            with col2:
                if st.button(
                    "Alternar Tema",
                    use_container_width=True,
                    key="toggle_tema"
                ):
                    toggle_tema()

            st.markdown("---")

            # Status
            st.markdown("""
            <div class="sidebar-info">
                <h4>🚀 Status</h4>
            """, unsafe_allow_html=True)

            if st.session_state.processado:
                st.markdown(f"""
                <div class="stat-item">
                    <span class="stat-label">Status</span>
                    <span class="stat-value"><span class="status-dot green"></span>Processado</span>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown(f"""
                <div class="stat-item">
                    <span class="stat-label">Status</span>
                    <span class="stat-value"><span class="status-dot yellow"></span>Aguardando</span>
                </div>
                """, unsafe_allow_html=True)

            st.markdown('</div>', unsafe_allow_html=True)

            # Limites
            st.markdown("""
            <div class="sidebar-info">
                <h4>💰 Limites</h4>
            """, unsafe_allow_html=True)
            st.markdown(f"""
            <div class="stat-item">
                <span class="stat-label">Salário Mínimo</span>
                <span class="stat-value">{formatar_numero_completo(SALARIO_MINIMO)}</span>
            </div>
            <div class="stat-item">
                <span class="stat-label">Teto Estadual</span>
                <span class="stat-value">{formatar_numero_completo(TETO_ESTADUAL)}</span>
            </div>
            """, unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)

            # Estatísticas
            if st.session_state.df_completo is not None:
                df = st.session_state.df_completo
                st.markdown("""
                <div class="sidebar-info">
                    <h4>📊 Estatísticas</h4>
                """, unsafe_allow_html=True)

                st.markdown(f"""
                <div class="stat-item">
                    <span class="stat-label">Total Registros</span>
                    <span class="stat-value">{quantidade_br(len(df))}</span>
                </div>
                """, unsafe_allow_html=True)

                if 'SERVIDOR IDOSO' in df.columns:
                    idosos = len(df[df['SERVIDOR IDOSO'] == 'SIM'])
                    st.markdown(f"""
                    <div class="stat-item">
                        <span class="stat-label">👴 Servidores Idosos</span>
                        <span class="stat-value">{quantidade_br(idosos)}</span>
                    </div>
                    """, unsafe_allow_html=True)

                if 'SITUACAO SALARIAL' in df.columns:
                    abaixo = len(df[df['SITUACAO SALARIAL'] == 'ABAIXO DO MINIMO'])
                    acima = len(df[df['SITUACAO SALARIAL'] == 'ACIMA DO TETO'])
                    st.markdown(f"""
                    <div class="stat-item">
                        <span class="stat-label">⬇️ Abaixo do Mínimo</span>
                        <span class="stat-value" style="color: #dc3545;">{quantidade_br(abaixo)}</span>
                    </div>
                    <div class="stat-item">
                        <span class="stat-label">⬆️ Acima do Teto</span>
                        <span class="stat-value" style="color: #ffc107;">{quantidade_br(acima)}</span>
                    </div>
                    """, unsafe_allow_html=True)

                st.markdown('</div>', unsafe_allow_html=True)

            # Ações Rápidas
            st.markdown("### ⚡ Ações Rápidas")
            if st.session_state.processado:
                if st.button("🔄 Resetar Dados", use_container_width=True):
                    self._limpar_lote()
                    st.rerun()

    @staticmethod
    def _filtro_vacancia(sufixo: str) -> None:
        """Sincroniza os seletores antes de recalcular o lote na próxima execução."""
        estado = st.session_state
        base = estado.df_origem
        if "MES_ANO_FOLHA" not in base or not {"DTVAC", "FORMAVAC", CONFIRMADA}.intersection(base):
            return
        chave = "vac_filtro" + sufixo

        def atualizar():
            estado.vac_selecao = estado[chave]

        estado[chave] = estado.get("vac_selecao", "Todos")
        st.radio("Vacância", ["Todos", "Sem vacância", "Com vacância"],
                 horizontal=sufixo != "_lateral", key=chave, on_change=atualizar,
                 help="Aplica-se a todas as abas, cálculos e exportações.")

    @staticmethod
    def _aplicar_recorte() -> None:
        """Recalcula o recorte a partir do lote, antes da barra lateral e de todas as abas."""
        estado = st.session_state
        if "df_origem" not in estado:
            estado.df_origem = estado.df_completo
        base = estado.df_origem
        tipo = "Todos"
        if BATA in base:
            tipo = st.sidebar.selectbox("Tipo de bata", ["Todos", *sorted(base[BATA].unique())],
                                        key="bata_global", help="Aplica-se ao painel, relatórios e exportações.")
            if tipo != "Todos":
                base = base.loc[base[BATA].eq(tipo)]
        estado.recorte = ""
        modo = "Todos"
        if "MES_ANO_FOLHA" in base and {"DTVAC", "FORMAVAC", CONFIRMADA}.intersection(base):
            mascara = vacancias(base)
            with st.sidebar:
                MainPage._filtro_vacancia("_lateral")
                modo = estado.get("vac_selecao", "Todos")
                st.caption("Critério: data de vacância preenchida." if "DTVAC" in base
                           else "Critério: forma de vacância preenchida.")
                if CONFIRMADA in base:
                    quantidade = base[CONFIRMADA].eq("SIM").sum()
                    st.caption(f"Também considera as vacâncias confirmadas no Ergon ({quantidade} registro(s)).")
                with st.expander("Comparar grupos de vacância"):
                    for nome, filtro in (("Sem vacância", ~mascara), ("Com vacância", mascara)):
                        valor = formatar_numero_completo(base.loc[filtro, "VALOR_TOTAL"].sum()) if "VALOR_TOTAL" in base else ""
                        st.markdown(f"**{nome}** · {quantidade_br(filtro.sum())} lançamentos  "+ chr(10) + valor)
            estado.recorte = "Vacâncias incluídas" if modo == "Todos" else modo
        if tipo != "Todos":
            estado.recorte = " · ".join(filter(None, (estado.recorte, tipo)))
        if estado.get("vac_anterior") != estado.recorte:
            dados = base if modo == "Todos" else base.loc[mascara if modo == "Com vacância" else ~mascara]
            estado.df_completo = dados
            estado.df_filtrado = dados.copy()
            estado.df_resultado = dados.copy()
            estado.info["total_registros"] = len(dados)
            estado.vac_anterior = estado.recorte

    @staticmethod
    def _contexto_relatorio() -> str:
        dados = st.session_state.df_completo
        referencia = (st.session_state.info or {}).get("referencia")
        tipo = "Cadastro de ativos"
        if "MES_ANO_FOLHA" in dados:
            tipo = "Folha de pagamento"
            if not referencia:
                meses = dados["MES_ANO_FOLHA"].dropna().astype(str).unique()
                referencia = ", ".join(meses[:3]) if len(meses) <= 3 else "Múltiplas competências"
        return "   |   ".join(v for v in (tipo, referencia, st.session_state.get("recorte")) if v)

    @staticmethod
    def _baixar_pdf(tabela, titulo, chave, relatorio=True, batas=None):
        st.download_button("Baixar PDF", gerar_pdf(tabela, titulo, MainPage._contexto_relatorio(),
                           relatorio=relatorio, batas=batas), file_name=f"{chave}.pdf", mime="application/pdf",
                           key=f"pdf_{chave}", use_container_width=True)

    def _render_main_content(self):
        """Renderiza o conteúdo principal com abas"""

        if not st.session_state.processado:
            self._render_upload_section()
            return

        dados = st.session_state.df_completo
        if st.session_state.get("recorte"):
            st.caption("Grupo em análise · " + st.session_state.recorte)
        if dados.empty:
            self._filtro_vacancia("_vazio")
            st.info("Nenhum lançamento neste grupo. Altere o filtro de vacância ou de bata.")
            return
        referencia = (st.session_state.info or {}).get("referencia")
        if referencia:
            st.markdown(f"**{referencia}**")
        if "MES_ANO_FOLHA" in dados:
            st.caption("Folha de pagamento · Quantidades por lançamento · Custos pelo VALOR_TOTAL da folha")
        else:
            st.caption("Cadastro de ativos · Referência salarial com piso e teto, sem encargos")
        if "SITUAÇÃO DO SETOR" in dados:
            situacao = dados["SITUAÇÃO DO SETOR"]
            desligados = situacao.eq("DESLIGADO SEM SETOR").sum()
            pendentes = situacao.eq("SEM CORRESPONDÊNCIA NO APOIO").sum()
            if desligados:
                st.info(f"{desligados} registro(s) de desligados sem setor mantidos na folha, sem atribuição a unidades.")
            if pendentes:
                st.warning(f"{pendentes} registro(s) com setor ausente no apoio. Confira o filtro SITUAÇÃO DO SETOR.")
        if "MES_ANO_FOLHA" not in dados and "VINCULO" in dados:
            ignorados = (~dados["VINCULO"].isin(["CONTRATADO", "EFETIVO", "COMISSIONADO"])).sum()
            if ignorados:
                st.warning(f"{ignorados} registro(s) com vínculo não classificado ficam fora dos relatórios por unidade.")
        abas = [("📊 Dashboard", self._render_dashboard_tab)]
        if "MES_ANO_FOLHA" not in dados:
            abas.append(("👥 Análise Pessoal", self._render_analise_pessoal_tab))
        abas.extend([
            ("💰 Análise Financeira", self._render_analise_financeira_tab),
            ("🏥 Hospitais", self._render_hospital_tab),
            ("🏛️ Superintendências", self._render_superintendencia_tab),
            ("🔍 Filtros & Colunas", self._render_filters_tab),
            ("📥 Exportar", self._render_export_tab),
        ])
        for aba, (_, renderizar) in zip(st.tabs([nome for nome, _ in abas]), abas):
            with aba:
                renderizar()

    def _render_filtros_dashboard(
        self,
        df: pd.DataFrame,
        expanded: bool = False,
        sufixo_key: str = ""
    ) -> pd.DataFrame:
        """
        Renderiza o expander de filtros do dashboard e retorna o DataFrame filtrado.

        Os filtros compartilham o mesmo ``session_state`` entre todas as abas,
        de modo que mudar um filtro em uma aba reflete automaticamente nas
        outras. O parâmetro ``sufixo_key`` diferencia as ``key`` dos widgets
        entre abas (exigência do Streamlit: cada widget precisa de uma key
        única), mas o estado é persistido nos mesmos campos de
        ``session_state`` (``dashboard_filtro_local``, etc.).

        Args:
            df: DataFrame completo a ser filtrado.
            expanded: Se o expander deve iniciar expandido.
            sufixo_key: Sufixo único por aba para evitar colisão de
                ``key`` entre widgets (ex: ``"_pessoal"``, ``"_hosp"``).

        Returns:
            DataFrame filtrado pelos critérios selecionados.
        """
        with st.expander("🔍 Filtros do Dashboard", expanded=expanded):
            self._filtro_vacancia(sufixo_key)
            if "MES_ANO_FOLHA" in df:
                filtros = {"MES_ANO_FOLHA": "Competência", "NUM_FOLHA": "Nº da folha", "TIPO_FOLHA": "Tipo de folha"}
                for coluna, (campo, rotulo) in zip(st.columns(3), filtros.items()):
                    if campo in df:
                        valores = df[campo].astype("string")
                        escolha = coluna.selectbox(rotulo, ["Todas", *sorted(valores.dropna().unique())],
                                                   key=f"folha_{campo}{sufixo_key}")
                        if escolha != "Todas":
                            df = df.loc[valores.eq(escolha)]
            # Linha 1: 4 filtros
            col1, col2, col3, col4 = st.columns(4)

            with col1:
                if 'LOCAL' in df.columns:
                    locais = ['TODOS'] + sorted(df['LOCAL'].dropna().unique().tolist())
                    # index inicial alinhado ao session_state (sincroniza entre abas)
                    try:
                        idx_local = locais.index(st.session_state.get('dashboard_filtro_local', 'TODOS'))
                    except ValueError:
                        idx_local = 0
                    st.session_state.dashboard_filtro_local = st.selectbox(
                        "📍 Local",
                        options=locais,
                        index=idx_local,
                        key=f"dash_filtro_local{sufixo_key}"
                    )
                else:
                    st.session_state.dashboard_filtro_local = 'TODOS'

            with col2:
                if 'VINCULO' in df.columns:
                    vinculos = ['TODOS'] + sorted(df['VINCULO'].dropna().unique().tolist())
                    try:
                        idx_vinc = vinculos.index(st.session_state.get('dashboard_filtro_vinculo', 'TODOS'))
                    except ValueError:
                        idx_vinc = 0
                    st.session_state.dashboard_filtro_vinculo = st.selectbox(
                        "👤 Vínculo",
                        options=vinculos,
                        index=idx_vinc,
                        key=f"dash_filtro_vinculo{sufixo_key}"
                    )
                else:
                    st.session_state.dashboard_filtro_vinculo = 'TODOS'

            with col3:
                if 'SITUACAO SALARIAL' in df.columns:
                    situacoes = ['TODAS'] + sorted(df['SITUACAO SALARIAL'].dropna().unique().tolist())
                    try:
                        idx_sit = situacoes.index(st.session_state.get('dashboard_filtro_situacao', 'TODAS'))
                    except ValueError:
                        idx_sit = 0
                    st.session_state.dashboard_filtro_situacao = st.selectbox(
                        "📊 Situação Salarial",
                        options=situacoes,
                        index=idx_sit,
                        key=f"dash_filtro_situacao{sufixo_key}"
                    )
                else:
                    st.session_state.dashboard_filtro_situacao = 'TODAS'

            with col4:
                if 'SEXO' in df.columns:
                    sexos = ['TODOS'] + sorted(df['SEXO'].dropna().unique().tolist())
                    try:
                        idx_sexo = sexos.index(st.session_state.get('dashboard_filtro_sexo', 'TODOS'))
                    except ValueError:
                        idx_sexo = 0
                    st.session_state.dashboard_filtro_sexo = st.selectbox(
                        "🚻 Sexo",
                        options=sexos,
                        index=idx_sexo,
                        key=f"dash_filtro_sexo{sufixo_key}"
                    )
                else:
                    st.session_state.dashboard_filtro_sexo = 'TODOS'

            # Linha 2: Filtro de Cargo (ocupando toda a largura)
            if 'CARGO' in df.columns:
                st.markdown("---")
                cargos = ['TODOS'] + sorted(df['CARGO'].dropna().unique().tolist())
                try:
                    idx_cargo = cargos.index(st.session_state.get('dashboard_filtro_cargo', 'TODOS'))
                except ValueError:
                    idx_cargo = 0
                st.session_state.dashboard_filtro_cargo = st.selectbox(
                    "💼 Cargo",
                    options=cargos,
                    index=idx_cargo,
                    key=f"dash_filtro_cargo{sufixo_key}",
                    help="Selecione um cargo específico ou TODOS"
                )
            else:
                st.session_state.dashboard_filtro_cargo = 'TODOS'

        # Aplicar filtros
        df_filtrado = df.copy()

        if st.session_state.get('dashboard_filtro_local', 'TODOS') != 'TODOS':
            df_filtrado = df_filtrado[df_filtrado['LOCAL'] == st.session_state.dashboard_filtro_local]

        if st.session_state.get('dashboard_filtro_vinculo', 'TODOS') != 'TODOS':
            df_filtrado = df_filtrado[df_filtrado['VINCULO'] == st.session_state.dashboard_filtro_vinculo]

        if st.session_state.get('dashboard_filtro_situacao', 'TODAS') != 'TODAS':
            df_filtrado = df_filtrado[df_filtrado['SITUACAO SALARIAL'] == st.session_state.dashboard_filtro_situacao]

        if st.session_state.get('dashboard_filtro_sexo', 'TODOS') != 'TODOS':
            df_filtrado = df_filtrado[df_filtrado['SEXO'] == st.session_state.dashboard_filtro_sexo]

        if st.session_state.get('dashboard_filtro_cargo', 'TODOS') != 'TODOS':
            df_filtrado = df_filtrado[df_filtrado['CARGO'] == st.session_state.dashboard_filtro_cargo]

        # Mostrar resumo dos filtros aplicados
        filtros_ativos = []
        if st.session_state.get('dashboard_filtro_local', 'TODOS') != 'TODOS':
            filtros_ativos.append(f"Local: {st.session_state.dashboard_filtro_local}")
        if st.session_state.get('dashboard_filtro_vinculo', 'TODOS') != 'TODOS':
            filtros_ativos.append(f"Vínculo: {st.session_state.dashboard_filtro_vinculo}")
        if st.session_state.get('dashboard_filtro_situacao', 'TODAS') != 'TODAS':
            filtros_ativos.append(f"Situação: {st.session_state.dashboard_filtro_situacao}")
        if st.session_state.get('dashboard_filtro_sexo', 'TODOS') != 'TODOS':
            filtros_ativos.append(f"Sexo: {st.session_state.dashboard_filtro_sexo}")
        if st.session_state.get('dashboard_filtro_cargo', 'TODOS') != 'TODOS':
            filtros_ativos.append(f"Cargo: {st.session_state.dashboard_filtro_cargo}")

        if filtros_ativos:
            st.caption(f"🔍 Filtros ativos: {', '.join(filtros_ativos)} | Registros: {quantidade_br(len(df_filtrado))}")
        else:
            st.caption(f"📊 Registros: {quantidade_br(len(df_filtrado))}")

        return df_filtrado

    # ==================== DASHBOARD ====================

    def _render_dashboard_tab(self):
        """Renderiza o Dashboard reformulado com filtros de Sexo e Cargo"""
        st.markdown("## 📊 Dashboard Geral")

        df = st.session_state.df_completo

        # ===== FILTROS DO DASHBOARD =====
        df_filtrado = self._render_filtros_dashboard(df, sufixo_key="_dash")

        if df_filtrado.empty:
            st.warning("⚠️ Nenhum registro encontrado com os filtros selecionados.")
            return

        # ===== KPIs PRINCIPAIS =====
        self._render_kpis_principais(df_filtrado)
        if BATA in df_filtrado:
            self._painel_cargos(df_filtrado)

        # ===== GRÁFICOS PRINCIPAIS (2 colunas) =====
        col1, col2 = st.columns(2)

        with col1:
            self._render_grafico_hospitais_vs_super(df_filtrado)

        with col2:
            self._render_grafico_distribuicao_vinculo(df_filtrado)

        st.markdown("---")

        # ===== TODOS OS HOSPITAIS (LARGURA TOTAL) =====
        self._render_todos_hospitais(df_filtrado)

        st.markdown("---")

        # ===== TODAS AS SUPERINTENDÊNCIAS (LARGURA TOTAL) =====
        self._render_todas_superintendencias(df_filtrado)

        st.markdown("---")

        # ===== ANÁLISE TEMPORAL (PREPARADA) =====
        self._render_analise_temporal(df_filtrado)


    @staticmethod
    def _painel_cargos(df: pd.DataFrame) -> None:
        st.markdown("### Classificação dos cargos por tipo de bata")
        if "ORIGEM DO CARGO" in df:
            origens = df["ORIGEM DO CARGO"].value_counts()
            pendentes = origens.get("Conferência manual", 0)
            if pendentes:
                st.warning(f"{pendentes} registro(s) sem cargo identificado. Consulte o filtro Origem do cargo.")
            with st.expander("Origem dos cargos identificados"):
                st.dataframe(origens.rename_axis("Origem").reset_index(name="Registros"),
                             hide_index=True, use_container_width=True)
        st.caption("Fonte: Cargos.xlsx · Cargos genéricos cadastrados como bata cinza têm classificação provisória. "
                   "Use o filtro Tipo de bata na barra lateral para analisar um grupo.")
        custo = coluna_custo(df)
        dados = df.copy()
        dados["CARGO"] = dados["CARGO"].astype("string").str.strip().replace("", pd.NA).fillna("Sem cargo informado")
        grupos = dados.groupby(BATA)
        resumo = grupos.size().rename("Registros").to_frame()
        resumo["Participação"] = (resumo["Registros"] * 100 / len(dados)).map(percentual_br)
        por_cargo = dados.groupby([BATA, "CARGO"])
        tabela = por_cargo.size().rename("TOTAL_QTD").to_frame()
        if custo in dados:
            resumo["Custo total"] = grupos[custo].sum(min_count=1).map(
                lambda v: formatar_numero_completo(v) if pd.notna(v) else "—")
            tabela["TOTAL_CUSTO"] = por_cargo[custo].sum(min_count=1)
        resumo["Registros"] = resumo["Registros"].map(quantidade_br)
        st.dataframe(resumo.rename_axis("Tipo de bata").reset_index(), hide_index=True, use_container_width=True)
        with st.expander("Consultar cargos e classificações"):
            tabela = tabela.reset_index()
            exibicao = tabela.rename(columns=rotulo)
            if "Custo total" in exibicao:
                exibicao["Custo total"] = exibicao["Custo total"].map(lambda v: formatar_numero_completo(v) if pd.notna(v) else "—")
            st.dataframe(exibicao, hide_index=True, use_container_width=True)
            a, b = st.columns(2)
            with a:
                MainPage._baixar_pdf(tabela, "Classificação dos cargos por tipo de bata", "cargos_batas")
            with b:
                st.download_button("Baixar Excel", ReportService._excel_folha(tabela),
                                   "cargos_batas.xlsx", key="excel_batas", use_container_width=True)

    def _render_kpis_principais(self, df):
        """Renderiza os 4 KPIs principais"""

        # Calcular métricas
        total_trabalhadores = len(df)

        # Custo total (sem encargos)
        if coluna_custo(df) in df.columns:
            custo_total = df[coluna_custo(df)].sum()
        else:
            custo_total = 0

        # Hospitais
        if 'LOCAL' in df.columns and 'SETOR_AJUSTADO' in df.columns:
            df_hosp = df[df['LOCAL'] == 'HOSPITAL']
            qtd_hospitais = len(df_hosp['SETOR_AJUSTADO'].unique())
            trabalhadores_hosp = len(df_hosp)
            perc_hosp = (trabalhadores_hosp / total_trabalhadores * 100) if total_trabalhadores > 0 else 0
        else:
            qtd_hospitais = 0
            trabalhadores_hosp = 0
            perc_hosp = 0

        # Superintendências
        if 'SUPERINTENDENCIA' in df.columns:
            df_super = df[df['SUPERINTENDENCIA'].notna() & (df['SUPERINTENDENCIA'] != '')]
            qtd_super = len(df_super['SUPERINTENDENCIA'].unique())
            trabalhadores_super = len(df_super)
            perc_super = (trabalhadores_super / total_trabalhadores * 100) if total_trabalhadores > 0 else 0
        else:
            qtd_super = 0
            trabalhadores_super = 0
            perc_super = 0

        # Renderizar KPIs
        st.markdown("### 🎯 Indicadores Principais")

        self.ui.kpi_grid([
            dict(valor=quantidade_br(total_trabalhadores), label="Total de registros", icone="👥", cor="blue"),
            dict(valor=formatar_numero_completo(custo_total) if coluna_custo(df) in df else "Indisponível",
                 label="Total da folha" if "MES_ANO_FOLHA" in df else "Custo total (sem encargos)", icone="💰", cor="teal"),
            dict(valor=str(qtd_hospitais), icone="🏥", cor="orange",
                 label=f"Hospitais · {quantidade_br(trabalhadores_hosp)} registros ({percentual_br(perc_hosp)})"),
            dict(valor=str(qtd_super), icone="🏛️", cor="purple",
                 label=f"Superintendências · {quantidade_br(trabalhadores_super)} registros ({percentual_br(perc_super)})"),
        ])

    def _render_todos_hospitais(self, df):
        """Renderiza todos os Hospitais por Custo com formatação brasileira"""
        st.markdown("### 🏥 Todos os Hospitais por Custo")

        if 'LOCAL' in df.columns and 'SETOR_AJUSTADO' in df.columns and coluna_custo(df) in df.columns:
            df_hosp = df[df['LOCAL'] == 'HOSPITAL'].copy()

            if not df_hosp.empty:
                hosp_custo = df_hosp.groupby('SETOR_AJUSTADO')[coluna_custo(df)].sum().reset_index()
                hosp_custo.columns = ['Hospital', 'Custo Total']
                hosp_custo = hosp_custo.sort_values('Custo Total', ascending=False)

                if not hosp_custo.empty:
                    # Formatar com padrão brasileiro
                    df_exibicao = hosp_custo.copy()
                    df_exibicao['Custo Total'] = df_exibicao['Custo Total'].apply(
                        lambda x: formatar_numero_completo(x, "R$ ")
                    )

                    # Métricas
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Total de Hospitais", len(df_exibicao))
                    with col2:
                        st.metric("Custo Total", formatar_numero_completo(hosp_custo['Custo Total'].sum(), "R$ "))
                    with col3:
                        st.metric("Média por Hospital", formatar_numero_completo(hosp_custo['Custo Total'].mean(), "R$ "))

                    # Tabela com scroll
                    st.dataframe(
                        df_exibicao,
                        use_container_width=True,
                        hide_index=True,
                        height=min(500, max(300, len(df_exibicao) * 35 + 50))
                    )

                    # Gráfico
                    altura = max(400, min(900, len(hosp_custo) * 32))

                    self.ui.grafico_barras_horizontais_full(
                        hosp_custo,
                        x='Hospital',
                        y='Custo Total',
                        titulo='Distribuição de Custos por Hospital',
                        cor='#ff8f00',
                        mostrar_rotulos=True,
                        altura=altura,
                        margem_esquerda=200,
                        margem_direita=150,
                        abreviar_valores=True
                    )
                else:
                    st.info("Nenhum hospital encontrado")
            else:
                st.info("Nenhum hospital encontrado")
        else:
            st.info("Dados de hospitais não disponíveis")


    def _render_todas_superintendencias(self, df):
        """Renderiza todas as Superintendências por Custo com formatação brasileira"""
        st.markdown("### 🏛️ Todas as Superintendências por Custo")

        if 'SUPERINTENDENCIA' in df.columns and coluna_custo(df) in df.columns:
            df_super = df[df['SUPERINTENDENCIA'].notna() & (df['SUPERINTENDENCIA'] != '')].copy()

            if not df_super.empty:
                super_custo = df_super.groupby('SUPERINTENDENCIA')[coluna_custo(df)].sum().reset_index()
                super_custo.columns = ['Superintendência', 'Custo Total']
                super_custo = super_custo.sort_values('Custo Total', ascending=False)

                if not super_custo.empty:
                    # Formatar com padrão brasileiro
                    df_exibicao = super_custo.copy()
                    df_exibicao['Custo Total'] = df_exibicao['Custo Total'].apply(
                        lambda x: formatar_numero_completo(x, "R$ ")
                    )

                    # Métricas
                    col1, col2, col3 = st.columns(3)
                    with col1:
                        st.metric("Total de Superintendências", len(super_custo))
                    with col2:
                        st.metric("Custo Total", formatar_numero_completo(super_custo['Custo Total'].sum(), "R$ "))
                    with col3:
                        st.metric("Média por Superintendência", formatar_numero_completo(super_custo['Custo Total'].mean(), "R$ "))

                    # Tabela com scroll
                    st.dataframe(
                        df_exibicao,
                        use_container_width=True,
                        hide_index=True,
                        height=min(500, max(300, len(df_exibicao) * 35 + 50))
                    )

                    # Gráfico
                    altura = max(400, min(900, len(super_custo) * 32))

                    self.ui.grafico_barras_horizontais_full(
                        super_custo,
                        x='Superintendência',
                        y='Custo Total',
                        titulo='Distribuição de Custos por Superintendência',
                        cor='#7b1fa2',
                        mostrar_rotulos=True,
                        altura=altura,
                        margem_esquerda=220,
                        margem_direita=150,
                        abreviar_valores=True
                    )
                else:
                    st.info("Nenhuma superintendência encontrada")
            else:
                st.info("Nenhuma superintendência encontrada")
        else:
            st.info("Dados de superintendências não disponíveis")


    def _render_grafico_hospitais_vs_super(self, df):
        """Renderiza gráfico de Hospitais vs Superintendências com rótulos"""
        st.markdown("#### 🏥 Distribuição: Hospitais vs Superintendências")

        # Calcular dados
        if 'LOCAL' in df.columns:
            df_hosp = df[df['LOCAL'] == 'HOSPITAL']
            trabalhadores_hosp = len(df_hosp)
        else:
            trabalhadores_hosp = 0

        if 'SUPERINTENDENCIA' in df.columns:
            df_super = df[df['SUPERINTENDENCIA'].notna() & (df['SUPERINTENDENCIA'] != '')]
            trabalhadores_super = len(df_super)
        else:
            trabalhadores_super = 0

        outros = len(df) - trabalhadores_hosp - trabalhadores_super

        dados = []
        if trabalhadores_hosp > 0:
            dados.append({'Categoria': 'Hospitais', 'Quantidade': trabalhadores_hosp})
        if trabalhadores_super > 0:
            dados.append({'Categoria': 'Superintendências', 'Quantidade': trabalhadores_super})
        if outros > 0:
            dados.append({'Categoria': 'Outros', 'Quantidade': outros})

        if dados:
            df_grafico = pd.DataFrame(dados)

            cores = ['#ff8f00', '#7b1fa2', '#6c757d']

            self.ui.grafico_donut(
                df_grafico,
                names='Categoria',
                values='Quantidade',
                titulo='',
                colors=cores,
                mostrar_rotulos=True
            )

            # Mostrar porcentagens
            total = df_grafico['Quantidade'].sum()
            for _, row in df_grafico.iterrows():
                perc = (row['Quantidade'] / total * 100) if total > 0 else 0
                st.caption(f"{row['Categoria']}: {quantidade_br(row['Quantidade'])} ({percentual_br(perc)})")
        else:
            st.info("Dados insuficientes para este gráfico")

    def _render_grafico_distribuicao_vinculo(self, df):
        """Renderiza gráfico de distribuição por vínculo com rótulos"""
        st.markdown("#### 👤 Distribuição por Vínculo")

        if 'VINCULO' in df.columns:
            vinculo_counts = df['VINCULO'].value_counts().reset_index()
            vinculo_counts.columns = ['Vínculo', 'Quantidade']

            if not vinculo_counts.empty:
                cores = ['#1E88E5', '#28a745', '#7b1fa2', '#ff8f00', '#dc3545']

                self.ui.grafico_pizza(
                    vinculo_counts,
                    names='Vínculo',
                    values='Quantidade',
                    titulo='',
                    colors=cores[:len(vinculo_counts)],
                    mostrar_rotulos=True
                )

                # Mostrar detalhes
                total = vinculo_counts['Quantidade'].sum()
                for _, row in vinculo_counts.iterrows():
                    perc = (row['Quantidade'] / total * 100) if total > 0 else 0
                    st.caption(f"{row['Vínculo']}: {quantidade_br(row['Quantidade'])} ({percentual_br(perc)})")
            else:
                st.info("Dados de vínculo não disponíveis")
        else:
            st.info("Coluna 'VINCULO' não encontrada")

    def _render_top_hospitais(self, df):
        """Renderiza todos os Hospitais por Custo com visualização otimizada"""
        st.markdown("#### 🏥 Todos os Hospitais por Custo")

        if 'LOCAL' in df.columns and 'SETOR_AJUSTADO' in df.columns and coluna_custo(df) in df.columns:
            df_hosp = df[df['LOCAL'] == 'HOSPITAL'].copy()

            if not df_hosp.empty:
                hosp_custo = df_hosp.groupby('SETOR_AJUSTADO')[coluna_custo(df)].sum().reset_index()
                hosp_custo.columns = ['Hospital', 'Custo Total']
                hosp_custo = hosp_custo.sort_values('Custo Total', ascending=False)

                if not hosp_custo.empty:
                    # Formatar para exibição em tabela
                    df_exibicao = hosp_custo.copy()
                    df_exibicao['Custo Total'] = df_exibicao['Custo Total'].apply(
                        formatar_numero_completo
                    )

                    # Mostrar quantidade total de hospitais
                    st.caption(f"📊 Total de hospitais: **{len(df_exibicao)}**")

                    # Exibir tabela com scroll
                    st.dataframe(
                        df_exibicao,
                        use_container_width=True,
                        hide_index=True,
                        height=min(400, max(200, len(df_exibicao) * 35 + 50))
                    )

                    # Gráfico com todos os hospitais
                    # Altura baseada na quantidade de hospitais
                    altura = max(300, min(800, len(hosp_custo) * 30))

                    self.ui.grafico_barras_horizontais(
                        hosp_custo,
                        x='Hospital',
                        y='Custo Total',
                        titulo='',
                        cor='#ff8f00',
                        mostrar_rotulos=True,
                        altura=altura,
                        margem_esquerda=180,
                        margem_direita=120
                    )
                else:
                    st.info("Nenhum hospital encontrado")
            else:
                st.info("Nenhum hospital encontrado")
        else:
            st.info("Dados de hospitais não disponíveis")

    def _render_top_superintendencias(self, df):
        """Renderiza todas as Superintendências por Custo com visualização otimizada"""
        st.markdown("#### 🏛️ Todas as Superintendências por Custo")

        if 'SUPERINTENDENCIA' in df.columns and coluna_custo(df) in df.columns:
            df_super = df[df['SUPERINTENDENCIA'].notna() & (df['SUPERINTENDENCIA'] != '')].copy()

            if not df_super.empty:
                super_custo = df_super.groupby('SUPERINTENDENCIA')[coluna_custo(df)].sum().reset_index()
                super_custo.columns = ['Superintendência', 'Custo Total']
                super_custo = super_custo.sort_values('Custo Total', ascending=False)

                if not super_custo.empty:
                    # Formatar para exibição em tabela
                    df_exibicao = super_custo.copy()
                    df_exibicao['Custo Total'] = df_exibicao['Custo Total'].apply(
                        formatar_numero_completo
                    )

                    # Mostrar quantidade total de superintendências
                    st.caption(f"📊 Total de superintendências: **{len(df_exibicao)}**")

                    # Exibir tabela com scroll
                    st.dataframe(
                        df_exibicao,
                        use_container_width=True,
                        hide_index=True,
                        height=min(400, max(200, len(df_exibicao) * 35 + 50))
                    )

                    # Gráfico com todas as superintendências
                    altura = max(300, min(800, len(super_custo) * 30))

                    self.ui.grafico_barras_horizontais(
                        super_custo,
                        x='Superintendência',
                        y='Custo Total',
                        titulo='',
                        cor='#7b1fa2',
                        mostrar_rotulos=True,
                        altura=altura,
                        margem_esquerda=200,
                        margem_direita=120
                    )
                else:
                    st.info("Nenhuma superintendência encontrada")
            else:
                st.info("Nenhuma superintendência encontrada")
        else:
            st.info("Dados de superintendências não disponíveis")


    def _render_analise_temporal(self, df):
        """Renderiza seção de análise temporal (preparada para futuro)"""
        st.markdown("---")
        st.markdown("### 📅 Análise Temporal")

        # Verificar se há colunas com datas
        colunas_data = ['MES_ANO_FOLHA', 'DATA_ADMISSAO', 'DTNASC', 'ANO_INGRESSO']
        colunas_existentes = [col for col in colunas_data if col in df.columns]

        if colunas_existentes:
            st.success(f"✅ Dados temporais disponíveis! Colunas encontradas: {', '.join(colunas_existentes)}")

            # Se tiver MES_ANO_FOLHA, mostrar evolução
            if 'MES_ANO_FOLHA' in df.columns:
                try:
                    # Tentar converter para data
                    df_temp = df.copy()
                    df_temp['MES_ANO_FOLHA'] = pd.to_datetime(df_temp["MES_ANO_FOLHA"], format="mixed", dayfirst=True, errors="coerce")
                    df_temp = df_temp[df_temp['MES_ANO_FOLHA'].notna()]

                    if not df_temp.empty and coluna_custo(df) in df_temp.columns:
                        evolucao = df_temp.groupby(df_temp['MES_ANO_FOLHA'].dt.to_period('M'))[coluna_custo(df)].sum().reset_index()
                        evolucao['MES_ANO_FOLHA'] = evolucao['MES_ANO_FOLHA'].astype(str)
                        evolucao.columns = ['Mês/Ano', 'Custo Total']

                        if len(evolucao) == 1:
                            st.metric(f"Competência {evolucao.iloc[0, 0]}", formatar_numero_completo(evolucao.iloc[0, 1]))
                            return
                        st.markdown("#### 📈 Evolução do Custo por Mês")
                        self.ui.grafico_linhas(
                            evolucao,
                            x='Mês/Ano',
                            y=['Custo Total'],
                            titulo='',
                            mostrar_rotulos=True
                        )
                except Exception as e:
                    st.warning(f"Não foi possível processar dados temporais: {str(e)}")
        else:
            st.info("""
            🔜 **Dados temporais estarão disponíveis em breve**

            Para habilitar análises temporais, adicione colunas com datas como:
            - `MES_ANO_FOLHA` - Para evolução mensal
            - `DATA_ADMISSAO` - Para análise de admissões
            - `ANO_INGRESSO` - Para análise por ano
            """)

    # ==================== ANÁLISE PESSOAL ====================

    @staticmethod
    def _folha_financeira(df: pd.DataFrame) -> None:
        """Mostra os componentes informados pelo Ergon, sem somar encargos duas vezes."""
        campos = [c for c in df if c.startswith("PATRONAL_")]
        totais = df[campos].sum(min_count=1).dropna()
        metricas = {}
        for campo, nome in (("VALOR_TOTAL", "Total da folha"), ("VALOR_A_EMPENHAR", "Valor a empenhar")):
            if campo in df and df[campo].notna().any():
                metricas[nome] = df[campo].sum()
        if not totais.empty:
            metricas["Encargos patronais"] = totais.sum()
        if metricas:
            for coluna, (nome, valor) in zip(st.columns(len(metricas)), metricas.items()):
                coluna.metric(nome, formatar_numero_completo(valor))
        if "CARGO" in df and "VALOR_TOTAL" in df:
            ranking = ranking_cargos(df)
            if not ranking.empty:
                st.markdown("#### Maiores valores por cargo")
                st.caption("Ordem pelo maior lançamento de VALOR_TOTAL, incluindo encargos. O total soma todos os lançamentos do cargo.")
                limite = st.selectbox("Quantidade de cargos", ["10", "20", "50", "Todos"], key="limite_cargos")
                if limite != "Todos":
                    ranking = ranking.head(int(limite))
                exibicao = ranking.copy()
                for campo in ("MAIOR_VALOR", "TOTAL_CUSTO"):
                    exibicao[campo] = exibicao[campo].map(formatar_numero_completo)
                st.dataframe(exibicao.rename(columns=rotulo), hide_index=True, use_container_width=True)
                a, b = st.columns(2)
                with a:
                    MainPage._baixar_pdf(ranking, "Maiores lançamentos por cargo", "ranking_cargos")
                with b:
                    st.download_button("Baixar Excel", ReportService._excel_folha(ranking),
                                       "ranking_cargos.xlsx", use_container_width=True)
        if not totais.empty:
            st.markdown("#### Composição dos encargos patronais")
            st.dataframe(pd.DataFrame({"Componente": totais.index,
                                      "Valor": totais.map(formatar_numero_completo).values}),
                         use_container_width=True, hide_index=True)
        grupos = [c for c in ("MES_ANO_FOLHA", "NUM_FOLHA", "TIPO_FOLHA") if c in df]
        if "VALOR_TOTAL" in df:
            st.markdown("#### Valores por competência e folha")
            resumo = df.groupby(grupos, dropna=False)["VALOR_TOTAL"].agg(["size", "sum"]).reset_index()
            resumo["sum"] = resumo["sum"].map(formatar_numero_completo)
            st.dataframe(resumo.rename(columns={"size": "Lançamentos", "sum": "Total",
                         "MES_ANO_FOLHA": "Competência", "NUM_FOLHA": "Nº", "TIPO_FOLHA": "Tipo"}),
                         hide_index=True, use_container_width=True)

    def _render_analise_pessoal_tab(self):
        """Renderiza a aba de Análise Pessoal com filtros do dashboard"""
        st.markdown("## 👥 Análise Pessoal")

        df = st.session_state.df_completo

        # ===== FILTROS DO DASHBOARD =====
        df_filtrado = self._render_filtros_dashboard(df, sufixo_key="_pessoal")

        if df_filtrado.empty:
            st.warning("⚠️ Nenhum registro encontrado com os filtros selecionados.")
            return


        col1, col2 = st.columns(2)

        with col1:
            # Distribuição por Faixa Etária
            if 'FAIXA ETARIA' in df_filtrado.columns:
                st.markdown("#### 👤 Distribuição por Faixa Etária")
                faixa_counts = df_filtrado['FAIXA ETARIA'].value_counts().reset_index()
                faixa_counts.columns = ['Faixa Etária', 'Quantidade']

                if not faixa_counts.empty:
                    self.ui.grafico_barras(
                        faixa_counts,
                        x='Faixa Etária',
                        y='Quantidade',
                        titulo='',
                        cor='#1E88E5',
                        mostrar_rotulos=True
                    )

                    # Mostrar detalhes
                    total = faixa_counts['Quantidade'].sum()
                    for _, row in faixa_counts.iterrows():
                        perc = (row['Quantidade'] / total * 100) if total > 0 else 0
                        st.caption(f"{row['Faixa Etária']}: {quantidade_br(row['Quantidade'])} ({percentual_br(perc)})")
            else:
                st.info("Dados de faixa etária não disponíveis")

        with col2:
            # Servidores Idosos
            if 'SERVIDOR IDOSO' in df_filtrado.columns:
                st.markdown("#### 👴 Servidores Idosos")
                idoso_counts = df_filtrado['SERVIDOR IDOSO'].value_counts().reset_index()
                idoso_counts.columns = ['Idoso', 'Quantidade']

                if not idoso_counts.empty:
                    cores = ['#28a745' if x == 'NAO' else '#dc3545' for x in idoso_counts['Idoso']]

                    self.ui.grafico_pizza(
                        idoso_counts,
                        names='Idoso',
                        values='Quantidade',
                        titulo='',
                        colors=cores,
                        mostrar_rotulos=True
                    )

                    total = idoso_counts['Quantidade'].sum()
                    for _, row in idoso_counts.iterrows():
                        perc = (row['Quantidade'] / total * 100) if total > 0 else 0
                        st.caption(f"{row['Idoso']}: {quantidade_br(row['Quantidade'])} ({percentual_br(perc)})")
            else:
                st.info("Dados de servidores idosos não disponíveis")

    # ==================== ANÁLISE FINANCEIRA ====================

    def _render_analise_financeira_tab(self):
        """Renderiza a aba de Análise Financeira com filtros do dashboard"""
        st.markdown("## 💰 Análise Financeira")

        df = st.session_state.df_completo

        # ===== FILTROS DO DASHBOARD =====
        df_filtrado = self._render_filtros_dashboard(df, sufixo_key="_financeira")

        if df_filtrado.empty:
            st.warning("⚠️ Nenhum registro encontrado com os filtros selecionados.")
            return

        if "MES_ANO_FOLHA" in df_filtrado:
            self._folha_financeira(df_filtrado)
            return

        col1, col2 = st.columns(2)

        with col1:
            # Situação Salarial
            if 'SITUACAO SALARIAL' in df_filtrado.columns:
                st.markdown("#### 📊 Situação Salarial")
                situacao_counts = df_filtrado['SITUACAO SALARIAL'].value_counts().reset_index()
                situacao_counts.columns = ['Situação', 'Quantidade']

                if not situacao_counts.empty:
                    cores = {
                        'DENTRO DO LIMITE': '#28a745',
                        'ABAIXO DO MINIMO': '#dc3545',
                        'ACIMA DO TETO': '#ffc107',
                        'SEM INFORMACAO': '#6c757d'
                    }
                    color_list = [cores.get(s, '#6c757d') for s in situacao_counts['Situação']]
                    self.ui.grafico_donut(
                        situacao_counts,
                        names='Situação',
                        values='Quantidade',
                        titulo='',
                        colors=color_list,
                        mostrar_rotulos=True
                    )

                    total = situacao_counts['Quantidade'].sum()
                    for _, row in situacao_counts.iterrows():
                        perc = (row['Quantidade'] / total * 100) if total > 0 else 0
                        st.caption(f"{row['Situação']}: {quantidade_br(row['Quantidade'])} ({percentual_br(perc)})")
            else:
                st.info("Dados de situação salarial não disponíveis")

        with col2:
            # Faixa Salarial
            if 'FAIXA SALARIAL' in df_filtrado.columns:
                st.markdown("#### 💰 Distribuição por Faixa Salarial")
                salario_counts = df_filtrado['FAIXA SALARIAL'].value_counts().reset_index()
                salario_counts.columns = ['Faixa Salarial', 'Quantidade']

                if not salario_counts.empty:
                    self.ui.grafico_barras(
                        salario_counts,
                        x='Faixa Salarial',
                        y='Quantidade',
                        titulo='',
                        cor='#28a745',
                        mostrar_rotulos=True
                    )

                    total = salario_counts['Quantidade'].sum()
                    for _, row in salario_counts.iterrows():
                        perc = (row['Quantidade'] / total * 100) if total > 0 else 0
                        st.caption(f"{row['Faixa Salarial']}: {quantidade_br(row['Quantidade'])} ({percentual_br(perc)})")
            else:
                st.info("Dados de faixa salarial não disponíveis")

    # ==================== UPLOAD ====================

    def _render_upload_section(self):
        """Renderiza seção de upload"""
        st.markdown("### 📤 Upload dos Arquivos")
        st.markdown("Faça o upload dos dois arquivos para iniciar o processamento.")

        col1, col2 = st.columns(2)

        with col1:
            file_ergon = self.ui.file_upload_section(
                "📄 Ergon — folha de pagamento ou cadastro de ativos",
                "ergon",
                icone="📄"
            )

        with col2:
            file_apoio = self.ui.file_upload_section(
                "📋 Planilha de Apoio",
                "apoio",
                icone="📋"
            )

        tipo = st.radio(
            "Referência do relatório (opcional)",
            ["Usar dados do arquivo", "Folha de pagamento", "Relatório de ativos"],
            horizontal=True, key="referencia_tipo",
        )
        referencia = None
        if tipo == "Folha de pagamento":
            referencia = st.text_input("Competência da folha (MM/AAAA)", placeholder="11/2026",
                                       key="referencia_mes").strip()
        elif tipo == "Relatório de ativos":
            referencia = st.date_input("Data do relatório de ativos", value=None, format="DD/MM/YYYY",
                                       min_value=datetime.date(1900, 1, 1), key="referencia_data")
        if file_ergon is not None and file_apoio is not None:
            col1, col2, col3 = st.columns([1, 2, 1])
            with col2:
                if st.button("🚀 Processar Arquivos", use_container_width=True):
                    self._processar_arquivos(file_ergon, file_apoio, referencia)

    @staticmethod
    def _limpar_lote() -> None:
        for chave in list(st.session_state):
            if chave.startswith(("df_", "modo_relatorio_", "vac_")) or chave in ("info", "colunas_selecionadas", "bata_global"):
                del st.session_state[chave]
        st.session_state.processado = False

    @staticmethod
    def _referencia_upload(df: pd.DataFrame, valor: str | datetime.date | None) -> str | None:
        """Confere a referência declarada sem substituir a competência dos lançamentos."""
        if not valor:
            return None
        folha = "MES_ANO_FOLHA" in df
        if isinstance(valor, datetime.date):
            if folha:
                raise ValueError("O arquivo é uma folha. Informe a competência ou use os dados do arquivo.")
            return f"Data do relatório de ativos: {valor:%d/%m/%Y}"
        if not folha:
            raise ValueError("O arquivo é de ativos. Informe a data do relatório ou use os dados do arquivo.")
        try:
            mes = datetime.datetime.strptime(valor, "%m/%Y")
        except ValueError as erro:
            raise ValueError("Informe uma competência válida no formato MM/AAAA. Exemplo: 11/2026.") from erro
        datas = pd.to_datetime(df["MES_ANO_FOLHA"], format="mixed", dayfirst=True, errors="coerce")
        meses = datas.dropna().dt.strftime("%m/%Y").unique()
        if any(m != mes.strftime("%m/%Y") for m in meses):
            raise ValueError("A competência informada diverge da planilha. Confira o mês ou use os dados do arquivo.")
        return f"Competência da folha: {mes:%m/%Y}"

    def _processar_arquivos(self, file_ergon, file_apoio, referencia=None):
        """Processa os arquivos carregados"""
        try:
            st.session_state.colunas_selecionadas = []

            with st.spinner('📖 Lendo arquivos...'):
                df_ergon = self.file_handler.ler_arquivo(file_ergon)
                df_apoio = self.file_handler.ler_arquivo(file_apoio)

            try:
                rotulo = self._referencia_upload(df_ergon, referencia)
            except ValueError as erro:
                st.error(str(erro))
                return

            with st.spinner('⚙️ Processando dados...'):
                resultado = self.ergon_service.processar_dados(df_ergon, df_apoio)

                if resultado is not None:
                    df_completo = resultado.df
                    info = resultado.info
                    info["referencia"] = rotulo
                    st.session_state.df_completo = df_completo
                    st.session_state.df_filtrado = df_completo.copy()
                    st.session_state.df_resultado = df_completo.copy()
                    st.session_state.info = info
                    st.session_state.processado = True

                    self.ui.info_box("✅ Processamento concluído com sucesso!", "success")
                    st.rerun()

        except Exception as erro:
            self._limpar_lote()
            logging.getLogger(__name__).error("Lote rejeitado (%s)", type(erro).__name__)
            if isinstance(erro, ValueError) and str(erro).startswith("Erro no processamento:"):
                st.text(str(erro))
            else:
                st.error("Não foi possível importar o lote. Confira o formato e as colunas dos arquivos.")

    # ==================== DADOS ====================

    def _render_data_tab(self):
        """Renderiza a aba de dados"""
        st.markdown("### 📊 Visualização dos Dados")

        df = st.session_state.df_completo

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Total de Registros", f"{quantidade_br(len(df))}")
        with col2:
            st.metric("Total de Colunas", len(df.columns))
        with col3:
            st.metric("Memória Estimada", f"{df.memory_usage(deep=True).sum() / 1024 / 1024:.2f} MB")

        with st.expander("👁️ Visualizar Dados Completos", expanded=True):
            st.dataframe(df, use_container_width=True, height=400)

        with st.expander("📊 Estatísticas das Colunas"):
            st.dataframe(df.describe(include='all'), use_container_width=True)


    # ==================== FILTROS ====================

    def _render_filters_tab(self):
        """Renderiza a aba de filtros"""
        st.markdown("### 🔍 Filtros e Seleção de Colunas")

        self._render_duplicate_removal()

        st.markdown("---")

        self._filtro_vacancia("_colunas")
        df_filtrado = self.ui.filter_section(st.session_state.df_completo)
        st.session_state.df_filtrado = df_filtrado

        st.markdown("---")

        colunas_disponiveis = list(df_filtrado.columns)

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            if st.button("✅ Selecionar Todas", use_container_width=True):
                st.session_state.colunas_selecionadas = colunas_disponiveis.copy()
                st.rerun()
        with col2:
            if st.button("📋 Principais", use_container_width=True):
                principais = ["CARGO", "CARGO ORIGINAL", "ORIGEM DO CARGO", BATA, 'ORDEM', 'NUMERO FUNCIONAL', 'NOME', 'LOTACAO', 'SETOR', 'VINCULO',
                             'IDADE', 'FAIXA ETARIA', 'SERVIDOR IDOSO']
                if "MES_ANO_FOLHA" in df_filtrado:
                    principais.extend(["MES_ANO_FOLHA", "NUM_FOLHA", "TIPO_FOLHA", "SITUAÇÃO DO SETOR", "VALOR_TOTAL"])
                st.session_state.colunas_selecionadas = [
                    col for col in principais if col in colunas_disponiveis
                ]
                st.rerun()
        with col3:
            if st.button("💰 Financeiras" if "MES_ANO_FOLHA" in df_filtrado else "💰 Salariais", use_container_width=True):
                salariais = ['ORDEM', 'NUMERO FUNCIONAL', 'NOME', 'VINCULO', 'VALOR NIVEL/REF',
                            'VALOR_SIMBOLO', 'VALOR NIVEL/REF - com teto', 'FAIXA SALARIAL',
                            'SITUACAO SALARIAL']
                if "MES_ANO_FOLHA" in df_filtrado:
                    salariais = ["ORDEM", "MES_ANO_FOLHA", "NUM_FOLHA", "TIPO_FOLHA", "NUMERO FUNCIONAL",
                                 "NOME", "VINCULO", "SETOR", "SITUAÇÃO DO SETOR", "VALOR_TOTAL",
                                 "VALOR_A_EMPENHAR", *[c for c in df_filtrado if c.startswith("PATRONAL_")]]
                salariais.extend(["CARGO", BATA])
                st.session_state.colunas_selecionadas = [
                    col for col in salariais if col in colunas_disponiveis
                ]
                st.rerun()
        with col4:
            if st.button("🔄 Limpar", use_container_width=True):
                st.session_state.colunas_selecionadas = []
                st.rerun()

        st.markdown("---")

        selecionadas = self.ui.column_selector(
            colunas_disponiveis,
            st.session_state.colunas_selecionadas
        )
        st.session_state.colunas_selecionadas = selecionadas

        if selecionadas:
            st.markdown("---")
            selecionadas = self.ui.column_reorder(selecionadas)
            st.session_state.colunas_selecionadas = selecionadas

            if selecionadas:
                st.session_state.df_resultado = df_filtrado[selecionadas].copy()
            else:
                st.session_state.df_resultado = pd.DataFrame()

    def _render_duplicate_removal(self):
        """Renderiza seção de remoção de duplicatas"""
        df = st.session_state.df_completo
        total_duplicatas = self.validator.contar_duplicatas(df)

        col1, col2, col3 = st.columns([2, 1, 2])
        with col1:
            st.markdown("### 🔄 Remover Duplicatas")
            st.caption("Compara todas as colunas, exceto ORDEM. Confira se as repetições são lançamentos legítimos antes de remover.")
        with col2:
            if total_duplicatas > 0:
                st.markdown(f"<span class='badge badge-red'>⚠️ {total_duplicatas} duplicatas</span>", unsafe_allow_html=True)
            else:
                st.markdown("<span class='badge badge-green'>✅ Nenhuma duplicata</span>", unsafe_allow_html=True)
        with col3:
            if total_duplicatas > 0:
                if st.button("🗑️ Remover Duplicatas", use_container_width=True):
                    df_limpo = self.validator.remover_duplicatas(df)
                    total_removidas = len(df) - len(df_limpo)

                    for chave in list(st.session_state):
                        if chave.startswith("df_relatorio_"):
                            st.session_state[chave] = None
                    st.session_state.info["total_registros"] = len(df_limpo)
                    origem = st.session_state.df_origem
                    fora = origem.loc[~origem.index.isin(df.index)]
                    # A remoção manual afeta apenas o grupo em análise.
                    mantidas = df.loc[~df.drop(columns="ORDEM", errors="ignore").duplicated()]
                    st.session_state.df_origem = pd.concat([fora, mantidas]).sort_index()
                    st.session_state.df_origem["ORDEM"] = range(1, len(st.session_state.df_origem) + 1)
                    st.session_state.df_completo = st.session_state.df_origem.loc[mantidas.index]
                    st.session_state.df_filtrado = df_limpo.copy()
                    st.session_state.df_resultado = df_limpo.copy()

                    self.ui.info_box(f"✅ {total_removidas} linhas duplicadas removidas com sucesso!", "success")
                    st.rerun()

    # ==================== EXPORTAR ====================

    def _render_export_tab(self):
        """Renderiza a aba de exportação"""
        st.markdown("### 📥 Exportar Dados")

        if st.session_state.df_resultado.empty:
            self.ui.info_box("⚠️ Selecione pelo menos uma coluna na aba 'Filtros & Colunas' para exportar.", "warning")
            return

        self.ui.info_box("💡 Clique no botão abaixo para baixar o arquivo processado em formato Excel", "info")

        nome_relatorio = st.text_input(
            "📝 Nome do relatório",
            value="Relatorio Tratado",
            help="Digite um nome para identificar o relatório"
        )

        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            with st.spinner('Preparando arquivo para download...'):
                excel_data = self.formatter.formatar_excel(
                    st.session_state.df_resultado,
                    nome_relatorio
                )

                st.download_button(
                    label="📥 Baixar Arquivo Excel",
                    data=excel_data,
                    file_name=f"{nome_relatorio}_{datetime.datetime.now().strftime('%d-%m-%Y_%H-%M')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True
                )

        if st.button("Preparar PDF dos dados selecionados"):
            self._baixar_pdf(st.session_state.df_resultado, nome_relatorio, "dados_selecionados", False)
        with st.expander("👁️ Visualizar Dados Selecionados"):
            st.dataframe(st.session_state.df_resultado, use_container_width=True, height=400)

            if st.checkbox("📊 Ver Estatísticas"):
                st.dataframe(st.session_state.df_resultado.describe(include='all'), use_container_width=True)

    # ==================== HOSPITAIS ====================

    @staticmethod
    def _tabela_relatorio(dados: pd.DataFrame) -> None:
        """Usa títulos curtos na tela e mantém as colunas originais para o Excel."""
        tabela = dados.copy()
        nomes = {"CARGO": "Cargo", "HOSPITAL": "Hospital", "SUPERINTENDENCIA": "Superintendência"}
        for campo, titulo in (("PATRONAL", "Encargos patronais"), ("A_EMPENHAR", "Valor a empenhar")):
            if campo in tabela:
                nomes[campo] = titulo
                tabela[campo] = tabela[campo].map(formatar_numero_completo)
        for grupo, nome in (("CONTRATADO", "Contratados"), ("EFETIVO", "Efetivos"),
                            ("COMISSIONADO", "Comissionados"), ("TOTAL", "Total")):
            qtd, custo = f"{grupo}_QTD", f"{grupo}_CUSTO"
            if qtd not in tabela:
                continue
            nomes[qtd] = f"{nome} · registros" if grupo != "TOTAL" else "Total de registros"
            nomes[custo] = f"{nome} · custo" if grupo != "TOTAL" else "Custo total"
            tabela[custo] = tabela[custo].map(formatar_numero_completo)
            tabela[qtd] = tabela[qtd].map(quantidade_br)
        st.dataframe(tabela.rename(columns=nomes), use_container_width=True, hide_index=True)

    @staticmethod
    def _modo_relatorio(prefixo: str) -> str | None:
        """Mantém apenas os botões em colunas. O resultado usa a largura da página."""
        esquerda, direita = st.columns(2)
        chave = f"modo_relatorio_{prefixo}"
        if esquerda.button("📊 Detalhado (por cargo)", use_container_width=True, key=f"{prefixo}_detalhado"):
            st.session_state[chave] = "detalhado"
        if direita.button("📊 Resumido (apenas totais)", use_container_width=True, key=f"{prefixo}_resumido"):
            st.session_state[chave] = "resumido"
        return st.session_state.get(chave)

    def _render_hospital_tab(self):
        """Renderiza a aba de hospitais com filtros do dashboard"""
        st.markdown("### 🏥 Relatório de Custo por Hospital")

        if st.session_state.df_completo is not None:
            df = st.session_state.df_completo

            # ===== FILTROS DO DASHBOARD =====
            df_filtrado = self._render_filtros_dashboard(df, sufixo_key="_hosp")

            if df_filtrado.empty:
                st.warning("⚠️ Nenhum registro encontrado com os filtros selecionados.")
                return

            tem_hospitais = self.validator.tem_hospitais(df_filtrado)

            if tem_hospitais:
                batas = por_bata(df_filtrado, coluna_custo(df_filtrado))
                if batas is not None:
                    st.markdown("#### Servidores e custos por hospital e tipo de bata")
                    st.caption(batas.attrs["nota"])
                    exibicao = batas.copy()
                    nomes = {"HOSPITAL": "Hospital"}
                    for grupo, nome in GRUPOS.items():
                        qtd, custo = grupo + "_QTD", grupo + "_CUSTO"
                        if qtd not in exibicao:
                            continue
                        nomes[qtd] = "Total de servidores" if grupo == "GERAL" else nome + " · servidores"
                        nomes[custo] = "Custo total" if grupo == "GERAL" else nome + " · custo"
                        exibicao[custo] = exibicao[custo].map(formatar_numero_completo)
                        exibicao[qtd] = exibicao[qtd].map(quantidade_br)
                    st.dataframe(exibicao.rename(columns=nomes), hide_index=True, use_container_width=True,
                                 height=min(710, 40 + 35 * len(exibicao)))
                self.ui.info_box(
                    "💡 Escolha o tipo de relatório:",
                    "info"
                )

                modo = self._modo_relatorio("hosp")
                if modo:
                    with st.spinner("Gerando relatório..."):
                        if modo == "detalhado":
                            tabela = self.report_service.gerar_relatorio_hospitais(df_filtrado)
                            exibir = self._render_hospital_report_detail
                        else:
                            tabela = self.report_service.gerar_relatorio_hospitais_resumido(df_filtrado)
                            exibir = self._render_hospital_report_detail_resumido
                    if tabela is None:
                        st.warning("Sem dados compatíveis com este relatório e os filtros atuais.")
                    else:
                        total = tabela["HOSPITAL"].nunique() if modo == "detalhado" else len(tabela) - 1
                        st.success(f"Relatório {modo} · {total} hospitais")
                        exibir(tabela, batas)

            else:
                self.ui.info_box("⚠️ Nenhum hospital encontrado nos dados (após filtros).", "warning")
        else:
            self.ui.info_box("⚠️ Processe os dados primeiro para gerar o relatório.", "warning")

    def _render_hospital_report_detail(self, df_relatorio: pd.DataFrame, batas=None):
        """Renderiza detalhes do relatório de hospitais"""
        with st.expander("Registros e custos por hospital e cargo", expanded=True):
            hospitais = df_relatorio['HOSPITAL'].unique()

            for hospital in hospitais:
                st.markdown(f"### 🏥 {hospital}")
                df_hospital = df_relatorio[df_relatorio['HOSPITAL'] == hospital].drop('HOSPITAL', axis=1)

                self._tabela_relatorio(df_hospital)
                st.markdown("---")

        with st.spinner('Preparando download...'):
            excel_data = self.report_service.salvar_relatorio_hospitais(df_relatorio, batas)
            esquerda, direita = st.columns(2)
            with esquerda:
                self._baixar_pdf(df_relatorio, "Registros e custos por hospital e cargo", "hospitais", batas=batas)
            with direita:
                st.download_button("Baixar Excel", excel_data, "hospitais.xlsx",
                                   key="xlsx_hospitais", use_container_width=True)

    def _render_hospital_report_detail_resumido(self, df_relatorio: pd.DataFrame, batas=None):
        """Renderiza detalhes do relatório resumido de hospitais"""
        with st.expander("Registros e custos por hospital", expanded=True):
            self._tabela_relatorio(df_relatorio)

            st.markdown("#### 📊 Distribuição de Custos por Hospital")
            df_grafico = df_relatorio[df_relatorio['HOSPITAL'] != 'TOTAL GERAL'].copy()
            if not df_grafico.empty:
                self.ui.grafico_barras_horizontais(
                    df_grafico,
                    x='HOSPITAL',
                    y='TOTAL_CUSTO',
                    titulo='',
                    cor='#1E88E5',
                    mostrar_rotulos=True
                )

        with st.spinner('Preparando download...'):
            excel_data = self.report_service.salvar_relatorio_hospitais_resumido(df_relatorio, batas)
            esquerda, direita = st.columns(2)
            with esquerda:
                self._baixar_pdf(df_relatorio, "Registros e custos por hospital", "hospitais_resumido", batas=batas)
            with direita:
                st.download_button("Baixar Excel", excel_data, "hospitais_resumido.xlsx",
                                   key="xlsx_hospitais_resumido", use_container_width=True)

    def _render_superintendencia_tab(self):
        """Renderiza a aba de superintendências com filtros do dashboard"""
        st.markdown("### 🏛️ Relatório de Custo por Superintendência")

        if st.session_state.df_completo is not None:
            df = st.session_state.df_completo

            # ===== FILTROS DO DASHBOARD =====
            df_filtrado = self._render_filtros_dashboard(df, sufixo_key="_super")

            if df_filtrado.empty:
                st.warning("⚠️ Nenhum registro encontrado com os filtros selecionados.")
                return

            tem_superintendencias = 'SUPERINTENDENCIA' in df_filtrado.columns and df_filtrado['SUPERINTENDENCIA'].notna().any()

            if tem_superintendencias:
                self.ui.info_box(
                    "💡 Escolha o tipo de relatório:",
                    "info"
                )

                modo = self._modo_relatorio("super")
                if modo:
                    with st.spinner("Gerando relatório..."):
                        if modo == "detalhado":
                            tabela = self.report_service.gerar_relatorio_superintendencias(df_filtrado)
                            exibir = self._render_superintendencia_report_detail
                        else:
                            tabela = self.report_service.gerar_relatorio_superintendencias_resumido(df_filtrado)
                            exibir = self._render_superintendencia_report_detail_resumido
                    if tabela is None:
                        st.warning("Sem dados compatíveis com este relatório e os filtros atuais.")
                    else:
                        total = tabela["SUPERINTENDENCIA"].nunique() if modo == "detalhado" else len(tabela) - 1
                        st.success(f"Relatório {modo} · {total} superintendências")
                        exibir(tabela)

            else:
                self.ui.info_box("⚠️ Nenhuma superintendência encontrada nos dados (após filtros).", "warning")
        else:
            self.ui.info_box("⚠️ Processe os dados primeiro para gerar o relatório.", "warning")

    def _render_superintendencia_report_detail(self, df_relatorio: pd.DataFrame):
        """Renderiza detalhes do relatório de superintendências"""
        with st.expander("Registros e custos por superintendência e cargo", expanded=True):
            superintendencias = df_relatorio['SUPERINTENDENCIA'].unique()

            for superintendencia in superintendencias:
                st.markdown(f"### 🏛️ {superintendencia}")
                df_super = df_relatorio[df_relatorio['SUPERINTENDENCIA'] == superintendencia].drop('SUPERINTENDENCIA', axis=1)

                self._tabela_relatorio(df_super)
                st.markdown("---")

        with st.spinner('Preparando download...'):
            excel_data = self.report_service.salvar_relatorio_superintendencias(df_relatorio)
            esquerda, direita = st.columns(2)
            with esquerda:
                self._baixar_pdf(df_relatorio, "Registros e custos por superintendência e cargo", "superintendencias")
            with direita:
                st.download_button("Baixar Excel", excel_data, "superintendencias.xlsx",
                                   key="xlsx_superintendencias", use_container_width=True)

    def _render_superintendencia_report_detail_resumido(self, df_relatorio: pd.DataFrame):
        """Renderiza detalhes do relatório resumido de superintendências"""
        with st.expander("Registros e custos por superintendência", expanded=True):
            self._tabela_relatorio(df_relatorio)

            st.markdown("#### 📊 Distribuição de Custos por Superintendência")
            df_grafico = df_relatorio[df_relatorio['SUPERINTENDENCIA'] != 'TOTAL GERAL'].copy()
            if not df_grafico.empty:
                self.ui.grafico_barras_horizontais(
                    df_grafico,
                    x='SUPERINTENDENCIA',
                    y='TOTAL_CUSTO',
                    titulo='',
                    cor='#7b1fa2',
                    mostrar_rotulos=True
                )

        with st.spinner('Preparando download...'):
            excel_data = self.report_service.salvar_relatorio_superintendencias_resumido(df_relatorio)
            esquerda, direita = st.columns(2)
            with esquerda:
                self._baixar_pdf(df_relatorio, "Registros e custos por superintendência", "superintendencias_resumido")
            with direita:
                st.download_button("Baixar Excel", excel_data, "superintendencias_resumido.xlsx",
                                   key="xlsx_superintendencias_resumido", use_container_width=True)

    def _render_footer(self):
        """Renderiza rodapé"""
        st.markdown("""
        <div class="footer">
            Desenvolvido pela Gerência de Planejamento e Dimensionamento da Força de Trabalho na Saúde<br>
            Fonte: Sistema de Gestão de Recursos Humanos e Folha de Pagamento Ergon
        </div>
        """, unsafe_allow_html=True)

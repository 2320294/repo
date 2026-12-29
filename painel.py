import streamlit as st

from versao import VERSAO_SISTEMA

from database import (
    buscar_projeto,
    salvar_dados_projeto,
    converter_dxf_do_supabase
)

from quadro_cargas import (
    renderizar_edicao_cargas,
    renderizar_tabela_consolidada
)

from qdc import (
    renderizar_qdc
)

from interruptores import (
    renderizar_interruptores
)

from tomadas_altas import (
    renderizar_tomadas_altas,
    CHAVE_CONFIG as CHAVE_TOMADAS_ALTAS
)

from materiais import (
    renderizar_materiais
)

from parametros_projeto import (
    renderizar_parametros_projeto
)

from concessionarias import (
    CHAVE_PARAMETROS_REDE,
    normalizar_parametros_rede, contexto_resultados_rede, limpar_resultados_contexto
)

from demanda_qdc import (
    calcular_demanda_qdc
)

from protecao_alimentador import dimensionar_alimentador_geral

from upload_cad import (
    renderizar_upload_dxf,
    renderizar_salvar_e_gerar_cad,
    calcular_rotas_antes_do_dxf
)


from exportacoes import (
    gerar_excel_projeto
)


from guia_importacao import renderizar_guia_preparacao_planta
from visualizacao_3d import renderizar_visualizacao_3d, ler_snapshot
from database import carregar_modelo_3d

def _chave_projeto(
    sufixo
):
    """
    Estado temporário isolado por projeto.
    Permite navegar entre as etapas sem perder alterações ainda não salvas.
    """
    projeto = str(
        st.session_state.get(
            "projeto_ativo",
            "SEM_PROJETO"
        )
    )

    return (
        "fase8_16_"
        f"{projeto}_"
        f"{sufixo}"
    )


def _inicializar_cache_etapas(
    dados_ambientes,
    config_salva,
    local_qdc_salvo,
    tensao_projeto_salva,
    pe_direito_salvo
):
    chave_tabela = _chave_projeto(
        "tabela_editada"
    )
    chave_config = _chave_projeto(
        "config_eletrica"
    )
    chave_qdc = _chave_projeto(
        "local_qdc"
    )
    chave_parametros = _chave_projeto(
        "parametros"
    )

    if chave_tabela not in st.session_state:
        st.session_state[
            chave_tabela
        ] = list(
            dados_ambientes
            or []
        )
    elif (
        not st.session_state.get(chave_tabela)
        and dados_ambientes
    ):
        # Fase 13.6 Rev.242 — recuperação defensiva para projeto novo:
        # se a sessão criou a tabela vazia antes do primeiro upload, mas o
        # Supabase já possui os ambientes/cargas processados, hidrata o cache
        # local em vez de manter a Etapa 2 vazia.
        st.session_state[chave_tabela] = list(dados_ambientes)

    if chave_config not in st.session_state:
        st.session_state[
            chave_config
        ] = dict(
            config_salva
            or {}
        )

    if chave_qdc not in st.session_state:
        st.session_state[
            chave_qdc
        ] = local_qdc_salvo

    if chave_parametros not in st.session_state:
        try:
            tensao = int(
                tensao_projeto_salva
                if tensao_projeto_salva is not None
                else 110
            )
        except Exception:
            tensao = 110

        try:
            pe = float(
                pe_direito_salvo
                if pe_direito_salvo is not None
                else 2.80
            )
        except Exception:
            pe = 2.80

        st.session_state[
            chave_parametros
        ] = {
            "tensao_projeto":
                tensao,
            "pe_direito":
                pe,
            "parametros_rede":
                normalizar_parametros_rede(
                    (
                        config_salva
                        or {}
                    ).get(
                        CHAVE_PARAMETROS_REDE,
                        {}
                    )
                )
        }

    return (
        chave_tabela,
        chave_config,
        chave_qdc,
        chave_parametros
    )


from tema_sistema import (
    container_botoes_navegacao,
    icone_etapa,
    menu_recolhido,
    rotulo_etapa,
)


def _snapshot_3d_projeto():
    """Dados da 3D salvos na geração do projeto (abertos pelo QR Code do PDF).

    Lidos do banco uma única vez por projeto/sessão. Devolve None se o projeto
    ainda não tem esses dados (gere o projeto uma vez para criá-los).
    """
    projeto = st.session_state.get("projeto_ativo")
    email = st.session_state.get("user_email")
    if not projeto or not email:
        return None
    cache = st.session_state.get("_modelo_3d_cache")
    if cache and cache.get("projeto") == projeto and cache.get("email") == email:
        return cache.get("modelo")
    modelo = None
    try:
        b64 = carregar_modelo_3d(email, projeto)
        modelo = ler_snapshot(b64) if b64 else None
    except Exception:
        modelo = None
    st.session_state["_modelo_3d_cache"] = {"email": email, "projeto": projeto, "modelo": modelo}
    return modelo


def _navegacao_etapas():
    etapas = [
        "⚙️ Parâmetros",
        "📊 Cargas",
        "⚡ QDC",
        "💡 Interruptores",
        "🔌 Tomadas Altas",
        "📦 Materiais",
        "📐 Gerar Projeto",
    ]

    # A Etapa 8 só existe na navegação depois da geração efetiva
    # do CAD desta versão e para o projeto atualmente selecionado.
    cad_3d_disponivel = bool(
        st.session_state.get("cad_gerado_bytes")
        and st.session_state.get("cad_gerado_projeto")
            == st.session_state.get("projeto_ativo")
        and st.session_state.get("cad_gerado_versao")
            == VERSAO_SISTEMA
        and st.session_state.get("cad_gerado_assinatura")
    )
    # 13.6.377: a Etapa 8 também fica disponível quando o projeto já tem os dados
    # da 3D salvos (ex.: aberto pelo QR Code do PDF numa sessão nova).
    if cad_3d_disponivel or _snapshot_3d_projeto() is not None:
        etapas.append("🧊 Visualização 3D")

    chave = _chave_projeto(
        "etapa_ativa"
    )

    if (
        chave not in st.session_state
        or st.session_state.get(chave) not in etapas
    ):
        st.session_state[chave] = etapas[0]

    # 13.6.377 — a navegação por etapas fica no menu lateral
    # (container reservado em app.py), com um botão por etapa. A etapa
    # ativa continua guardada na mesma chave de estado. Sem o container,
    # mantém o comportamento anterior (radio horizontal na página).
    destino = st.session_state.get("_ae_nav_container")

    if destino is not None:
        def _selecionar_etapa(nome_etapa):
            st.session_state[chave] = nome_etapa

        etapa = st.session_state[chave]

        recolhido = menu_recolhido()

        with destino:
            if not recolhido:
                st.markdown(
                    '<div class="ae-secao">Etapas do projeto</div>',
                    unsafe_allow_html=True
                )
            with container_botoes_navegacao():
                for i, nome_etapa in enumerate(etapas):
                    st.button(
                        rotulo_etapa(nome_etapa),
                        icon=icone_etapa(nome_etapa),
                        key=f"ae_nav_btn_{i}",
                        # balão (dica) somente com o menu recolhido
                        help=(
                            rotulo_etapa(nome_etapa)
                            if recolhido
                            else None
                        ),
                        use_container_width=True,
                        type=(
                            "primary"
                            if nome_etapa == etapa
                            else "secondary"
                        ),
                        on_click=_selecionar_etapa,
                        args=(nome_etapa,)
                    )
            if not recolhido:
                st.caption(
                    f"Etapa {etapas.index(etapa) + 1} de {len(etapas)}"
                )
        return etapa

    etapa = st.radio(
        "Etapas do projeto",
        etapas,
        horizontal=True,
        key=chave,
        label_visibility="collapsed"
    )

    indice = (
        etapas.index(
            etapa
        )
        + 1
    )

    st.caption(
        f"Etapa {indice} de {len(etapas)}"
    )

    return etapa


def _garantir_dimensionamento_fisico(
    dxf_bytes,
    tabela_editada,
    local_qdc,
    config_atual,
    parametros_projeto
):
    """
    Fase 13.6 Rev.124:
    cálculo compartilhado pelas páginas Dimensionamento, Eletrodutos
    e Materiais. O cache também considera método B1/B2 e temperatura.
    """
    if not dxf_bytes or not local_qdc:
        return None

    rotulo_metodo = str(
        st.session_state.get(
            "fase12_1_metodo_instalacao_rotulo",
            "B1 — Condutores isolados em eletroduto embutido na parede"
        )
        or "B1"
    )

    metodo = (
        "B2"
        if rotulo_metodo.upper().startswith("B2")
        else "B1"
    )

    temperatura = int(
        st.session_state.get(
            "fase12_1_temperatura_ambiente",
            30
        )
        or 30
    )

    resumo_cache = st.session_state.get(
        "dimensionamento_rotas"
    )

    cache_compativel = False

    if (
        st.session_state.get("dimensionamento_rotas_projeto")
        == st.session_state.get("projeto_ativo")
        and st.session_state.get("dimensionamento_rotas_versao")
        == VERSAO_SISTEMA
        and isinstance(resumo_cache, dict)
    ):
        iterativo_cache = (
            resumo_cache.get(
                "dimensionamento_iterativo",
                {}
            )
            or {}
        )

        metodo_cache = str(
            iterativo_cache.get(
                "metodo_instalacao",
                ""
            )
            or ""
        ).upper()

        temperatura_cache = int(
            iterativo_cache.get(
                "temperatura_ambiente_c",
                0
            )
            or 0
        )

        cache_compativel = (
            metodo_cache == metodo
            and temperatura_cache == temperatura
        )

    if cache_compativel:
        return resumo_cache

    resumo = calcular_rotas_antes_do_dxf(
        dxf_bytes=dxf_bytes,
        tabela_editada=tabela_editada,
        local_qdc=local_qdc,
        config_interruptores_usuario=config_atual,
        tensao_projeto=parametros_projeto["tensao_projeto"],
        pe_direito=parametros_projeto["pe_direito"],
        metodo_instalacao=metodo,
        temperatura_ambiente_c=temperatura,
    )

    if isinstance(resumo, dict):
        st.session_state["dimensionamento_rotas"] = resumo
        st.session_state["dimensionamento_rotas_projeto"] = (
            st.session_state.get("projeto_ativo")
        )
        st.session_state["dimensionamento_rotas_versao"] = (
            VERSAO_SISTEMA
        )

    return resumo



def renderizar_painel_principal():

    st.title(
        ":material/bolt: Painel de Projetos Elétricos"
    )

    if (
        st.session_state.projeto_ativo
        == "Selecione um projeto..."
    ):
        st.info(
            ":material/arrow_back: Selecione um projeto na barra lateral "
            "ou cadastre um novo."
        )
        renderizar_guia_preparacao_planta()
        st.stop()

    st.info(
        f":material/folder_open: **Projeto Ativo:** "
        f"{st.session_state.projeto_ativo}"
    )

    try:
        projeto_obj, dados_obj = buscar_projeto(
            st.session_state.user_email,
            st.session_state.projeto_ativo
        )

    except Exception as e:
        st.error(
            f":material/error: Erro ao carregar o projeto "
            f"do Supabase: {e}"
        )
        st.stop()

    if not projeto_obj:
        st.error(
            ":material/error: O projeto selecionado não foi "
            "encontrado no Supabase."
        )
        st.stop()

    if dados_obj is None:
        try:
            salvar_dados_projeto(
                st.session_state.user_email,
                st.session_state.projeto_ativo,
                tabela_editada=[],
                config_interruptores={}
            )

            _, dados_obj = buscar_projeto(
                st.session_state.user_email,
                st.session_state.projeto_ativo
            )

        except Exception as e:
            st.error(
                f":material/error: Não foi possível criar "
                f"os dados do projeto: {e}"
            )
            st.stop()

    dxf_bytes = converter_dxf_do_supabase(
        dados_obj.get(
            "dxf_bytes"
        )
    )

    dados_ambientes = (
        dados_obj.get(
            "tabela_editada"
        )
        or []
    )

    config_salva = (
        dados_obj.get(
            "config_interruptores"
        )
        or {}
    )

    local_qdc_salvo = (
        dados_obj.get(
            "local_qdc"
        )
    )

    tensao_projeto_salva = (
        dados_obj.get(
            "tensao_projeto"
        )
    )

    pe_direito_salvo = (
        dados_obj.get(
            "pe_direito"
        )
    )

    (
        chave_tabela,
        chave_config,
        chave_qdc,
        chave_parametros
    ) = _inicializar_cache_etapas(
        dados_ambientes,
        config_salva,
        local_qdc_salvo,
        tensao_projeto_salva,
        pe_direito_salvo
    )

    etapa = _navegacao_etapas()

    # --------------------------------------------------------
    # ETAPA 1 — PARÂMETROS E PLANTA
    # --------------------------------------------------------
    if etapa == "⚙️ Parâmetros":
        st.subheader(
            ":material/settings: Parâmetros e Planta do Projeto"
        )
        st.caption(
            "Configure os dados básicos do projeto, a localização, o perfil normativo de fornecimento "
            "e os parâmetros da planta que serão utilizados nas próximas etapas."
        )

        parametros = (
            renderizar_parametros_projeto(
                st.session_state[
                    chave_parametros
                ].get(
                    "tensao_projeto"
                ),
                st.session_state[
                    chave_parametros
                ].get(
                    "pe_direito"
                ),
                st.session_state[
                    chave_parametros
                ].get(
                    "parametros_rede",
                    {}
                )
            )
        )

        st.session_state[
            chave_parametros
        ] = parametros

        config_parametros = dict(
            st.session_state[
                chave_config
            ]
            or {}
        )

        config_parametros[
            CHAVE_PARAMETROS_REDE
        ] = parametros.get(
            "parametros_rede",
            {}
        )

        st.session_state[
            chave_config
        ] = config_parametros

        renderizar_upload_dxf(
            dxf_bytes=dxf_bytes,
            dados_ambientes=dados_ambientes,
            config_salva=(
                st.session_state[
                    chave_config
                ]
            )
        )

        if not dxf_bytes:
            st.info(
                "Envie uma planta DXF para liberar "
                "as próximas etapas."
            )

        return

    # Da etapa 2 em diante é necessária uma planta processada.
    if not dados_ambientes:
        st.warning(
            ":material/warning: Primeiro envie e processe uma planta DXF "
            "na etapa **Parâmetros**."
        )
        return

    # --------------------------------------------------------
    # ETAPA 2 — PREVISÃO DE CARGAS
    # --------------------------------------------------------
    if etapa == "📊 Cargas":
        st.subheader(
            ":material/table_chart: Quadro de Previsão de Cargas"
        )
        st.caption(
            "Confira e, se necessário, ajuste as cargas previstas de cada ambiente "
            "antes de prosseguir para o dimensionamento do projeto elétrico."
        )

        from perfis_normativos import perfil_por_id
        from normativo_elektro import perfil_eh_perfil_elektro
        rede_cargas = (st.session_state.get(chave_parametros) or {}).get("parametros_rede") or {}
        perfil_cargas = perfil_por_id(rede_cargas.get("perfil_normativo_id")) or {}
        auditoria_elektro_cargas = perfil_eh_perfil_elektro(perfil_cargas)
        from admin_normativos import usuario_e_admin
        if (not auditoria_elektro_cargas
                and usuario_e_admin(st.session_state.user_email)
                and rede_cargas.get("metodo_demanda") == "Elektro — teste integrado de demanda (sem DG)"
                and rede_cargas.get("perfil_elektro_teste_id")):
            perfil_teste_cargas = perfil_por_id(rede_cargas["perfil_elektro_teste_id"]) or {}
            auditoria_elektro_cargas = perfil_eh_perfil_elektro(perfil_teste_cargas)

        tabela_editada = (
            renderizar_edicao_cargas(
                st.session_state[
                    chave_tabela
                ],
                auditoria_elektro=auditoria_elektro_cargas
            )
        )

        st.session_state[
            chave_tabela
        ] = tabela_editada

        renderizar_tabela_consolidada(
            tabela_editada
        )

        if st.button("Salvar cargas e dados de placa das TUEs" if auditoria_elektro_cargas else "Salvar cargas", key=_chave_projeto("salvar_cargas_tue")):
            try:
                salvar_dados_projeto(
                    st.session_state.user_email,
                    st.session_state.projeto_ativo,
                    tabela_editada=tabela_editada,
                )
                st.success("Cargas e dados técnicos das TUEs salvos no projeto.")
            except Exception as e:
                st.error(f"Não foi possível salvar as cargas do projeto: {e}")

        # Prévia administrativa lê as regras do rascunho efetivamente persistido.
        # Os resultados não alimentam o QDC, DG, alimentador ou PDFs do projeto.
        from admin_normativos import usuario_e_admin
        if auditoria_elektro_cargas and usuario_e_admin(st.session_state.user_email):
            with st.expander("Prévia técnica da demanda Elektro para estas cargas"):
                st.caption("Simulação administrativa em kVA com as cargas acima. "
                           "Não dimensiona a entrada nem altera o projeto; "
                           "o perfil Elektro permanece em RASCUNHO.")
                try:
                    from perfis_normativos import listar_perfis, perfil_atende_municipio
                    from normativo_elektro import perfil_eh_perfil_elektro as eh_perfil_elektro, perfil_auditar_tabelas_demanda as auditar_tabelas_demanda
                    from normativo_elektro import demanda_calcular_previa as calcular_previa

                    perfis_elektro = [p for p in listar_perfis(administrativo=True)
                                      if eh_perfil_elektro(p) and auditar_tabelas_demanda(p.get("regras"))]
                    if not perfis_elektro:
                        st.info("Registre as tabelas de demanda em um rascunho Elektro antes de consultar a prévia.")
                    else:
                        rede_atual = (st.session_state.get(chave_parametros) or {}).get("parametros_rede") or {}
                        uf_atual = str(rede_atual.get("uf") or "").strip().upper()
                        municipio_atual = str(rede_atual.get("municipio") or "").strip()
                        opcoes = {f"Neoenergia Elektro — {p.get('uf')}": p for p in perfis_elektro}
                        preferida = f"Neoenergia Elektro — {uf_atual}"
                        nomes = list(opcoes)
                        selecionado = st.selectbox(
                            "Rascunho usado na prévia",
                            nomes, index=nomes.index(preferida) if preferida in nomes else 0,
                            key=_chave_projeto("previa_perfil_elektro"),
                        )
                        perfil = opcoes[selecionado]
                        if not municipio_atual or not uf_atual:
                            st.info("Informe UF e município nos parâmetros do projeto para verificar a área de atendimento.")
                        elif not perfil_atende_municipio(perfil, uf_atual, municipio_atual):
                            st.warning(f"Projeto: {municipio_atual}/{uf_atual}. Este município não está "
                                       f"vinculado ao rascunho Elektro/{perfil.get('uf')}. "
                                       "A prévia serve apenas para conferir as cargas informadas.")
                        st.markdown("##### Conferência do enquadramento Elektro")
                        import hashlib
                        escopo_auditoria = hashlib.sha256(repr((perfil.get('id'), uf_atual,
                            municipio_atual, tabela_editada)).encode('utf-8')).hexdigest()[:16]
                        st.caption("Informe apenas o que já foi conferido. Sem esses dados, "
                                   "a demanda pode ser simulada e o enquadramento fica para conferência técnica.")
                        tensao_auditoria = st.selectbox(
                            "Tensão local conferida no endereço",
                            ["Não informada", "220/127 V", "380/220 V"],
                            key=_chave_projeto(f"elektro_tensao_{escopo_auditoria}"),
                        )
                        atendimento_ok = st.checkbox(
                            "Conferi que o endereço é atendido pela Elektro na tensão indicada",
                            key=_chave_projeto(f"elektro_endereco_{escopo_auditoria}_{tensao_auditoria}"))
                        urbano_ok = st.checkbox(
                            "Esta instalação é residencial individual urbana",
                            key=_chave_projeto(f"elektro_urbano_{escopo_auditoria}"))
                        cargas_ok = st.checkbox(
                            "Conferi quantidades, potências ativas em W e dados usados na prévia",
                            key=_chave_projeto(f"elektro_cargas_{escopo_auditoria}"))
                        equipamentos_ok = st.checkbox(
                            "Conferi que não há motores ou cargas especiais exigindo estudo específico",
                            key=_chave_projeto(f"elektro_especiais_{escopo_auditoria}"))
                        with st.expander("Consultar componentes da entrada — Tabela 3"):
                            st.caption("Se não souber o tipo de entrada ou a isolação, deixe não informado. "
                                       "A consulta mostrará as alternativas documentais sem escolher um cabo.")
                            tipo_entrada_auditoria = st.selectbox(
                                "Tipo do ramal de entrada",
                                ["Não informado", "Embutido", "Subterrâneo"],
                                key=_chave_projeto(f"elektro_entrada_{escopo_auditoria}"))
                            isolacao_entrada_auditoria = st.selectbox(
                                "Isolação do ramal de entrada",
                                ["Não informada", "XLPE/HEPR", "PVC"],
                                key=_chave_projeto(f"elektro_isolacao_entrada_{escopo_auditoria}"))
                            isolacao_distribuicao_auditoria = st.selectbox(
                                "Isolação do ramal de distribuição",
                                ["Não informada", "XLPE/HEPR", "PVC"],
                                key=_chave_projeto(f"elektro_isolacao_distribuicao_{escopo_auditoria}"))
                        dados_ramal_auditoria = {}
                        with st.expander("Conferir ramal de distribuição — capacidade e queda de tensão"):
                            modo_dados_ramal = st.radio("Dados para conferir o ramal",
                                ["Não tenho esses dados", "Informar dados para conferência"],
                                key=_chave_projeto(f"ramal_modo_{escopo_auditoria}"))
                            dados_ramal_auditoria["sem_dados"] = modo_dados_ramal == "Não tenho esses dados"
                            if dados_ramal_auditoria["sem_dados"]:
                                st.info("Você pode calcular a prévia de demanda. A conferência do ramal ficará pendente até obter os dados com o responsável técnico.")
                                st.write("Informações a obter: método e condições de instalação; fonte técnica; corrente de projeto; Iz corrigida; comprimento; coeficiente de queda; tensão de referência; limite de queda disponível.")
                            else:
                                st.caption("Zero ou campo vazio significa dado desconhecido. Preencha apenas o que já foi conferido.")
                                for campo, rotulo in [("metodo", "Método de instalação e condições reais"),
                                                      ("fonte", "Fonte técnica: fabricante, documento, revisão e tabela/página")]:
                                    dados_ramal_auditoria[campo] = st.text_input(rotulo,
                                        key=_chave_projeto(f"ramal_{campo}_{escopo_auditoria}"))
                                for campo, rotulo in [
                                    ("corrente_a", "Corrente de projeto do trecho crítico (A)"),
                                    ("iz_corrigida_a", "Capacidade de condução já corrigida — Iz (A)"),
                                    ("comprimento_m", "Comprimento de ida do ramal (m)"),
                                    ("coeficiente_mv_am", "Coeficiente de queda aplicável ao circuito (mV/A/m)"),
                                    ("tensao_v", "Tensão de referência do trecho (V)"),
                                    ("limite_percentual", "Limite de queda disponível para este trecho (%)")]:
                                    dados_ramal_auditoria[campo] = st.number_input(rotulo,
                                        min_value=0.0, value=0.0, format="%.3f",
                                        key=_chave_projeto(f"ramal_{campo}_{escopo_auditoria}"))
                                st.caption("O coeficiente deve incorporar a configuração do circuito, fator de potência e temperatura aplicáveis. Não acrescente multiplicadores 2 ou √3 a um coeficiente que já os incorpora. V/A/km tem o mesmo valor numérico que mV/A/m. Considere a queda acumulada nos demais trechos ao informar o limite disponível.")
                                campos_ramal_completos = (
                                    bool(dados_ramal_auditoria["metodo"].strip()) and
                                    bool(dados_ramal_auditoria["fonte"].strip()) and
                                    all(dados_ramal_auditoria[k] > 0 for k in
                                        ("corrente_a", "iz_corrigida_a", "comprimento_m", "coeficiente_mv_am", "tensao_v", "limite_percentual")) and
                                    isolacao_distribuicao_auditoria != "Não informada")
                                assinatura_ramal = hashlib.sha256(repr((dados_ramal_auditoria,
                                    isolacao_distribuicao_auditoria)).encode("utf-8")).hexdigest()[:16]
                                confirmacao_ramal = st.checkbox(
                                    "Conferi que corrente, Iz corrigida, coeficiente e tensão correspondem ao cabo selecionado e às condições reais do trecho",
                                    disabled=not campos_ramal_completos,
                                    key=_chave_projeto(f"ramal_confirmado_{escopo_auditoria}_{assinatura_ramal}"))
                                dados_ramal_auditoria["confirmado"] = bool(campos_ramal_completos and confirmacao_ramal)
                                if not campos_ramal_completos:
                                    st.caption("A confirmação será habilitada após preencher os campos e selecionar a isolação do ramal de distribuição.")
                        entradas_registro = {
                            "tensao": tensao_auditoria, "atendimento_confirmado": atendimento_ok,
                            "urbano_individual": urbano_ok, "cargas_conferidas": cargas_ok,
                            "equipamentos_conferidos": equipamentos_ok,
                            "tipo_entrada": tipo_entrada_auditoria,
                            "isolacao_entrada": isolacao_entrada_auditoria,
                            "isolacao_distribuicao": isolacao_distribuicao_auditoria,
                            "ramal": dados_ramal_auditoria,
                        }
                        from normativo_elektro import registro_assinatura_contexto as assinatura_contexto
                        contexto_atual_auditoria = assinatura_contexto(tabela_editada,
                            st.session_state.get(chave_parametros) or {}, perfil)
                        assinatura_registro = hashlib.sha256(repr((perfil, uf_atual,
                            municipio_atual, tabela_editada, entradas_registro)).encode("utf-8")).hexdigest()
                        chave_registro = _chave_projeto("registro_auditoria_elektro")
                        registro_anterior = st.session_state.get(chave_registro)
                        if registro_anterior and registro_anterior["assinatura"] != assinatura_registro:
                            st.session_state.pop(chave_registro, None)
                            st.info("Os dados da simulação mudaram. Calcule novamente para registrar e exportar um resultado atualizado.")
                        if st.button("Calcular prévia de demanda Elektro", key=_chave_projeto("calcular_previa_elektro")):
                            previa = calcular_previa(tabela_editada, perfil.get("regras"))
                            if previa["status"] == "calculado":
                                st.success(f"Demanda residencial trifásica preliminar: "
                                           f"{previa['demanda_kva']:.3f} kVA. "
                                           "Sem dimensionamento do padrão de entrada.")
                            else:
                                st.warning("Prévia sem total de demanda: confira as pendências abaixo.")
                                for item in previa["pendencias"]:
                                    st.write(f"• {item}")
                            if previa["detalhes"]:
                                st.dataframe(previa["detalhes"], use_container_width=True, hide_index=True)
                            from normativo_elektro import enquadramento_auditar_enquadramento as auditar_enquadramento
                            auditoria = auditar_enquadramento(tabela_editada, perfil, previa, {
                                "municipio_vinculado": bool(uf_atual and municipio_atual and
                                    perfil_atende_municipio(perfil, uf_atual, municipio_atual)),
                                "tensao": tensao_auditoria, "atendimento_confirmado": atendimento_ok,
                                "urbano_individual": urbano_ok, "cargas_conferidas": cargas_ok,
                                "equipamentos_conferidos": equipamentos_ok,
                            })
                            componentes = {"status": "pendente", "linhas": [], "selecoes": {},
                                           "pendencias": ["Enquadramento candidato indisponível."], "aprovado": False}
                            verificacao_ramal = {"status": "pendente", "criterios": [],
                                                "pendencias": ["Enquadramento candidato indisponível."], "aprovado": False}
                            st.write(f"Carga instalada cadastrada: {auditoria['carga_instalada_kw']:.3f} kW.")
                            if auditoria["candidato"]:
                                candidato = auditoria["candidato"]
                                st.info(f"Categoria candidata à conferência: {candidato['categoria']} "
                                        f"({candidato['modalidade']}). Disjuntor indicado na Tabela 3: "
                                        f"{candidato['disjuntor_tabela_a']} A. "
                                        "Resultado preliminar, sem aprovação do padrão de entrada.")
                                from normativo_elektro import componentes_consultar_componentes as consultar_componentes, componentes_URL_FONTE as URL_FONTE
                                componentes = consultar_componentes(auditoria, tipo_entrada_auditoria,
                                    isolacao_entrada_auditoria, isolacao_distribuicao_auditoria)
                                st.markdown("##### Referências dos componentes da entrada")
                                if componentes["linhas"]:
                                    st.dataframe(componentes["linhas"], use_container_width=True, hide_index=True)
                                    st.caption("Seções em mm². CU: cobre; AL: alumínio; MULT: multiplexado; "
                                               "CONC: concêntrico. FN/FF/3F: motor fase-neutro, fase-fase ou trifásico.")
                                    if candidato["categoria"] == "T2":
                                        st.caption("Para ramais com cabos de 35 mm², a observação da tabela sugere "
                                                   "caixa para medidor 200 A ou módulo de policarbonato.")
                                for componente, referencia in componentes["selecoes"].items():
                                    st.write(f"**{componente} — alternativa informada:** {referencia}")
                                for item in componentes["pendencias"]:
                                    st.write(f"• {item}")
                                st.info("Consulta documental preliminar. Comprimento, método de instalação, "
                                        "queda de tensão, capacidade de condução, aterramento e modelo do padrão "
                                        "ainda exigem conferência técnica. Estes valores não são aplicados ao projeto.")
                                st.markdown(f"[Consultar DIS-NOR-030 Rev. 07 — Tabela 3]({URL_FONTE})")
                                from normativo_elektro import ramal_verificar_ramal as verificar_ramal
                                verificacao_ramal = verificar_ramal(auditoria, componentes, dados_ramal_auditoria)
                                st.markdown("##### Conferência do ramal de distribuição")
                                if verificacao_ramal.get("cabo"):
                                    st.write("Cabo de referência: " + verificacao_ramal["cabo"])
                                if verificacao_ramal["criterios"]:
                                    st.dataframe(verificacao_ramal["criterios"], use_container_width=True, hide_index=True)
                                for item in verificacao_ramal["pendencias"]:
                                    st.write(f"• {item}")
                                if verificacao_ramal["status"] == "nao_atende":
                                    st.warning("Um ou mais critérios informados não atendem. Revise o dimensionamento com o responsável técnico.")
                                elif verificacao_ramal["status"] == "criterios_informados_atendidos":
                                    st.info("Os dois critérios aritméticos atendem aos parâmetros informados. A conferência técnica do padrão permanece pendente.")
                                st.caption("Esta conferência não verifica curto-circuito, atuação da proteção, neutro, PE ou aterramento; não aprova o padrão nem altera o alimentador do projeto.")

                            else:
                                st.warning("Enquadramento automático bloqueado: conferência técnica pendente.")
                                for item in auditoria["pendencias"]:
                                    st.write(f"• {item}")
                            st.caption(auditoria["fonte"] + ". O perfil permanece em RASCUNHO; "
                                       "esta auditoria não define cabos ou alimentador.")
                            from normativo_elektro import registro_registrar as registrar
                            registro_atual = registrar(st.session_state.projeto_ativo,
                                f"{municipio_atual}/{uf_atual}", perfil, entradas_registro,
                                tabela_editada, previa, auditoria, componentes, verificacao_ramal)
                            registro_atual["assinatura_contexto_projeto"] = contexto_atual_auditoria
                            st.session_state[chave_registro] = {"assinatura": assinatura_registro,
                                                              "registro": registro_atual}
                        registro_guardado = st.session_state.get(chave_registro)
                        if registro_guardado and registro_guardado["assinatura"] == assinatura_registro:
                            from normativo_elektro import registro_exportar_json as exportar_json, registro_exportar_resumo as exportar_resumo
                            registro_exportacao = registro_guardado["registro"]
                            st.markdown("##### Registro da auditoria preliminar")
                            st.caption("Resultado mantido nesta sessão. Baixe o registro para guardá-lo; ele não constitui aprovação técnica.")
                            if st.button("Salvar auditoria no projeto", key=_chave_projeto("salvar_auditoria_elektro")):
                                try:
                                    from database import salvar_auditoria_elektro
                                    config_com_auditoria = salvar_auditoria_elektro(st.session_state.user_email,
                                        st.session_state.projeto_ativo, registro_exportacao)
                                    dados_obj["config_interruptores"] = config_com_auditoria
                                    st.session_state[chave_config]["auditoria_elektro_preliminar"] = registro_exportacao
                                    st.success("Auditoria salva no projeto. Será recuperada ao reabrir.")
                                except Exception as erro_salvar_auditoria:
                                    st.error(f"Não foi possível salvar a auditoria no projeto: {erro_salvar_auditoria}")
                            st.download_button("Baixar resumo da auditoria (TXT)",
                                data=exportar_resumo(registro_exportacao),
                                file_name="Auditoria_Elektro_Preliminar.txt", mime="text/plain",
                                key=_chave_projeto("baixar_resumo_auditoria_elektro"))
                            st.download_button("Baixar dados completos da auditoria (JSON)",
                                data=exportar_json(registro_exportacao),
                                file_name="Auditoria_Elektro_Preliminar.json", mime="application/json",
                                key=_chave_projeto("baixar_json_auditoria_elektro"))
                        auditoria_salva = ((dados_obj or {}).get("config_interruptores") or {}).get("auditoria_elektro_preliminar")
                        if isinstance(auditoria_salva, dict):
                            with st.expander("Última auditoria salva no projeto", expanded=False):
                                st.write("Registro de " + str(auditoria_salva.get("registrado_em_utc", "data não informada")) + " (UTC)")
                                contexto_igual = auditoria_salva.get("assinatura_contexto_projeto") == contexto_atual_auditoria
                                if not contexto_igual:
                                    st.warning("Auditoria desatualizada: as cargas, os parâmetros do projeto ou o perfil diferem do registro salvo. Faça uma nova simulação e salve novamente.")
                                else:
                                    st.info("Registro recuperado: cargas, parâmetros do projeto e perfil coincidem com o registro salvo. Confira os dados específicos da auditoria antes de um novo cálculo.")
                                st.caption("Consulta do registro salvo. As confirmações técnicas não são restauradas automaticamente; este registro não aprova o padrão.")
                                from normativo_elektro import registro_exportar_json as exportar_json, registro_exportar_resumo as exportar_resumo
                                resumo_salvo = exportar_resumo(auditoria_salva)
                                st.text(resumo_salvo.decode("utf-8"))
                                st.download_button("Baixar registro salvo (TXT — consulta)", data=resumo_salvo,
                                    file_name="Auditoria_Elektro_Registro_Salvo.txt", mime="text/plain",
                                    key=_chave_projeto("baixar_auditoria_salva_txt"))
                                st.download_button("Baixar registro salvo (JSON — consulta)",
                                    data=exportar_json(auditoria_salva), file_name="Auditoria_Elektro_Registro_Salvo.json",
                                    mime="application/json", key=_chave_projeto("baixar_auditoria_salva_json"))
                except Exception as e:
                    st.error(f"Não foi possível consultar a prévia Elektro: {e}")

        st.markdown(
            "#### :material/download: Exportação do Quadro de Cargas"
        )

        try:
            excel_bytes = gerar_excel_projeto(
                tabela_editada=tabela_editada,
                config_interruptores_usuario=(
                    st.session_state[
                        chave_config
                    ]
                ),
                local_qdc=(
                    st.session_state[
                        chave_qdc
                    ]
                ),
                tensao_projeto=(
                    st.session_state[
                        chave_parametros
                    ][
                        "tensao_projeto"
                    ]
                ),
                pe_direito=(
                    st.session_state[
                        chave_parametros
                    ][
                        "pe_direito"
                    ]
                )
            )

            st.download_button(
                label=":material/table_chart: Exportar Cargas para Excel",
                data=excel_bytes,
                file_name=(
                    f"{st.session_state.projeto_ativo}"
                    "_Quadro_Cargas.xlsx"
                ),
                mime=(
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
                use_container_width=True
            )

        except Exception as e:
            st.error(
                f":material/error: Erro ao preparar Excel: {e}"
            )

        return

    # Valores correntes compartilhados pelas demais etapas.
    tabela_editada = (
        st.session_state[
            chave_tabela
        ]
        or dados_ambientes
    )

    config_atual = dict(
        st.session_state[
            chave_config
        ]
        or {}
    )

    local_qdc = (
        st.session_state[
            chave_qdc
        ]
    )

    parametros_projeto = (
        st.session_state[
            chave_parametros
        ]
    )

    # --------------------------------------------------------
    # ETAPA 3 — QDC
    # --------------------------------------------------------
    if etapa == "⚡ QDC":
        st.subheader(
            ":material/bolt: Posicionamento do QDC"
        )
        st.caption(
            "Defina a posição do quadro de distribuição na planta. Esta etapa é importante para o quantitativo."
        )

        local_qdc = renderizar_qdc(
            dados_ambientes,
            local_qdc,
            dxf_bytes=dxf_bytes
        )

        st.session_state[
            chave_qdc
        ] = local_qdc

        from percursos_verticais import renderizar as renderizar_alturas, CHAVE as CHAVE_ALTURAS
        def salvar_alturas(registro):
            config_nova = {**st.session_state[chave_config], CHAVE_ALTURAS: registro}
            salvar_dados_projeto(st.session_state.user_email, st.session_state.projeto_ativo,
                                config_interruptores=config_nova)
            st.session_state[chave_config] = config_nova
            dados_obj["config_interruptores"] = config_nova
            st.session_state.pop("dimensionamento_rotas_versao", None)
            st.session_state.pop("materiais_quantitativo_projeto", None)
        renderizar_alturas(config_atual.get(CHAVE_ALTURAS), parametros_projeto["pe_direito"],
                          _chave_projeto, salvar_alturas)

        st.markdown("#### :material/settings: Demanda e proteção geral")

        resultado_demanda = calcular_demanda_qdc(
            tabela_editada,
            parametros_projeto.get(
                "parametros_rede",
                {}
            )
        )

        # Remove resultados antigos também em projetos já salvos antes desta versão.
        rede_anterior = dict(config_atual.get(CHAVE_PARAMETROS_REDE, {}) or {})
        rede_atualizada = limpar_resultados_contexto(rede_anterior)
        if rede_atualizada != rede_anterior:
            config_atual[CHAVE_PARAMETROS_REDE] = rede_atualizada
            st.session_state[chave_config] = dict(config_atual)
            parametros_projeto["parametros_rede"] = rede_atualizada
            st.session_state[chave_parametros] = dict(parametros_projeto)
            salvar_dados_projeto(st.session_state.user_email, st.session_state.projeto_ativo,
                                config_interruptores=dict(config_atual))
            dados_obj["config_interruptores"] = dict(config_atual)

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(
            "Potência instalada",
            f"{resultado_demanda['total_w']/1000:.3f} kW"
        )

        pd = resultado_demanda.get("potencia_demanda_w")
        idm = resultado_demanda.get("corrente_demanda_a")
        dg = resultado_demanda.get("disjuntor_geral_a")

        if resultado_demanda.get("metodo") == "Elektro — teste integrado de demanda (sem DG)" or resultado_demanda.get("elektro_operacional"):
            aparente = resultado_demanda.get("demanda_aparente_kva")
            c2.metric("Demanda Elektro" if resultado_demanda.get("elektro_operacional") else "Demanda Elektro (teste)", f"{aparente:.3f} kVA" if aparente is not None else "Pendente")
        else:
            c2.metric(
                "Potência demandada",
                f"{pd/1000:.2f} kW" if pd is not None else "Aguardando perfil"
            )
        c3.metric(
            "Corrente de demanda",
            f"{idm:.1f} A" if idm is not None else "—"
        )
        c4.metric(
            "DG pré-selecionado",
            f"{dg} A" if dg is not None else "—"
        )

        # REV.238 — alerta visual somente quando o perfil normativo realmente
        # altera automaticamente a modalidade escolhida para o projeto.
        if resultado_demanda.get("fornecimento_alterado_automaticamente"):
            aviso_fornecimento = str(resultado_demanda.get("aviso_alteracao_fornecimento") or "").strip()
            if aviso_fornecimento:
                st.warning(
                    ":material/warning: **Modalidade de fornecimento alterada automaticamente**\n\n"
                    + aviso_fornecimento
                )

        if resultado_demanda.get("auditoria_entrada_cpfl"):
            from normativo_cpfl import renderizar_dados_entrada_cpfl, conferir_entrada_trifasica_cpfl
            from perfis_normativos import perfil_por_id
            perfil_cpfl = perfil_por_id(resultado_demanda.get("perfil_normativo_id")) or {}
            dados_cpfl = (dados_obj.get("config_interruptores") or {}).get("dados_entrada_cpfl") or {}
            def salvar_dados_cpfl(registros):
                from database import salvar_dados_entrada_cpfl
                config_salva = salvar_dados_entrada_cpfl(st.session_state.user_email, st.session_state.projeto_ativo, registros)
                dados_obj["config_interruptores"] = config_salva
                st.session_state[chave_config]["dados_entrada_cpfl"] = registros
            renderizar_dados_entrada_cpfl(perfil_cpfl, resultado_demanda, dados_cpfl, salvar_dados_cpfl, _chave_projeto)
            resultado_demanda["auditoria_entrada_cpfl"] = conferir_entrada_trifasica_cpfl(
                perfil_cpfl, resultado_demanda.get("detalhes_demanda") or [],
                resultado_demanda.get("tipo_fornecimento"), resultado_demanda.get("tensao_fornecimento"),
                dados_cpfl.get(str(perfil_cpfl.get("id", "")), {}))

        status = resultado_demanda.get("status")
        auditoria_cpfl = resultado_demanda.get("auditoria_entrada_cpfl") or {}
        if auditoria_cpfl.get("status") == "pendente":
            st.warning("Entrada CPFL: categoria pendente de conferência em kVA. "
                       "Confirme VA ou fator de potência das cargas sem conversão disponível. "
                       "DG e alimentador exibidos permanecem preliminares.")
        elif auditoria_cpfl.get("categoria"):
            st.caption(f"Referência do padrão CPFL: {auditoria_cpfl['categoria']} "
                       f"({auditoria_cpfl['demanda_kva']:.2f} kVA). Conferência técnica pendente.")
        if status in ("elektro_demanda_integrada", "elektro_integracao_pendente"):
            st.info("Perfil Elektro operacional: demanda trifásica em kVA. Entrada, DG e alimentador sob conferência técnica." if resultado_demanda.get("elektro_operacional") else "Demanda Elektro recalculada com as cargas atuais do projeto, em modo de teste. Corrente, DG e alimentador continuam pendentes de homologação.")
            for pendencia in resultado_demanda.get("pendencias", []):
                st.warning(pendencia)
            st.caption("Escopo documental: item 6.27 — demanda trifásica. Em cenários monofásicos ou bifásicos, o valor em kVA é somente simulação do modo de teste, sem dimensionamento da entrada.")
            candidato = (resultado_demanda.get("enquadramento_elektro") or {}).get("candidato")
            if candidato:
                st.caption(f"Categoria candidata à conferência: {candidato['categoria']} ({candidato['modalidade']}). Disjuntor de referência da tabela: {candidato['disjuntor_tabela_a']} A. Não aplicado como DG.")
            from admin_normativos import usuario_e_admin
            if usuario_e_admin(st.session_state.user_email):
                with st.expander("Memória da demanda Elektro integrada — teste"):
                    detalhes_elektro = resultado_demanda.get("detalhes_demanda") or []
                    nomes_elektro = {
                        "Iluminação + TUG": "Iluminação + TUG",
                        "chuveiros": "Chuveiros",
                        "boiler": "Boiler / aquecedor",
                        "eletrodomesticos": "Eletrodomésticos",
                        "forno_eletrico": "Forno elétrico",
                        "fogoes": "Fogões / cooktops",
                        "ar_condicionado": "Ar-condicionado",
                        "bombas": "Bombas",
                        "motores": "Motores",
                        "especiais": "Cargas especiais",
                        "recarga": "Recarga de veículos",
                    }
                    memoria_legivel = []
                    for item in detalhes_elektro:
                        memoria_legivel.append({
                            "Categoria": nomes_elektro.get(item.get("categoria"), item.get("categoria") or "—"),
                            "Referência": {"DISNOR030_T6": "Tabela 6", "DISNOR030_T7": "Tabela 7", "DISNOR030_T8": "Tabela 8", "DISNOR030_T9": "Tabela 9", "DISNOR030_T9_FORNO": "Tabela 9 — forno", "DISNOR030_T10": "Tabela 10", "DISNOR030_T11_T12": "Tabelas 11–12", "DISNOR030_T13": "Tabela 13", "DISNOR030_T14": "Tabela 14", "DISNOR030_T15": "Tabela 15", "DISNOR030_T16": "Tabela 16"}.get(item.get("tabela_id"), item.get("tabela_id") or "—"),
                            "Quantidade": item.get("quantidade") if item.get("quantidade") is not None else "—",
                            "Carga (W)": f"{item['carga_w']:.3f}" if item.get("carga_w") is not None else "—",
                            "Fator de demanda": f"{item['fator']:.3f}" if item.get("fator") is not None else "—",
                            "Fator de potência": f"{item['fator_potencia']:.3f}" if item.get("fator_potencia") is not None else "—",
                            "Demanda (kVA)": f"{item['demanda_kva']:.3f}" if item.get("demanda_kva") is not None else "—",
                        })
                    if memoria_legivel:
                        st.table(memoria_legivel)
                    else:
                        st.info("Memória de demanda indisponível: confira as pendências do teste.")
                    demanda_total_elektro = resultado_demanda.get("demanda_aparente_kva")
                    if demanda_total_elektro is not None:
                        st.caption(f"Demanda aparente total: {demanda_total_elektro:.3f} kVA. Total calculado com os valores completos, antes do arredondamento exibido.")
                    st.caption("— indica dado não informado ou não aplicável à categoria. Cargas de ar-condicionado podem ter demanda obtida pela tabela específica, sem carga em W ou fator de potência nesta memória. O resultado permanece em modo de teste, sem liberação de DG ou alimentador.")
            from normativo_elektro import entrada_qdc_renderizar as renderizar_entrada_elektro
            from normativo_elektro import registro_assinatura_contexto as assinatura_contexto
            from perfis_normativos import perfil_por_id
            perfil_contexto_entrada = perfil_por_id(resultado_demanda.get("perfil_normativo_id")) or {}
            from normativo_elektro import endereco_renderizar as renderizar_atendimento_elektro
            def salvar_atendimento_qdc(registro):
                from database import salvar_atendimento_endereco_elektro
                config_salva = salvar_atendimento_endereco_elektro(st.session_state.user_email,
                    st.session_state.projeto_ativo, registro)
                dados_obj["config_interruptores"] = config_salva
                st.session_state[chave_config]["atendimento_endereco_elektro"] = registro
            renderizar_atendimento_elektro(parametros_projeto.get("parametros_rede") or {},
                perfil_contexto_entrada,
                ((dados_obj or {}).get("config_interruptores") or {}).get("atendimento_endereco_elektro"),
                salvar_atendimento_qdc, _chave_projeto, st.session_state.projeto_ativo, st.session_state.user_email)
            contexto_entrada = assinatura_contexto(tabela_editada, parametros_projeto, perfil_contexto_entrada)
            from normativo_elektro import resumo_renderizar as renderizar_resumo_elektro, resumo_renderizar_projeto as renderizar_resumo_projeto_elektro
            renderizar_resumo_elektro(perfil_contexto_entrada, _chave_projeto("resumo_auditoria_perfil_qdc"))
            registro_entrada_salvo = ((dados_obj or {}).get("config_interruptores") or {}).get("conferencia_entrada_qdc_elektro")
            renderizar_resumo_projeto_elektro(
                ((dados_obj or {}).get("config_interruptores") or {}).get("atendimento_endereco_elektro"),
                parametros_projeto.get("parametros_rede") or {}, perfil_contexto_entrada,
                registro_entrada_salvo, contexto_entrada, resultado_demanda,
                projeto=st.session_state.projeto_ativo, chave=_chave_projeto("relatorio_auditoria_projeto"))
            def salvar_entrada_qdc(registro):
                from database import salvar_conferencia_entrada_qdc
                config_salva = salvar_conferencia_entrada_qdc(st.session_state.user_email,
                    st.session_state.projeto_ativo, registro)
                dados_obj["config_interruptores"] = config_salva
                st.session_state[chave_config]["conferencia_entrada_qdc_elektro"] = registro
            renderizar_entrada_elektro(resultado_demanda, _chave_projeto,
                contexto=contexto_entrada,
                salvo=((dados_obj or {}).get("config_interruptores") or {}).get("conferencia_entrada_qdc_elektro"),
                salvar=salvar_entrada_qdc,
                projeto=st.session_state.projeto_ativo)
        elif status == "aguardando_perfil":
            st.info(
                "ℹ️ O método automático está selecionado. Selecione em Parâmetros "
                "um perfil normativo ATIVO liberado pelo administrador. "
                "Nenhum fator de demanda é inventado pelo sistema."
            )
        elif status == "conferencia_tecnica":
            st.warning(":material/warning: " + str(resultado_demanda.get("observacao") or
                                   "Enquadramento sujeito a conferência técnica da distribuidora."))
        elif status == "cargas_sem_regra":
            parcial = resultado_demanda.get("potencia_demanda_parcial_w")
            st.warning(
                ":material/warning: O perfil normativo ATIVO foi aplicado às cargas reconhecidas, "
                "mas existem TUEs sem categoria/regra automática. Por segurança, "
                "o AutoElétrica não fecha a demanda total enquanto houver pendências."
            )
            if parcial is not None:
                st.caption(f"Demanda normativa parcial das cargas classificadas: {parcial/1000:.2f} kW")
            for pendencia in resultado_demanda.get("pendencias", []):
                st.caption(f"• {pendencia}")
        elif status == "ok_com_criterio_tecnico":
            # REV.218 — mensagem verde removida da interface da Etapa 3.
            # O critério continua registrado no resultado e nos relatórios técnicos.
            pass
        elif status == "fornecimento_incompleto":
            st.warning(
                ":material/warning: Informe tipo e tensão de fornecimento em Parâmetros "
                "para calcular corrente de demanda e DG."
            )
        elif status == "acima_da_faixa":
            st.warning(
                ":material/warning: A corrente calculada ultrapassa a faixa preliminar "
                "de disjuntores cadastrada. Reavalie o fornecimento."
            )
        detalhes_demanda = resultado_demanda.get("detalhes_demanda") or []
        # Memória dos resultados existentes; Elektro possui memória própria em kVA.
        if False and detalhes_demanda:  # Memória preservada no motor e oculta na interface.
            with st.expander(":material/assignment: Memória do cálculo de demanda", expanded=False):
                metodo_aplicado = resultado_demanda.get("metodo")
                if metodo_aplicado:
                    st.caption(f"Método aplicado: {metodo_aplicado}")
                perfil_usado = resultado_demanda.get("perfil_normativo")
                if perfil_usado:
                    st.caption(f"Perfil aplicado: {perfil_usado}")
                linhas_memoria = []
                for item in detalhes_demanda:
                    linhas_memoria.append({
                        "Categoria": item.get("categoria", ""),
                        "Carga instalada (kW)": round(float(item.get("carga_instalada_w", 0) or 0) / 1000.0, 3),
                        "Quantidade": item.get("quantidade"),
                        "Fator": item.get("fator"),
                        "Demanda (kW)": round(float(item.get("demanda_w", 0) or 0) / 1000.0, 3),
                        "Regra": item.get("tabela_id", ""),
                    })
                st.dataframe(linhas_memoria, use_container_width=True, hide_index=True)

        memoria_entrada = resultado_demanda.get("memoria_dimensionamento_entrada") or {}
        # REV.218 — memória de entrada mantida no motor, ocultada da interface.
        if False and memoria_entrada and resultado_demanda.get("corrente_demanda_a") is not None:
            with st.expander(":material/bolt: Memória do dimensionamento de entrada", expanded=True):
                p_kw = float(memoria_entrada.get("potencia_demanda_w", 0) or 0) / 1000.0
                st.write(f"**Fornecimento:** {memoria_entrada.get('tipo_fornecimento','')} — {memoria_entrada.get('tensao_fornecimento','')}")
                if memoria_entrada.get("descricao"):
                    st.caption(memoria_entrada.get("descricao"))
                formula = memoria_entrada.get("formula", "")
                vcalc = memoria_entrada.get("tensao_calculo_v")
                corrente_calc = memoria_entrada.get("corrente_demanda_a")
                if formula:
                    st.write(f"**Fórmula aplicada:** `{formula}`")
                if str(memoria_entrada.get("tipo_fornecimento")) == "Trifásico" and vcalc:
                    st.write(f"**Substituição:** I = {p_kw:.2f} kW × 1000 / (√3 × {float(vcalc):.0f} V) = **{float(corrente_calc):.1f} A**")
                elif corrente_calc is not None:
                    st.write(f"**Corrente calculada:** **{float(corrente_calc):.1f} A**")
                dg_mem = memoria_entrada.get("disjuntor_geral_a")
                if dg_mem is not None:
                    st.write(f"**DG pré-selecionado:** **{dg_mem} A** — {memoria_entrada.get('criterio_dg','')}")
                st.info("O DG exibido é uma pré-seleção elétrica. A seleção definitiva deve ser confrontada com a tabela de padrão de entrada do perfil da concessionária e com o dimensionamento do alimentador (capacidade de condução, queda de tensão, curto-circuito e coordenação).")
                perfil_usado = resultado_demanda.get("perfil_normativo")
                if perfil_usado:
                    st.caption(f"Rastreabilidade do cálculo: {perfil_usado}")

        # REV.218 — dimensionamento do alimentador continua automático e persistido,
        # porém seus controles/memória deixam de ser exibidos na Etapa 3.
        if resultado_demanda.get("enel_referencia_entrada"):
            st.info(resultado_demanda.get("observacao", "Ensaio administrativo Enel SP."))

        if resultado_demanda.get("corrente_demanda_a") is not None and resultado_demanda.get("disjuntor_geral_a") is not None:
            alimentador_salvo = (config_atual.get(CHAVE_PARAMETROS_REDE, {}) or {}).get("alimentador_geral", {}) or {}
            def chave_alimentador(campo):
                return _chave_projeto("alimentador_297_" + campo)
            # Inicializa uma única vez; defaults variáveis alteram a identidade
            # dos widgets em versões do Streamlit e podem descartar a edição.
            iniciais_alimentador = {
                "metodo": alimentador_salvo.get("metodo", "B1"),
                "temperatura": alimentador_salvo.get("temperatura_c", 30),
                "comprimento": float(alimentador_salvo.get("comprimento_m", 0) or 0),
                "agrupamento": float(alimentador_salvo.get("fator_agrupamento", 1) or 1),
                "limite": float(alimentador_salvo.get("limite_queda_pct", 2) or 2),
            }
            for campo, valor in iniciais_alimentador.items():
                if chave_alimentador(campo) not in st.session_state:
                    st.session_state[chave_alimentador(campo)] = valor
            with st.expander("Dados do alimentador — capacidade e queda de tensão", expanded=False):
                st.caption("Informe as condições reais do trecho entre a entrada e o QDC. Sem comprimento, a queda de tensão permanece pendente. Os valores iniciais são referências de cálculo e devem ser conferidos.")
                metodo_salvo = alimentador_salvo.get("metodo", "B1")
                metodo_alim = st.selectbox("Método de instalação do alimentador", ["B1", "B2"],
                    key=chave_alimentador("metodo"))
                st.caption("B1: condutores isolados em eletroduto; B2: cabo multipolar em eletroduto. Confirme a aplicabilidade com o responsável técnico.")
                temperaturas = [25, 30, 35, 40, 45, 50, 55, 60]
                temp_salva = float(alimentador_salvo.get("temperatura_c", 30) or 30)
                temp_alim = st.selectbox("Temperatura ambiente do alimentador (°C)", temperaturas,
                    key=chave_alimentador("temperatura"))
                comp_alim = st.number_input("Comprimento de ida entre a entrada e o QDC (m)", min_value=0.0,
                    step=1.0,
                    key=chave_alimentador("comprimento"))
                fator_ag = st.number_input("Fator de correção por agrupamento", min_value=0.10, max_value=1.0,
                    step=0.05, key=chave_alimentador("agrupamento"))
                limite_q = st.number_input("Limite de queda reservado ao alimentador (%)", min_value=0.1,
                    step=0.1,
                    key=chave_alimentador("limite"))
                st.caption("Após conferir, use Gerar Projeto → Salvar Alterações do Projeto. O cálculo é preliminar e não substitui a conferência técnica do padrão de entrada.")
            mem = resultado_demanda.get("memoria_dimensionamento_entrada") or {}
            alim = dimensionar_alimentador_geral(
                resultado_demanda.get("corrente_demanda_a"),
                resultado_demanda.get("disjuntor_geral_a"),
                mem.get("tipo_fornecimento", ""),
                mem.get("tensao_calculo_v", 220),
                metodo_alim, temp_alim, comp_alim, limite_q, fator_ag
            )
            # REV.211 — integra o fechamento do alimentador às demais saídas.
            # O bloco fica dentro dos parâmetros de rede já persistidos pelo projeto,
            # sem criar nova tabela/estrutura de banco e sem alterar o desenho aprovado.
            rede_integrada = dict(config_atual.get(CHAVE_PARAMETROS_REDE, {}) or {})
            # REV.237 — a modalidade definida pelo perfil normativo passa a ser a
            # fonte única de verdade do projeto. A Rev.236 usava essa modalidade
            # para calcular Ib/DG, mas mantinha o tipo antigo no restante do QDC,
            # causando, por exemplo, DG 80 A 1P e balanceamento somente na Fase A.
            # Persistimos a modalidade/tensão efetivas antes de materiais,
            # balanceamento, proteção, unifilar e demais consumidores.
            tipo_efetivo = resultado_demanda.get("tipo_fornecimento")
            tensao_efetiva = resultado_demanda.get("tensao_fornecimento")
            if tipo_efetivo and tipo_efetivo != "A definir":
                rede_integrada["tipo_fornecimento"] = tipo_efetivo
            if tensao_efetiva and tensao_efetiva != "A definir":
                rede_integrada["tensao_fornecimento"] = tensao_efetiva
            rede_integrada["fornecimento_auto_perfil"] = bool(
                resultado_demanda.get("fornecimento_auto_perfil")
            )
            # REV.212 — congela também o resultado de demanda que originou
            # Ib/In e o fechamento do alimentador. Relatórios e unifilar devem
            # consumir este mesmo resultado, sem recalcular a demanda.
            rede_integrada["demanda_fechada"] = {
                "metodo": resultado_demanda.get("metodo"),
                "perfil_normativo_id": resultado_demanda.get("perfil_normativo_id"),
                "criterio_tecnico_conservador": resultado_demanda.get("criterio_tecnico_conservador"),
                "observacao": resultado_demanda.get("observacao"),
                "total_w": resultado_demanda.get("total_w"),
                "potencia_demanda_w": resultado_demanda.get("potencia_demanda_w"),
                "potencia_demanda_parcial_w": resultado_demanda.get("potencia_demanda_parcial_w"),
                "corrente_demanda_a": resultado_demanda.get("corrente_demanda_a"),
                "disjuntor_geral_a": resultado_demanda.get("disjuntor_geral_a"),
                "tipo_fornecimento": resultado_demanda.get("tipo_fornecimento"),
                "tensao_fornecimento": resultado_demanda.get("tensao_fornecimento"),
                "fornecimento_auto_perfil": bool(resultado_demanda.get("fornecimento_auto_perfil")),
                "fornecimento_alterado_automaticamente": bool(resultado_demanda.get("fornecimento_alterado_automaticamente")),
                "tipo_fornecimento_anterior": resultado_demanda.get("tipo_fornecimento_anterior"),
                "tensao_fornecimento_anterior": resultado_demanda.get("tensao_fornecimento_anterior"),
                "aviso_alteracao_fornecimento": resultado_demanda.get("aviso_alteracao_fornecimento"),
                "status": resultado_demanda.get("status"),
                "perfil_normativo": resultado_demanda.get("perfil_normativo"),
                "memoria_dimensionamento_entrada": resultado_demanda.get("memoria_dimensionamento_entrada"),
                "detalhes_demanda": resultado_demanda.get("detalhes_demanda"),
                "auditoria_entrada_cpfl": resultado_demanda.get("auditoria_entrada_cpfl"),
                "enel_fluxo_publicado": resultado_demanda.get("enel_fluxo_publicado"),
                "enel_municipio": resultado_demanda.get("enel_municipio"),
                "origem": "QDC_DEMANDA_FECHADA_REV212",
            }
            rede_integrada["alimentador_geral"] = {
                "metodo": alim.get("metodo"),
                "temperatura_c": alim.get("temperatura_referencia_c"),
                "material": alim.get("material"),
                "isolacao": alim.get("isolacao"),
                "condutores_carregados": alim.get("condutores_carregados"),
                "fator_temperatura": alim.get("fator_temperatura"),
                "fator_agrupamento": alim.get("fator_agrupamento"),
                "comprimento_m": alim.get("comprimento_m"),
                "limite_queda_pct": alim.get("limite_queda_pct"),
                "queda_tensao_v": alim.get("queda_tensao_v"),
                "queda_tensao_pct": alim.get("queda_tensao_pct"),
                "secao_por_capacidade_mm2": alim.get("secao_por_capacidade_mm2"),
                "secao_por_queda_mm2": alim.get("secao_por_queda_mm2"),
                "secao_final_mm2": alim.get("secao_final_mm2"),
                "fase_mm2": alim.get("fase_mm2"),
                "neutro_mm2": alim.get("neutro_mm2"),
                "pe_mm2": alim.get("pe_mm2"),
                "iz_corrigida_a": alim.get("iz_corrigida_a"),
                "ib_a": alim.get("ib_a"),
                "in_a": alim.get("in_a"),
                "criterio_determinante": alim.get("criterio_determinante"),
                "atende_ib_in_iz": alim.get("atende_ib_in_iz"),
                "status_queda": alim.get("status_queda"),
            }
            rede_integrada["contexto_resultados_rede"] = contexto_resultados_rede(rede_integrada)
            config_atual[CHAVE_PARAMETROS_REDE] = rede_integrada
            st.session_state[chave_config] = dict(config_atual)
            parametros_projeto["parametros_rede"] = rede_integrada
            st.session_state[chave_parametros] = dict(parametros_projeto)

            # REV.213 — persistência imediata do snapshot fechado no QDC.
            # Na Rev.212 os dados existiam apenas no session_state; ao gerar o
            # Memorial por outro fluxo, o relatório podia reler do Supabase a
            # configuração anterior e concluir incorretamente que o alimentador
            # ainda não estava fechado. Persistimos somente quando o snapshot
            # mudou, evitando escrita desnecessária a cada rerun do Streamlit.
            config_persistida = dict((dados_obj or {}).get("config_interruptores", {}) or {})
            rede_persistida = dict(config_persistida.get(CHAVE_PARAMETROS_REDE, {}) or {})
            precisa_persistir_213 = (
                rede_persistida.get("demanda_fechada") != rede_integrada.get("demanda_fechada")
                or rede_persistida.get("alimentador_geral") != rede_integrada.get("alimentador_geral")
            )
            if precisa_persistir_213:
                try:
                    salvar_dados_projeto(
                        st.session_state.user_email,
                        st.session_state.projeto_ativo,
                        config_interruptores=dict(config_atual),
                    )
                    # Mantém o objeto carregado coerente durante o mesmo rerun.
                    dados_obj["config_interruptores"] = dict(config_atual)
                except Exception as e:
                    st.warning(
                        ":material/warning: O cálculo foi concluído, mas não foi possível persistir "
                        f"o fechamento do alimentador no projeto: {e}"
                    )

        renderizar_materiais(
            tabela_editada,
            config_atual,
            local_qdc,
            tensao_projeto=parametros_projeto["tensao_projeto"],
            pe_direito=parametros_projeto["pe_direito"],
            pagina="qdc"
        )

        return

    # --------------------------------------------------------
    # ETAPA 4 — INTERRUPTORES
    # --------------------------------------------------------
    if etapa == "💡 Interruptores":
        st.subheader(
            ":material/lightbulb: Posicionamento dos Interruptores"
        )
        st.caption(
            "Nos ambientes abaixo, organizados em **duas colunas**, escolha **diretamente na mini planta** "
            "quais portas receberão interruptores. Clique em uma porta para selecionar ou retirar a seleção."
        )

        config_interruptores = (
            renderizar_interruptores(
                dados_ambientes,
                config_atual,
                dxf_bytes=dxf_bytes
            )
        )

        # Preserva configurações reservadas enquanto
        # a etapa de interruptores é editada.
        if (
            CHAVE_TOMADAS_ALTAS
            in config_atual
        ):
            config_interruptores[
                CHAVE_TOMADAS_ALTAS
            ] = config_atual[
                CHAVE_TOMADAS_ALTAS
            ]

        if (
            CHAVE_PARAMETROS_REDE
            in config_atual
        ):
            config_interruptores[
                CHAVE_PARAMETROS_REDE
            ] = config_atual[
                CHAVE_PARAMETROS_REDE
            ]

        st.session_state[
            chave_config
        ] = config_interruptores

        return

    # --------------------------------------------------------
    # ETAPA 5 — TOMADAS ALTAS
    # --------------------------------------------------------
    if etapa == "🔌 Tomadas Altas":
        st.subheader(
            ":material/electrical_services: Posicionamento das Tomadas Altas"
        )
        st.caption(
            "Escolha na mini planta onde cada tomada alta será instalada. "
            "**Ar-condicionado** permanece centralizado no trecho escolhido. "
            "Para **chuveiro**, depois escolha também o ponto desejado na parede."
        )

        config_tomadas_altas = (
            renderizar_tomadas_altas(
                tabela_editada,
                config_atual,
                dxf_bytes=dxf_bytes
            )
        )

        config_atual[
            CHAVE_TOMADAS_ALTAS
        ] = config_tomadas_altas

        st.session_state[
            chave_config
        ] = config_atual

        return

    # --------------------------------------------------------
    # ETAPA 6 — DIMENSIONAMENTO DOS CIRCUITOS
    # --------------------------------------------------------
    if etapa == "⚙️ Dimensionamento":
        st.subheader(
            ":material/settings: Dimensionamento dos Circuitos"
        )

        st.markdown(
            "#### :material/layers: Método de instalação e temperatura"
        )

        metodo_opcoes = [
            "B1 — Condutores isolados em eletroduto embutido na parede",
            "B2 — Cabo multipolar em eletroduto embutido na parede",
        ]

        metodo_atual = str(
            st.session_state.get(
                "fase12_1_metodo_instalacao_rotulo",
                metodo_opcoes[0]
            )
            or metodo_opcoes[0]
        )

        if metodo_atual not in metodo_opcoes:
            metodo_atual = (
                metodo_opcoes[1]
                if metodo_atual.upper().startswith("B2")
                else metodo_opcoes[0]
            )

        metodo_selecionado = st.selectbox(
            "Método de instalação",
            metodo_opcoes,
            index=metodo_opcoes.index(
                metodo_atual
            ),
            key="fase13_3_metodo_instalacao_ui"
        )

        temperatura_selecionada = st.selectbox(
            "Temperatura ambiente de referência",
            [30, 35, 40, 45, 50, 55, 60],
            index=(
                [30, 35, 40, 45, 50, 55, 60].index(
                    int(
                        st.session_state.get(
                            "fase12_1_temperatura_ambiente",
                            30
                        )
                        or 30
                    )
                )
                if int(
                    st.session_state.get(
                        "fase12_1_temperatura_ambiente",
                        30
                    )
                    or 30
                )
                in [30, 35, 40, 45, 50, 55, 60]
                else 0
            ),
            format_func=lambda valor: f"{valor} °C",
            key="fase13_3_temperatura_ui"
        )

        st.session_state[
            "fase12_1_metodo_instalacao_rotulo"
        ] = metodo_selecionado

        st.session_state[
            "fase12_1_temperatura_ambiente"
        ] = temperatura_selecionada

        with st.expander(
            "ℹ️ Como escolher entre B1 e B2?",
            expanded=False
        ):
            st.markdown(
                "**B1:** condutores isolados individualmente dentro de "
                "eletroduto embutido na parede.\n\n"
                "**B2:** cabo multipolar dentro de eletroduto embutido "
                "na parede.\n\n"
                "A escolha altera a capacidade de condução usada no "
                "pré-dimensionamento. O sistema não deve assumir B1 "
                "silenciosamente quando o usuário pode definir o método."
            )

        if not local_qdc:
            st.warning(
                "Defina primeiro a posição do QDC."
            )
            return

        try:
            with st.spinner(
                "Calculando roteamento e dimensionamento elétrico..."
            ):
                _garantir_dimensionamento_fisico(
                    dxf_bytes,
                    tabela_editada,
                    local_qdc,
                    config_atual,
                    parametros_projeto
                )
        except Exception as exc:
            st.warning(
                "Não foi possível concluir o dimensionamento: "
                f"{exc}"
            )

        renderizar_materiais(
            tabela_editada,
            config_atual,
            local_qdc,
            tensao_projeto=parametros_projeto["tensao_projeto"],
            pe_direito=parametros_projeto["pe_direito"],
            pagina="dimensionamento"
        )
        return

    # --------------------------------------------------------
    # ETAPA 7 — ELETRODUTOS
    # --------------------------------------------------------
    if etapa == "🧵 Eletrodutos":
        st.subheader(
            ":material/cable: Eletrodutos e Rotas Físicas"
        )

        if not local_qdc:
            st.warning(
                "Defina primeiro a posição do QDC."
            )
            return

        try:
            with st.spinner(
                "Conferindo rotas, ocupação e agrupamento..."
            ):
                _garantir_dimensionamento_fisico(
                    dxf_bytes,
                    tabela_editada,
                    local_qdc,
                    config_atual,
                    parametros_projeto
                )
        except Exception as exc:
            st.warning(
                "Não foi possível concluir a análise dos eletrodutos: "
                f"{exc}"
            )

        renderizar_materiais(
            tabela_editada,
            config_atual,
            local_qdc,
            tensao_projeto=parametros_projeto["tensao_projeto"],
            pe_direito=parametros_projeto["pe_direito"],
            pagina="eletrodutos"
        )
        return

    # --------------------------------------------------------
    # ETAPA 8 — MATERIAIS
    # --------------------------------------------------------
    if etapa == "📦 Materiais":
        st.subheader(
            ":material/inventory_2: Quantitativo de Materiais"
        )
        st.caption(
            "Quantidades obtidas diretamente do projeto, com base no roteamento "
            "físico calculado automaticamente pelo sistema."
        )

        if dxf_bytes and local_qdc:
            try:
                with st.spinner(
                    "Atualizando quantitativo com as rotas físicas..."
                ):
                    _garantir_dimensionamento_fisico(
                        dxf_bytes,
                        tabela_editada,
                        local_qdc,
                        config_atual,
                        parametros_projeto
                    )
            except Exception as exc:
                st.warning(
                    "O quantitativo será exibido com os dados disponíveis. "
                    f"Detalhe: {exc}"
                )

        renderizar_materiais(
            tabela_editada,
            config_atual,
            local_qdc,
            tensao_projeto=parametros_projeto["tensao_projeto"],
            pe_direito=parametros_projeto["pe_direito"],
            pagina="materiais"
        )
        return

    # --------------------------------------------------------
    # ETAPA 8 — VISUALIZAÇÃO 3D (13.6.377)
    # Liberada somente com o DXF efetivamente gerado nesta versão.
    # --------------------------------------------------------
    if etapa == "🧊 Visualização 3D":
        cad_3d = st.session_state.get("cad_gerado_bytes")
        cad_3d_valido = bool(
            cad_3d
            and st.session_state.get("cad_gerado_projeto")
                == st.session_state.get("projeto_ativo")
            and st.session_state.get("cad_gerado_versao")
                == VERSAO_SISTEMA
            and st.session_state.get("cad_gerado_assinatura")
        )
        if not cad_3d_valido:
            modelo_3d_salvo = _snapshot_3d_projeto()
            if modelo_3d_salvo is None:
                st.info(
                    "Gere o Projeto CAD na etapa anterior para liberar "
                    "a visualização 3D."
                )
                return
            renderizar_visualizacao_3d(snapshot=modelo_3d_salvo)
            return

        resumo_3d = st.session_state.get("dimensionamento_rotas")
        if not (
            st.session_state.get("dimensionamento_rotas_projeto")
            == st.session_state.get("projeto_ativo")
            and isinstance(resumo_3d, dict)
        ):
            resumo_3d = None

        renderizar_visualizacao_3d(
            dxf_data=bytes(cad_3d),
            pe_direito=parametros_projeto["pe_direito"],
            resumo_rotas=resumo_3d
        )
        return

    # --------------------------------------------------------
    # ETAPA 9 — SALVAR / EXPORTAR / GERAR CAD
    # --------------------------------------------------------
    if etapa == "📐 Gerar Projeto":
        st.subheader(
            ":material/architecture: Salvar e Gerar Projeto"
        )

        st.caption(
            "Revise as etapas anteriores e, quando estiver tudo "
            "correto, salve as configurações e gere os arquivos."
        )

        # REV.231 — o Memorial usa exatamente o mesmo roteamento físico
        # já empregado pelo Quantitativo de Materiais, mesmo sem exportar o DXF.
        resumo_rotas_memorial = None
        if dxf_bytes and local_qdc:
            try:
                resumo_rotas_memorial = _garantir_dimensionamento_fisico(
                    dxf_bytes,
                    tabela_editada,
                    local_qdc,
                    config_atual,
                    parametros_projeto
                )
            except Exception:
                # Mantém o fluxo de geração disponível; o Memorial exibirá
                # os dados que estiverem efetivamente calculados.
                resumo_rotas_memorial = st.session_state.get("dimensionamento_rotas")

        renderizar_salvar_e_gerar_cad(
            dxf_bytes=dxf_bytes,
            tabela_editada=tabela_editada,
            local_qdc=local_qdc,
            config_interruptores_usuario=(
                config_atual
            ),
            tensao_projeto=(
                parametros_projeto[
                    "tensao_projeto"
                ]
            ),
            pe_direito=(
                parametros_projeto[
                    "pe_direito"
                ]
            ),
            resumo_rotas=resumo_rotas_memorial
        )

        return

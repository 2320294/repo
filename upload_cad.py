from concessionarias import normalizar_parametros_rede
import os
import tempfile

import streamlit as st

import motores

from versao import VERSAO_SISTEMA

from database import (
    salvar_dados_projeto,
    listar_projetos,
    salvar_modelo_3d
)

from link_projeto import montar_url_3d

from exportacoes import (
    gerar_memorial_pdf
)

from plotagem_pdf import gerar_pdf_projeto
from etiquetas_qdc import gerar_pdf_etiquetas_qdc
from demanda_qdc import calcular_demanda_qdc
from concessionarias import CHAVE_PARAMETROS_REDE


def pendencia_exportacao_enel(tabela, config):
    """Revalida o ensaio Enel sem reutilizar a demanda congelada."""
    rede = dict((config or {}).get(CHAVE_PARAMETROS_REDE, {}) or {})
    from normativo_neoenergia import perfil_bloco_neoenergia
    if perfil_bloco_neoenergia({"concessionaria":rede.get("perfil_normativo_concessionaria")}):
        return "Distribuidora Neoenergia em cadastro documental; cálculo e exportação ainda não liberados."
    from normativo_enel import METODO_DECLARADO
    enel = (str(rede.get("perfil_normativo_concessionaria") or "").casefold() == "enel são paulo"
            or rede.get("metodo_demanda") == METODO_DECLARADO
            or bool(rede.get("enel_ensaio_admin")))
    try:
        from perfis_normativos import perfil_por_id
        from normativo_enel import perfil_enel_sp
        perfil_atual_exportacao = perfil_por_id(rede.get("perfil_normativo_id"))
        if perfil_bloco_neoenergia(perfil_atual_exportacao):
            return "Distribuidora Neoenergia em cadastro documental; cálculo e exportação ainda não liberados."
        enel = enel or perfil_enel_sp(perfil_atual_exportacao)
    except Exception:
        pass
    if not enel:
        return None
    try:
        import math
        demanda = calcular_demanda_qdc(tabela, rede)
        valores = [demanda.get(k) for k in ("potencia_demanda_w", "corrente_demanda_a", "disjuntor_geral_a")]
        if demanda.get("status") == "ok" and all(
            not isinstance(v, bool) and v is not None and math.isfinite(float(v)) and float(v) > 0
            for v in valores
        ):
            return None
        return demanda.get("observacao") or "Demanda ou disjuntor geral pendente de conferência."
    except Exception:
        return "Não foi possível validar a demanda e o disjuntor geral da Enel. Confira os parâmetros."


def assinatura_arquivos_projeto(dxf_bytes, tabela, local_qdc, config, tensao, pe_direito):
    """Vincula os downloads aos dados usados na geração concluída."""
    import hashlib
    import json
    origem = (
        hashlib.sha256(bytes(dxf_bytes or b"" )).hexdigest(),
        st.session_state.get("projeto_ativo"), VERSAO_SISTEMA,
        tabela, local_qdc, config, tensao, pe_direito,
        st.session_state.get("fase12_1_metodo_instalacao_rotulo", "B1"),
        st.session_state.get("fase12_1_temperatura_ambiente", 30),
    )
    return hashlib.sha256(json.dumps(origem, sort_keys=True, default=str,
                                    ensure_ascii=False).encode()).hexdigest()


def calcular_rotas_antes_do_dxf(
    dxf_bytes, tabela_editada, local_qdc,
    config_interruptores_usuario, tensao_projeto=220, pe_direito=2.80,
    metodo_instalacao="B1", temperatura_ambiente_c=30
):
    """Fase 13.6 Rev.124: calcula o resumo físico antes da exportação do DXF."""
    if not dxf_bytes or not local_qdc:
        return None
    resultado = motores.gerar_cad_unifilar(
        dxf_bytes=dxf_bytes,
        dados_editados=tabela_editada,
        local_qdc=local_qdc,
        config_interruptores=config_interruptores_usuario,
        tensao_projeto=tensao_projeto,
        pe_direito=pe_direito,
        retornar_resumo_rotas=True,
        metodo_instalacao=metodo_instalacao,
        temperatura_ambiente_c=temperatura_ambiente_c,
    )
    if isinstance(resultado, tuple) and len(resultado) == 2:
        if isinstance(resultado[1], dict):
            return resultado[1]
    return None


def renderizar_upload_dxf(
    dxf_bytes,
    dados_ambientes,
    config_salva
):
    """
    Upload inicial / substituição do DXF.

    Fase 13.6 Rev.124:
    - o file_uploader recebe uma chave com nonce;
    - após salvar com sucesso, o nonce é incrementado;
    - no rerun seguinte, nasce um uploader novo e vazio;
    - o mesmo arquivo não é processado repetidamente;
    - elimina o ciclo contínuo de rerun ("bicicletinha").
    """

    tem_dxf_salvo = (
        dxf_bytes is not None
        and len(dados_ambientes) > 0
    )

    # Mensagem flash exibida somente depois do rerun de sucesso.
    mensagem_flash = st.session_state.pop(
        "mensagem_upload_dxf",
        None
    )

    if mensagem_flash:
        st.success(mensagem_flash)

    # --------------------------------------------------------
    # UPLOAD INICIAL
    # --------------------------------------------------------
    if not tem_dxf_salvo:
        st.subheader(
            ":material/folder_open: Enviar Planta Base (Formato DXF)"
        )

        nonce_inicial = st.session_state.get(
            "upload_inicial_nonce",
            0
        )

        uploaded_file = st.file_uploader(
            "Envie o arquivo DXF para iniciar "
            "o dimensionamento:",
            type=["dxf"],
            key=f"upload_inicial_{nonce_inicial}"
        )

        if uploaded_file is not None:
            novo_dxf = uploaded_file.getvalue()

            try:
                with tempfile.NamedTemporaryFile(
                    delete=False,
                    suffix=".dxf"
                ) as tmp:
                    tmp.write(novo_dxf)
                    tmp_path = tmp.name

                try:
                    novos_dados = motores.processar_dxf(
                        tmp_path
                    )
                finally:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)

                salvar_dados_projeto(
                    st.session_state.user_email,
                    st.session_state.projeto_ativo,
                    dxf_bytes=novo_dxf,
                    tabela_editada=novos_dados,
                    config_interruptores=config_salva
                )

                # Fase 13.6 Rev.242 — no primeiro DXF de um projeto novo,
                # o cache da Etapa 2 já havia sido inicializado vazio antes
                # do upload. Sincroniza imediatamente com os ambientes/cargas
                # recém-processados para que o rerun abra a tabela preenchida.
                projeto_cache = str(
                    st.session_state.get(
                        "projeto_ativo",
                        "SEM_PROJETO"
                    )
                )
                chave_tabela_cache = (
                    f"fase8_16_{projeto_cache}_tabela_editada"
                )
                st.session_state[chave_tabela_cache] = list(
                    novos_dados or []
                )

                # Troca a chave do uploader ANTES do rerun.
                st.session_state[
                    "upload_inicial_nonce"
                ] = nonce_inicial + 1

                st.session_state[
                    "mensagem_upload_dxf"
                ] = (
                    ":material/check_circle: Planta baixa processada e "
                    "salva no Supabase!"
                )

                st.rerun()

            except Exception as e:
                st.error(
                    f":material/error: Erro ao processar/salvar "
                    f"o DXF: {e}"
                )

        return False

    # --------------------------------------------------------
    # SUBSTITUIÇÃO / REENVIO
    # --------------------------------------------------------
    with st.expander(
        ":material/autorenew: Reenviar / Substituir Planta Baixa (DXF)"
    ):
        st.markdown(
            "Envie um novo DXF caso a geometria "
            "tenha sido alterada."
        )

        nonce_substituicao = st.session_state.get(
            "upload_substituicao_nonce",
            0
        )

        novo_uploaded_file = st.file_uploader(
            "Envie a nova planta base (.dxf):",
            type=["dxf"],
            key=(
                "upload_substituicao_"
                f"{nonce_substituicao}"
            )
        )

        if novo_uploaded_file is not None:
            novo_dxf = novo_uploaded_file.getvalue()

            try:
                with tempfile.NamedTemporaryFile(
                    delete=False,
                    suffix=".dxf"
                ) as tmp:
                    tmp.write(novo_dxf)
                    tmp_path = tmp.name

                try:
                    novos_dados = motores.processar_dxf(
                        tmp_path
                    )
                finally:
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)

                salvar_dados_projeto(
                    st.session_state.user_email,
                    st.session_state.projeto_ativo,
                    dxf_bytes=novo_dxf,
                    tabela_editada=novos_dados,
                    config_interruptores=config_salva
                )

                # Fase 13.6 Rev.129 — sincroniza imediatamente o cache
                # local da tabela com o DXF recém-processado. Antes, o
                # Supabase recebia HALL corretamente, mas a sessão ativa
                # continuava exibindo a tabela anterior (ex.: QUARTO 2)
                # até o cache do projeto ser descartado.
                projeto_cache = str(
                    st.session_state.get(
                        "projeto_ativo",
                        "SEM_PROJETO"
                    )
                )
                chave_tabela_cache = (
                    f"fase8_16_{projeto_cache}_tabela_editada"
                )
                st.session_state[chave_tabela_cache] = list(
                    novos_dados or []
                )

                # PONTO PRINCIPAL DA CORREÇÃO:
                # cria uma nova chave de uploader no próximo ciclo.
                # Assim o arquivo recém-enviado não reaparece como
                # novo input e não dispara processamento infinito.
                st.session_state[
                    "upload_substituicao_nonce"
                ] = nonce_substituicao + 1

                st.session_state[
                    "mensagem_upload_dxf"
                ] = (
                    ":material/check_circle: Nova planta baixa substituída "
                    "no Supabase!"
                )

                st.rerun()

            except Exception as e:
                st.error(
                    f":material/error: Erro ao substituir "
                    f"o DXF: {e}"
                )

    return True

def _id_projeto_ativo():
    """Id do projeto ativo do usuário (usado no link/QR Code da Visualização 3D)."""
    try:
        email = st.session_state.get("user_email")
        nome = st.session_state.get("projeto_ativo")
        for projeto in listar_projetos(email) or []:
            if projeto.get("nome_projeto") == nome:
                return projeto.get("id")
    except Exception:
        pass
    return None


def _url_3d_do_projeto():
    """Link que abre o projeto ativo na Visualização 3D (None se não for possível)."""
    cache = st.session_state.get("_url_3d_projeto")
    nome = st.session_state.get("projeto_ativo")
    if cache and cache.get("projeto") == nome:
        return cache.get("url")
    url = montar_url_3d(_id_projeto_ativo())
    st.session_state["_url_3d_projeto"] = {"projeto": nome, "url": url}
    return url


def _salvar_modelo_3d_do_projeto(cad_bytes, pe_direito, resumo_rotas):
    """Guarda os dados da 3D no projeto, para o QR Code abrir sem gerar o CAD de novo."""
    from visualizacao_3d import gerar_snapshot_b64, ler_snapshot
    b64 = gerar_snapshot_b64(cad_bytes, pe_direito, resumo_rotas, VERSAO_SISTEMA)
    email = st.session_state.get("user_email")
    nome = st.session_state.get("projeto_ativo")
    gravou = bool(salvar_modelo_3d(email, nome, b64))
    if gravou:
        st.session_state["_modelo_3d_cache"] = {
            "email": email, "projeto": nome, "modelo": ler_snapshot(b64),
        }
    return gravou


def renderizar_salvar_e_gerar_cad(
    dxf_bytes,
    tabela_editada,
    local_qdc,
    config_interruptores_usuario,
    tensao_projeto,
    pe_direito,
    resumo_rotas=None
):

    st.subheader(
        ":material/save: Finalização do Projeto"
    )

    # Rev.241: confirmação visual temporária após o salvamento.
    # A tarjeta é renderizada no ciclo seguinte ao rerun e some visualmente
    # após 2 segundos, sem bloquear a execução do Streamlit com time.sleep().
    if st.session_state.pop("mostrar_sucesso_salvar_projeto", False):
        st.markdown(
            """
            <style>
            @keyframes autoeletricaSalvarFadeOut {
                0%, 82% { opacity: 1; max-height: 90px; margin-bottom: 1rem; }
                100% { opacity: 0; max-height: 0; margin-bottom: 0; padding-top: 0; padding-bottom: 0; border-width: 0; }
            }
            .autoeletrica-salvar-sucesso {
                box-sizing: border-box;
                width: 100%;
                padding: 0.95rem 1rem;
                margin: 0 0 1rem 0;
                border: 1px solid rgba(33, 195, 84, 0.22);
                border-radius: 0.5rem;
                background: #dff6e7;
                color: #0f7a34;
                overflow: hidden;
                animation: autoeletricaSalvarFadeOut 2s ease forwards;
            }
            </style>
            <div class="autoeletrica-salvar-sucesso">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" style="vertical-align:-3px;margin-right:6px"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2zm-2 15l-5-5 1.41-1.41L10 14.17l7.59-7.59L19 8l-9 9z"/></svg>Alterações do projeto salvas com sucesso!
            </div>
            """,
            unsafe_allow_html=True,
        )

    if st.button(
        ":material/save: Salvar Alterações do Projeto",
        use_container_width=True
    ):
        try:
            salvar_dados_projeto(
                st.session_state.user_email,
                st.session_state.projeto_ativo,
                tabela_editada=tabela_editada,
                local_qdc=local_qdc,
                config_interruptores=config_interruptores_usuario,
                tensao_projeto=tensao_projeto,
                pe_direito=pe_direito
            )
            # A mensagem é exibida no ciclo seguinte para não desaparecer
            # imediatamente quando o Streamlit executa o rerun.
            st.session_state["mostrar_sucesso_salvar_projeto"] = True
            st.rerun()
        except Exception as e:
            st.error(
                f":material/error: Erro ao salvar alterações: {e}"
            )

    st.markdown(
        "### Projeto Unifilar (DXF)"
    )

    VERSAO_CAD = VERSAO_SISTEMA

    def assinatura_atual():
        return assinatura_arquivos_projeto(
            dxf_bytes, tabela_editada, local_qdc, config_interruptores_usuario,
            tensao_projeto, pe_direito,
        )


    # Nunca reaproveita CAD de uma fase anterior. Ao detectar mudança de
    # versão, descarta o arquivo persistido e exige uma nova geração.
    if st.session_state.get("cad_gerado_versao") != VERSAO_CAD:
        st.session_state.pop("cad_gerado_bytes", None)
        st.session_state.pop("cad_gerado_projeto", None)
        st.session_state.pop("cad_gerado_tamanho", None)
        st.session_state.pop("cad_gerado_versao", None)
        st.session_state.pop("dimensionamento_rotas", None)
        st.session_state.pop("dimensionamento_rotas_projeto", None)
        st.session_state.pop("dimensionamento_rotas_versao", None)

    # --------------------------------------------------------
    # O clique apenas grava uma solicitação persistente.
    # Em alguns reruns do Streamlit, executar todo o CAD dentro
    # do retorno booleano de st.button() pode fazer o evento se
    # perder. O session_state evita isso.
    # --------------------------------------------------------
    if "solicitar_geracao_cad" not in st.session_state:
        st.session_state["solicitar_geracao_cad"] = False

    # Indicadores locais desta execução. Não ficam persistidos entre
    # reruns, portanto a mensagem de sucesso só aparece imediatamente
    # após um clique real em "Gerar CAD".
    cad_gerado_neste_ciclo = bool(
        st.session_state.pop("mostrar_sucesso_cad_proximo_rerun", False)
    )
    erro_cad_neste_ciclo = None

    pendencia_enel = pendencia_exportacao_enel(tabela_editada, config_interruptores_usuario)
    if pendencia_enel:
        st.warning(f"Geração e downloads indisponíveis: {pendencia_enel} Você pode salvar o projeto e continuar depois.")
        st.session_state["solicitar_geracao_cad"] = False
        cad_gerado_neste_ciclo = False

    if st.button(
        ":material/rocket_launch: Gerar CAD (Atualizado)",
        type="primary",
        use_container_width=True,
        key="btn_gerar_cad_atualizado",
        disabled=bool(pendencia_enel),
    ):
        st.session_state["solicitar_geracao_cad"] = True
        st.session_state.pop("cad_gerado_erro", None)

    # A geração acontece fora do bloco do botão, usando o estado
    # persistente. Dessa forma, mesmo que haja rerun, a solicitação
    # continua verdadeira até o processamento terminar.
    if not pendencia_enel and st.session_state.get("solicitar_geracao_cad", False):
        if not dxf_bytes:
            st.session_state["solicitar_geracao_cad"] = False
            erro_cad_neste_ciclo = (
                "Nenhum arquivo DXF associado ao projeto."
            )
        else:
            try:
                with st.spinner("Gerando o projeto CAD atualizado..."):
                    salvar_dados_projeto(
                        st.session_state.user_email,
                        st.session_state.projeto_ativo,
                        tabela_editada=tabela_editada,
                        local_qdc=local_qdc,
                        config_interruptores=(
                            config_interruptores_usuario
                        ),
                        tensao_projeto=tensao_projeto,
                        pe_direito=pe_direito,
                    )

                    rotulo_metodo_capacidade = str(
                        st.session_state.get(
                            "fase12_1_metodo_instalacao_rotulo",
                            "B1"
                        )
                        or "B1"
                    )
                    metodo_capacidade = (
                        "B2"
                        if rotulo_metodo_capacidade.upper().startswith("B2")
                        else "B1"
                    )
                    temperatura_capacidade = int(
                        st.session_state.get(
                            "fase12_1_temperatura_ambiente",
                            30
                        )
                        or 30
                    )

                    resultado_cad = motores.gerar_cad_unifilar(
                        dxf_bytes=dxf_bytes,
                        dados_editados=tabela_editada,
                        local_qdc=local_qdc,
                        config_interruptores=(
                            config_interruptores_usuario
                        ),
                        tensao_projeto=tensao_projeto,
                        pe_direito=pe_direito,
                        retornar_resumo_rotas=True,
                        metodo_instalacao=metodo_capacidade,
                        temperatura_ambiente_c=temperatura_capacidade,
                    )

                    if (
                        isinstance(
                            resultado_cad,
                            tuple
                        )
                        and len(
                            resultado_cad
                        ) == 2
                    ):
                        (
                            cad_bytes_out,
                            resumo_rotas
                        ) = resultado_cad
                    else:
                        cad_bytes_out = resultado_cad
                        resumo_rotas = None

                    if cad_bytes_out is None:
                        raise RuntimeError(
                            "A rotina gerar_cad_unifilar retornou vazio."
                        )

                    # Garante bytes reais para o download.
                    if isinstance(cad_bytes_out, bytearray):
                        cad_bytes_out = bytes(cad_bytes_out)
                    elif not isinstance(cad_bytes_out, bytes):
                        try:
                            cad_bytes_out = bytes(cad_bytes_out)
                        except Exception as exc:
                            raise TypeError(
                                "O CAD foi gerado em um formato que não "
                                "pode ser baixado como arquivo DXF."
                            ) from exc

                    if len(cad_bytes_out) == 0:
                        raise RuntimeError(
                            "O arquivo DXF gerado ficou vazio."
                        )

                st.session_state["cad_gerado_bytes"] = cad_bytes_out
                st.session_state["cad_gerado_projeto"] = (
                    st.session_state.projeto_ativo
                )
                st.session_state["cad_gerado_tamanho"] = len(
                    cad_bytes_out
                )
                st.session_state["cad_gerado_versao"] = VERSAO_CAD

                if resumo_rotas:
                    st.session_state[
                        "dimensionamento_rotas"
                    ] = resumo_rotas
                    st.session_state[
                        "dimensionamento_rotas_projeto"
                    ] = st.session_state.projeto_ativo
                    st.session_state[
                        "dimensionamento_rotas_versao"
                    ] = VERSAO_CAD

                # 13.6.377: dados da Visualização 3D salvos com o projeto (QR Code do PDF).
                # Falhar aqui nunca pode invalidar o CAD já gerado.
                try:
                    modelo_3d_ok = _salvar_modelo_3d_do_projeto(
                        bytes(cad_bytes_out), pe_direito, resumo_rotas
                    )
                except Exception:
                    modelo_3d_ok = False
                st.session_state["modelo_3d_publico_ok"] = {
                    "projeto": st.session_state.get("projeto_ativo"),
                    "ok": bool(modelo_3d_ok),
                }

                st.session_state["cad_gerado_assinatura"] = assinatura_atual()
                st.session_state.pop("cad_gerado_erro", None)
                cad_gerado_neste_ciclo = True

            except Exception as e:
                st.session_state.pop("cad_gerado_bytes", None)
                st.session_state.pop("cad_gerado_projeto", None)
                st.session_state.pop("cad_gerado_tamanho", None)
                st.session_state.pop("cad_gerado_versao", None)
                erro_cad_neste_ciclo = str(e)

            finally:
                # Só libera a solicitação depois que tentou processar.
                st.session_state["solicitar_geracao_cad"] = False

            # Rev.234: após concluir o CAD com sucesso, força um único rerun
            # controlado. Assim Plotagem e Etiquetas são montadas no mesmo
            # ciclo, já com todo o estado do CAD/roteamento consolidado.
            if cad_gerado_neste_ciclo and not erro_cad_neste_ciclo:
                st.session_state["mostrar_sucesso_cad_proximo_rerun"] = True
                st.rerun()

    if erro_cad_neste_ciclo:
        st.error(
            f":material/error: Erro ao gerar o arquivo CAD 13.6.377: "
            f"{erro_cad_neste_ciclo}"
        )

    cad_salvo = st.session_state.get("cad_gerado_bytes")
    projeto_cad = st.session_state.get("cad_gerado_projeto")

    if (
        cad_salvo
        and not pendencia_enel
        and projeto_cad == st.session_state.projeto_ativo
        and st.session_state.get("cad_gerado_versao") == VERSAO_CAD
        and st.session_state.get("cad_gerado_assinatura") == assinatura_atual()
    ):
        nome_seguro = str(
            st.session_state.projeto_ativo
        ).strip() or "Projeto"

        tamanho = st.session_state.get("cad_gerado_tamanho", len(cad_salvo))

        # A mensagem verde aparece SOMENTE no rerun provocado pelo clique
        # em Gerar CAD. O arquivo continua guardado para download.
        if cad_gerado_neste_ciclo:
            st.success(
                f":material/check_circle: Projeto CAD gerado com sucesso! "
                f"Arquivo preparado ({tamanho / 1024:.1f} KB)."
            )

        st.download_button(
            label=":material/download: Baixar Projeto DXF Atualizado",
            data=bytes(cad_salvo),
            file_name=(
                f"{nome_seguro}_Projeto_Eletrico_13_6_377.dxf"
            ),
            # application/octet-stream força o navegador a tratar o DXF
            # como arquivo para download, sem tentar interpretá-lo.
            mime="application/octet-stream",
            use_container_width=True,
            key="download_cad_atualizado",
            # Fase 13.6 Rev.124:
            # impede o rerun do Streamlit no clique do download.
            # O rerun podia reconstruir a página antes de o navegador
            # iniciar a transferência do DXF.
            on_click="ignore",
        )

        # Rev.235: prepara os dois produtos ANTES de renderizar qualquer
        # bloco visual. O Streamlit envia elementos progressivamente; portanto,
        # se a Plotagem fosse renderizada antes do preparo das etiquetas, ela
        # apareceria sozinha durante alguns instantes. Agora a interface só é
        # montada depois que ambos os estados foram consolidados.
        pdf_bytes = None
        erro_memorial = None
        pdf_projeto = None
        erro_pdf_projeto = None
        pdf_etiquetas = None
        erro_etiquetas = None
        etiquetas_disponiveis = False

        # Reutiliza os PDFs apenas enquanto todos os dados de origem coincidirem.
        import hashlib
        import pickle
        chave_preparo = hashlib.sha256(pickle.dumps((
            bytes(cad_salvo), nome_seguro, VERSAO_CAD, VERSAO_SISTEMA,
            config_interruptores_usuario, tabela_editada,
            st.session_state.get("dimensionamento_rotas", {}),
            assinatura_atual(),
            _url_3d_do_projeto(),
        ), protocol=4)).hexdigest()
        preparo_anterior = st.session_state.get("pdfs_projeto_preparados", {})
        if preparo_anterior.get("chave") == chave_preparo:
            pdf_bytes = preparo_anterior["pdf_memorial"]
            pdf_projeto = preparo_anterior["pdf_projeto"]
            pdf_etiquetas = preparo_anterior["pdf_etiquetas"]
            etiquetas_disponiveis = preparo_anterior["etiquetas_disponiveis"]
        else:
            with st.spinner("Preparando PDFs do Projeto, Memorial Descritivo e Etiquetas do QDC..."):
                try:
                    pdf_projeto = gerar_pdf_projeto(
                        dxf_bytes=bytes(cad_salvo),
                        nome_projeto=nome_seguro,
                        versao=VERSAO_CAD,
                        url_3d=_url_3d_do_projeto(),
                    )
                except Exception as exc:
                    erro_pdf_projeto = str(exc)

                try:
                    resumo_dim = st.session_state.get("dimensionamento_rotas", {}) or {}
                    circuitos_etiquetas = (
                        resumo_dim.get("circuitos_dimensionados_finais")
                        or resumo_dim.get("circuitos_corrigidos")
                        or []
                    )
                    if circuitos_etiquetas:
                        parametros_rede = normalizar_parametros_rede((config_interruptores_usuario or {}).get(CHAVE_PARAMETROS_REDE, {}) or {})
                        demanda = dict(parametros_rede.get("demanda_fechada", {}) or {})
                        if not demanda:
                            demanda = calcular_demanda_qdc(tabela_editada, parametros_rede)
                        tipo_rede = str(parametros_rede.get("tipo_fornecimento", "") or "")
                        polos_dg = 3 if "Trif" in tipo_rede else (2 if "Bif" in tipo_rede else 1)
                        pdf_etiquetas = gerar_pdf_etiquetas_qdc(
                            nome_projeto=st.session_state.projeto_ativo,
                            circuitos=circuitos_etiquetas,
                            disjuntor_geral_a=demanda.get("disjuntor_geral_a"),
                            polos_geral=polos_dg,
                            versao=VERSAO_SISTEMA,
                            mapa_fisico=resumo_dim.get("mapa_fisico_qdc"),
                            ambientes_projeto=[row.get("Ambiente", "") for row in tabela_editada],
                        )
                        etiquetas_disponiveis = True
                    else:
                        erro_etiquetas = (
                            "Consolidando os circuitos definitivos para preparar a identificação do QDC."
                        )
                except Exception as exc:
                    erro_etiquetas = str(exc)

            # O memorial usa o resumo definitivo do mesmo DXF concluído.
            try:
                pdf_bytes = gerar_memorial_pdf(
                    nome_projeto=nome_seguro,
                    tabela_editada=tabela_editada,
                    config_interruptores_usuario=config_interruptores_usuario,
                    local_qdc=local_qdc,
                    tensao_projeto=tensao_projeto,
                    pe_direito=pe_direito,
                    resumo_rotas=st.session_state.get("dimensionamento_rotas", {}) or {},
                    materiais_snapshot=(
                        st.session_state.get("materiais_quantitativo_final")
                        if st.session_state.get("materiais_quantitativo_projeto") == st.session_state.get("projeto_ativo")
                        and st.session_state.get("materiais_quantitativo_versao") == VERSAO_SISTEMA
                        else None
                    ),
                )
            except Exception as exc:
                erro_memorial = str(exc)

            # Falhas não são guardadas: uma nova execução poderá tentar novamente.
            if pdf_projeto is not None and pdf_etiquetas is not None and pdf_bytes is not None:
                st.session_state["pdfs_projeto_preparados"] = {
                    "chave": chave_preparo,
                    "pdf_memorial": pdf_bytes,
                    "pdf_projeto": pdf_projeto,
                    "pdf_etiquetas": pdf_etiquetas,
                    "etiquetas_disponiveis": etiquetas_disponiveis,
                }

        st.markdown("### :material/description: Memorial Descritivo (PDF)")
        if pdf_bytes is not None:
            st.download_button(
                label=":material/description: Baixar Memorial Descritivo (PDF)",
                data=pdf_bytes,
                file_name=f"{nome_seguro}_Memorial_Descritivo.pdf",
                mime="application/pdf",
                use_container_width=True,
                key="download_memorial_projeto",
                on_click="ignore",
            )
        else:
            st.error(f"Erro ao preparar memorial PDF: {erro_memorial or 'erro não identificado'}")

        # Somente agora os dois blocos são inseridos na página, juntos.
        col_plotagem, col_qdc = st.columns(2, gap="large")

        with col_plotagem:
            st.markdown("### :material/print: Plotagem do Projeto (PDF)")
            st.caption(
                "Gera pranchas A3 separadas por conteúdo (planta, QDC e legendas), "
                "com enquadramento independente a partir do DXF final, sem alterar o arquivo CAD."
            )
            _estado_3d = st.session_state.get("modelo_3d_publico_ok") or {}
            if _estado_3d.get("projeto") == st.session_state.get("projeto_ativo"):
                if _estado_3d.get("ok"):
                    st.caption(
                        ":material/qr_code_2: O QR Code do PDF abre a Visualização 3D "
                        "deste projeto, sem login (somente leitura), sempre com a última "
                        "versão gerada."
                    )
                else:
                    st.warning(
                        "Não foi possível atualizar a Visualização 3D pública deste projeto. "
                        "O QR Code do PDF pode mostrar a versão anterior; gere o projeto de novo."
                    )
            if pdf_projeto is not None:
                st.download_button(
                    label=":material/description: Gerar / Baixar PDF do Projeto",
                    data=pdf_projeto,
                    file_name=f"{nome_seguro}_Projeto_Eletrico.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key="download_pdf_projeto",
                    on_click="ignore",
                )
            else:
                st.warning(
                    "Não foi possível preparar a plotagem PDF deste DXF. "
                    f"Detalhe: {erro_pdf_projeto or 'erro não identificado'}"
                )

        with col_qdc:
            st.markdown("### :material/sell: Etiquetas de Identificação do QDC")
            st.caption(
                "Gera etiquetas em folha A4 para facilitar identificação dos disjuntores "
                "e tabela para a porta do QDC."
            )
            if etiquetas_disponiveis and pdf_etiquetas is not None:
                st.download_button(
                    label=":material/sell: Gerar / Baixar Etiquetas do QDC",
                    data=pdf_etiquetas,
                    file_name=f"{st.session_state.projeto_ativo}_Etiquetas_QDC.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                    key="download_etiquetas_qdc",
                    on_click="ignore",
                )
            else:
                st.info(
                    f":material/hourglass_empty: {erro_etiquetas or 'Preparando a identificação do QDC.'}"
                )
    else:
        st.info(
            ":material/hourglass_empty: Gere o projeto DXF com os dados atuais para liberar os downloads do projeto, "
            "Memorial Descritivo, Plotagem PDF e Etiquetas do QDC."
        )

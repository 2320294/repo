from config import obter_supabase


def _db():
    return obter_supabase()


# ============================================================
# USUÁRIOS
# ============================================================

def buscar_usuario(email, senha):
    resposta = (
        _db()
        .table("usuarios")
        .select("id,nome,email,senha")
        .eq("email", email.strip())
        .eq("senha", senha)
        .limit(1)
        .execute()
    )

    return (
        resposta.data[0]
        if resposta.data
        else None
    )


def cadastrar_usuario(nome, email, senha):
    email = email.strip()

    existente = (
        _db()
        .table("usuarios")
        .select("id")
        .eq("email", email)
        .limit(1)
        .execute()
    )

    if existente.data:
        return False, "E-mail já cadastrado."

    (
        _db()
        .table("usuarios")
        .insert({
            "nome": nome.strip(),
            "email": email,
            "senha": senha
        })
        .execute()
    )

    return True, "Conta criada! Faça login."


# ============================================================
# PROJETOS
# ============================================================

def listar_projetos(email):
    resposta = (
        _db()
        .table("projetos")
        .select(
            "id,user_email,nome_projeto,created_at"
        )
        .eq("user_email", email)
        .order("nome_projeto")
        .execute()
    )

    return resposta.data or []


def buscar_projeto(email, nome_projeto):
    projeto = (
        _db()
        .table("projetos")
        .select(
            "id,user_email,nome_projeto,created_at"
        )
        .eq("user_email", email)
        .eq("nome_projeto", nome_projeto)
        .limit(1)
        .execute()
    )

    if not projeto.data:
        return None, None

    projeto = projeto.data[0]

    dados = (
        _db()
        .table("dados_projetos")
        .select(
            "id,user_email,nome_projeto,dxf_bytes,"
            "tabela_editada,local_qdc,config_interruptores,"
            "tensao_projeto,pe_direito,created_at"
        )
        .eq("user_email", email)
        .eq("nome_projeto", nome_projeto)
        .order("id", desc=True)
        .limit(1)
        .execute()
    )

    dados = (
        dados.data[0]
        if dados.data
        else None
    )

    return projeto, dados


def criar_projeto(email, nome_projeto):
    nome_projeto = nome_projeto.strip()

    existentes = listar_projetos(email)

    if any(
        p.get("nome_projeto") == nome_projeto
        for p in existentes
    ):
        return False, "Já existe um projeto com esse nome."

    (
        _db()
        .table("projetos")
        .insert({
            "user_email": email,
            "nome_projeto": nome_projeto
        })
        .execute()
    )

    (
        _db()
        .table("dados_projetos")
        .insert({
            "user_email": email,
            "nome_projeto": nome_projeto,
            "dxf_bytes": None,
            "tabela_editada": [],
            "local_qdc": None,
            "config_interruptores": {},
            "tensao_projeto": 110,
            "pe_direito": 2.80
        })
        .execute()
    )

    return True, "Projeto cadastrado e selecionado!"


def apagar_projeto(email, nome_projeto):
    (
        _db()
        .table("dados_projetos")
        .delete()
        .eq("user_email", email)
        .eq("nome_projeto", nome_projeto)
        .execute()
    )

    (
        _db()
        .table("projetos")
        .delete()
        .eq("user_email", email)
        .eq("nome_projeto", nome_projeto)
        .execute()
    )


def salvar_dados_projeto(
    email,
    nome_projeto,
    dxf_bytes=None,
    tabela_editada=None,
    local_qdc=None,
    config_interruptores=None,
    tensao_projeto=None,
    pe_direito=None
):
    existentes = (
        _db()
        .table("dados_projetos")
        .select("id,config_interruptores")
        .eq("user_email", email)
        .eq("nome_projeto", nome_projeto)
        .order("id", desc=True)
        .limit(1)
        .execute()
    )

    registro = {}

    if dxf_bytes is not None:
        registro["dxf_bytes"] = (
            "\\x" + bytes(dxf_bytes).hex()
        )

    if tabela_editada is not None:
        registro["tabela_editada"] = tabela_editada

    if local_qdc is not None:
        registro["local_qdc"] = local_qdc

    if config_interruptores is not None:
        config_para_salvar = dict(config_interruptores)
        # Preserva exclusivamente o registro de auditoria ao salvar outras etapas.
        config_anterior = (existentes.data[0].get("config_interruptores") or {}) if existentes.data else {}
        if "dados_entrada_cpfl" in config_anterior and "dados_entrada_cpfl" not in config_para_salvar:
            config_para_salvar["dados_entrada_cpfl"] = config_anterior["dados_entrada_cpfl"]
        if "auditoria_elektro_preliminar" in config_anterior and "auditoria_elektro_preliminar" not in config_para_salvar:
            config_para_salvar["auditoria_elektro_preliminar"] = config_anterior["auditoria_elektro_preliminar"]
        if "conferencia_entrada_qdc_elektro" in config_anterior and "conferencia_entrada_qdc_elektro" not in config_para_salvar:
            config_para_salvar["conferencia_entrada_qdc_elektro"] = config_anterior["conferencia_entrada_qdc_elektro"]
        if "atendimento_endereco_elektro" in config_anterior and "atendimento_endereco_elektro" not in config_para_salvar:
            config_para_salvar["atendimento_endereco_elektro"] = config_anterior["atendimento_endereco_elektro"]
        # 13.6.376: dados da Visualização 3D gerados com o projeto (abertos pelo QR Code do PDF).
        if "modelo_3d" in config_anterior and "modelo_3d" not in config_para_salvar:
            config_para_salvar["modelo_3d"] = config_anterior["modelo_3d"]
        registro["config_interruptores"] = config_para_salvar

    # Fase 13.6 Rev.124:
    # "tensao_projeto" é uma coluna legada do banco, com CHECK histórico
    # limitado aos valores antigos (110/220). A partir da Fase 13.6 Rev.124,
    # a fonte de verdade é parametros_rede["tensao_fornecimento"],
    # persistida dentro de config_interruptores.
    #
    # Portanto NÃO atualizamos mais esta coluna durante o salvamento.
    # Isso evita violação do CHECK ao trabalhar corretamente com
    # fornecimentos 127/220 V ou 220/380 V.

    if pe_direito is not None:
        registro["pe_direito"] = float(
            pe_direito
        )

    if existentes.data:
        (
            _db()
            .table("dados_projetos")
            .update(registro)
            .eq("id", existentes.data[0]["id"])
            .execute()
        )

    else:
        registro.update({
            "user_email": email,
            "nome_projeto": nome_projeto
        })

        (
            _db()
            .table("dados_projetos")
            .insert(registro)
            .execute()
        )


def converter_dxf_do_supabase(valor):
    if valor is None:
        return None

    if isinstance(valor, bytes):
        return valor

    if isinstance(valor, bytearray):
        return bytes(valor)

    if isinstance(valor, list):
        try:
            return bytes(valor)
        except Exception:
            return None

    if isinstance(valor, str):
        texto = valor.strip()

        if texto.startswith("\\x"):
            try:
                return bytes.fromhex(
                    texto[2:]
                )
            except Exception:
                return None

        try:
            return bytes.fromhex(texto)
        except Exception:
            return None

    return None


def salvar_auditoria_elektro(email, nome_projeto, registro):
    """Mescla somente a auditoria na configuração mais recente do projeto."""
    _, dados = buscar_projeto(email, nome_projeto)
    if not dados:
        raise ValueError("Projeto sem dados salvos. Salve o projeto antes da auditoria.")
    config = dict(dados.get("config_interruptores") or {})
    config["auditoria_elektro_preliminar"] = registro
    salvar_dados_projeto(email, nome_projeto, config_interruptores=config)
    return config


def salvar_conferencia_entrada_qdc(email, nome_projeto, registro):
    """Salva somente a conferência, preservando as demais configurações."""
    _, dados = buscar_projeto(email, nome_projeto)
    if not dados:
        raise ValueError("Salve o projeto antes da conferência.")
    config = dict(dados.get("config_interruptores") or {})
    config["conferencia_entrada_qdc_elektro"] = registro
    salvar_dados_projeto(email, nome_projeto, config_interruptores=config)
    return config


def salvar_atendimento_endereco_elektro(email, nome_projeto, registro):
    _, dados = buscar_projeto(email, nome_projeto)
    if not dados:
        raise ValueError("Salve o projeto antes do registro de atendimento.")
    config = dict(dados.get("config_interruptores") or {})
    config["atendimento_endereco_elektro"] = registro
    salvar_dados_projeto(email, nome_projeto, config_interruptores=config)
    return config


def salvar_dados_entrada_cpfl(email, nome_projeto, registros):
    _, dados = buscar_projeto(email, nome_projeto)
    if not dados:
        raise ValueError("Salve o projeto antes de completar os dados.")
    config = dict(dados.get("config_interruptores") or {})
    config["dados_entrada_cpfl"] = registros
    salvar_dados_projeto(email, nome_projeto, config_interruptores=config)
    return config


# ---------------------------------------------------------------------------
# 13.6.376 — dados da Visualização 3D (QR Code do PDF).
# Ficam dentro de config_interruptores["modelo_3d"] (texto base64 compactado),
# sem alterar o esquema do banco.
# ---------------------------------------------------------------------------
def _linha_dados_projeto(email, nome_projeto):
    r = (
        _db()
        .table("dados_projetos")
        .select("id,config_interruptores")
        .eq("user_email", email)
        .eq("nome_projeto", nome_projeto)
        .order("id", desc=True)
        .limit(1)
        .execute()
    )
    return r.data[0] if r.data else None


def salvar_modelo_3d(email, nome_projeto, modelo_b64):
    """Grava os dados da 3D no projeto. Devolve True se gravou."""
    linha = _linha_dados_projeto(email, nome_projeto)
    if not linha or not modelo_b64:
        return False
    config = dict(linha.get("config_interruptores") or {})
    config["modelo_3d"] = modelo_b64
    (
        _db()
        .table("dados_projetos")
        .update({"config_interruptores": config})
        .eq("id", linha["id"])
        .execute()
    )
    return True


def carregar_modelo_3d(email, nome_projeto):
    """Texto base64 dos dados da 3D salvos no projeto (ou None)."""
    linha = _linha_dados_projeto(email, nome_projeto)
    if not linha:
        return None
    return (linha.get("config_interruptores") or {}).get("modelo_3d")


def projeto_por_id(email, projeto_id):
    """Projeto do usuário com o id dado (ou None)."""
    for projeto in listar_projetos(email) or []:
        if str(projeto.get("id")) == str(projeto_id):
            return projeto
    return None


def carregar_modelo_3d_publico(projeto_id):
    """(nome_do_projeto, dados_3d_base64) para a página pública da 3D, ou (None, None).

    Só devolve o necessário para exibir a 3D (nome e dados da 3D); nunca e-mail,
    senha ou demais dados do projeto. A assinatura do link deve ser conferida
    ANTES de chamar esta função (link_projeto.assinatura_valida).
    """
    resposta = (
        _db()
        .table("projetos")
        .select("user_email,nome_projeto")
        .eq("id", projeto_id)
        .limit(1)
        .execute()
    )
    if not resposta.data:
        return None, None
    projeto = resposta.data[0]
    b64 = carregar_modelo_3d(projeto["user_email"], projeto["nome_projeto"])
    return projeto["nome_projeto"], b64

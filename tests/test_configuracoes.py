import json

import pytest
from PySide6.QtWidgets import QApplication, QLineEdit

from app import config, llm, segredos
from app import janela as modulo_janela
from app.config import Perfil
from app.configuracoes import Configuracoes

CHAVE = "nvapi-chave-de-teste-1234"


@pytest.fixture
def app_qt():
    return QApplication.instance() or QApplication([])


def test_config_ida_e_volta_sem_chave(cofre):
    ajustes = config.padrao()
    ajustes.ativo = "pesado"
    ajustes.perfis["pesado"] = Perfil("pesado", "https://api.example.com/v1", "modelo-x", False)

    config.salvar(ajustes)

    assert config.carregar() == ajustes
    assert "nvapi" not in config.caminho().read_text(encoding="utf-8")


@pytest.mark.parametrize("conteudo", ["{quebrado", "[]", '{"perfis": {"rapido": {"url": 3}}}'])
def test_config_corrompida_volta_ao_padrao(conteudo):
    config.caminho().parent.mkdir(parents=True)
    config.caminho().write_text(conteudo, encoding="utf-8")

    assert config.carregar() == config.padrao()


@pytest.mark.parametrize(
    ("url", "valida"),
    [
        ("https://integrate.api.nvidia.com/v1", True),
        ("http://localhost:11434/v1", True),
        ("http://api.example.com/v1", False),
        ("ftp://example.com", False),
        ("integrate.api.nvidia.com", False),
        ("https://exemplo.com:porta", False),
    ],
)
def test_url(url, valida):
    assert (config.erro_na_url(url) is None) is valida


def test_chave_nao_segue_para_outro_host(monkeypatch):
    nvidia = Perfil("rapido")
    outro = Perfil("rapido", url="https://api.example.com/v1")
    segredos.salvar_chave(nvidia, CHAVE)
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-do-ambiente-9999")

    assert segredos.obter_chave(nvidia) == (CHAVE, segredos.ORIGEM_COFRE)
    assert segredos.obter_chave(outro) == (None, "")
    with pytest.raises(llm.SemChave):
        llm.criar_cliente(outro)


def test_ambiente_e_reserva_quando_o_cofre_esta_vazio(monkeypatch):
    monkeypatch.setenv("NVIDIA_API_KEY", CHAVE)

    assert segredos.obter_chave(Perfil("rapido")) == (CHAVE, segredos.ORIGEM_AMBIENTE)


def test_remover_chave():
    perfil = Perfil("rapido")
    segredos.salvar_chave(perfil, CHAVE)

    assert segredos.remover_chave(perfil) is True
    assert segredos.remover_chave(perfil) is False


def test_provedor_local_dispensa_chave():
    assert llm.criar_cliente(Perfil("rapido", url="http://localhost:11434/v1"))


def test_salvar_pela_tela_guarda_a_chave_no_cofre(app_qt, cofre):
    ajustes = config.carregar()
    tela = Configuracoes(ajustes)
    campos = tela.campos["rapido"]
    campos.chave.setText(CHAVE)
    campos.modelo.setCurrentText("outro-modelo")

    assert tela.salvar()

    salvo = json.loads(config.caminho().read_text(encoding="utf-8"))
    assert CHAVE not in json.dumps(salvo)
    assert salvo["perfis"]["rapido"]["modelo"] == "outro-modelo"
    assert ajustes.perfis["rapido"].modelo == "outro-modelo"  # vale sem reiniciar
    assert segredos.obter_chave(ajustes.perfis["rapido"])[0] == CHAVE
    assert campos.chave.text() == ""
    assert CHAVE not in campos.chave.placeholderText()
    assert campos.chave.echoMode() == QLineEdit.EchoMode.Password


def test_tela_recusa_url_insegura(app_qt, cofre):
    tela = Configuracoes(config.carregar())
    tela.campos["pesado"].url.setText("http://api.example.com/v1")
    tela.campos["pesado"].chave.setText(CHAVE)

    assert not tela.salvar()
    assert cofre.senhas == {}
    assert not config.caminho().exists()


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("usa o pesado", "pesado"),
        ("Volta para o rápido.", "rapido"),
        ("troca para o perfil pesado", "pesado"),
        ("usa o martelo pesado", None),
        ("o que é um perfil pesado?", None),
    ],
)
def test_comando_de_perfil(texto, esperado):
    assert modulo_janela.comando_de_perfil(texto) == esperado


def test_troca_de_perfil_por_texto_nao_chama_o_modelo(app_qt, monkeypatch):
    monkeypatch.setattr(modulo_janela, "conversar", pytest.fail)
    janela = modulo_janela.Janela()
    janela.modo_agente.setChecked(True)

    janela.entrada.setPlainText("usa o pesado")
    janela.enviar()

    assert janela.config.ativo == "pesado"
    assert janela.botoes_de_perfil["pesado"].isChecked()
    assert config.carregar().ativo == "pesado"
    assert janela.historico.para_llm() == []
    janela.close()


def test_falha_no_meio_da_resposta_nao_envia_o_trecho(app_qt):
    janela = modulo_janela.Janela()
    janela.historico.adicionar("user", "oi")

    janela._ao_receber("Começo de ")
    janela._ao_receber("resposta")
    janela._ao_falhar("O provedor interrompeu a resposta.")

    assert janela.historico.para_llm() == [{"role": "user", "content": "oi"}]
    assert janela.historico.lista.count() == 3
    janela.close()

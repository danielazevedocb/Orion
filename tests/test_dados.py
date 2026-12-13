import json
import logging

import keyring
import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from app import config, dados, registros, segredos
from app.config import Perfil
from app.configuracoes import Configuracoes
from app.janela import Janela
from app.permissoes import Modo

CHAVE = "nvapi-abcdefghij1234567890"


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def configurada(tmp_path):
    ajustes = config.padrao()
    ajustes.perfis["pesado"] = Perfil("pesado", "https://exemplo.test/v1", "modelo-x", False)
    ajustes.ativo = "pesado"
    ajustes.modo_confirmacao = Modo.RIGOROSO
    ajustes.escala = 110
    extra = tmp_path / "extra"
    extra.mkdir()
    ajustes.pastas_extras = (str(extra.resolve()),)
    return ajustes


@pytest.fixture
def pastas_de_teste_liberaveis(monkeypatch):
    """tmp_path fica dentro do perfil do usuário, em AppData, que é protegido."""
    monkeypatch.setattr(dados.arquivos, "_protegidas", lambda: [])


def test_exportar_e_importar_devolve_a_mesma_configuracao(tmp_path, pastas_de_teste_liberaveis):
    ajustes = configurada(tmp_path)
    segredos.salvar_chave(ajustes.perfis["rapido"], CHAVE)
    destino = tmp_path / "copia.json"

    dados.exportar(ajustes, destino)
    lida, recusadas = dados.ler_exportacao(destino)

    assert lida == ajustes
    assert recusadas == []
    assert CHAVE not in destino.read_text(encoding="utf-8")


def test_exportar_recusa_chave_colada_no_modelo(tmp_path):
    ajustes = config.padrao()
    ajustes.perfis["rapido"] = Perfil("rapido", modelo=CHAVE)
    with pytest.raises(dados.ErroDeDados):
        dados.exportar(ajustes, tmp_path / "copia.json")
    assert not (tmp_path / "copia.json").exists()


def test_url_com_senha_nao_e_aceita():
    assert config.erro_na_url("https://usuario:senha@exemplo.test/v1")


def exportacao(**campos):
    base = {"formato": dados.FORMATO, "versao": 1, **config.para_dados(config.padrao())}
    return json.dumps(base | campos)


@pytest.mark.parametrize(
    "conteudo",
    [
        "não é json",
        "[]",
        json.dumps(config.para_dados(config.padrao())),  # sem o marcador
        exportacao(versao=2),
        exportacao(pastas_extras="C:\\x"),
        exportacao(perfis={}),
        exportacao(pastas_extras=1) + " " * dados.TAMANHO_MAXIMO,
        "[" * 90_000,
    ],
)
def test_arquivo_invalido_e_recusado(tmp_path, conteudo):
    origem = tmp_path / "ruim.json"
    origem.write_text(conteudo, encoding="utf-8")
    with pytest.raises(dados.ErroDeDados):
        dados.ler_exportacao(origem)


@pytest.mark.parametrize("modelo", ["x\nConfirmação: Rigoroso", "x" * 300, "  "])
def test_modelo_que_falsificaria_o_resumo_e_recusado(tmp_path, modelo):
    perfis = config.para_dados(config.padrao())["perfis"]
    perfis["rapido"]["modelo"] = modelo
    origem = tmp_path / "ruim.json"
    origem.write_text(exportacao(perfis=perfis), encoding="utf-8")
    with pytest.raises(dados.ErroDeDados):
        dados.ler_exportacao(origem)


def test_url_sem_https_e_recusada(tmp_path):
    perfis = config.para_dados(config.padrao())["perfis"]
    perfis["rapido"]["url"] = "http://exemplo.test/v1"
    origem = tmp_path / "ruim.json"
    origem.write_text(exportacao(perfis=perfis), encoding="utf-8")
    with pytest.raises(dados.ErroDeDados):
        dados.ler_exportacao(origem)


def test_pasta_que_nao_pode_ser_liberada_fica_de_fora(tmp_path):
    origem = tmp_path / "copia.json"
    origem.write_text(exportacao(pastas_extras=["C:\\", "\\\\servidor\\x"]), encoding="utf-8")
    lida, recusadas = dados.ler_exportacao(origem)
    assert lida.pastas_extras == ()
    assert recusadas == ["C:\\", "\\\\servidor\\x"]


def test_importar_so_aplica_depois_de_confirmar(app, tmp_path, monkeypatch):
    origem = tmp_path / "copia.json"
    origem.write_text(exportacao(modo_confirmacao="minimo"), encoding="utf-8")
    atual = config.padrao()
    dialogo = Configuracoes(atual)

    monkeypatch.setattr(dialogo, "_confirmar_importacao", lambda *_: False)
    dialogo.importar(origem)
    assert atual.modo_confirmacao is Modo.EQUILIBRADO
    assert not config.caminho().exists()

    monkeypatch.setattr(dialogo, "_confirmar_importacao", lambda *_: True)
    dialogo.importar(origem)
    assert atual.modo_confirmacao is Modo.MINIMO
    assert config.carregar().modo_confirmacao is Modo.MINIMO
    assert dialogo.importou


def test_confirmacao_padrao_e_cancelar(app, monkeypatch):
    padroes = []
    monkeypatch.setattr(
        QMessageBox, "exec", lambda caixa: padroes.append(caixa.defaultButton().text())
    )
    dialogo = Configuracoes(config.padrao())
    monkeypatch.setattr(dialogo, "apagar_tudo", lambda: pytest.fail("apagou sem confirmar"))
    dialogo._pedir_exclusao()
    assert padroes == ["Cancelar"]


def test_apagar_tudo_remove_chaves_ajustes_e_logs(tmp_path, pasta_orion, cofre, monkeypatch):
    ajustes = configurada(tmp_path)
    config.salvar(ajustes)
    for perfil in ajustes.perfis.values():
        segredos.salvar_chave(perfil, CHAVE)
    antigo = "perfil:rapido@antigo.test"  # sobra de uma URL trocada
    keyring.set_password(segredos.SERVICO, antigo, CHAVE)
    monkeypatch.setattr(segredos, "_usuarios_no_cofre", lambda _: {antigo})
    registros.pasta().mkdir(parents=True)
    (registros.pasta() / "orion.log.2026-12-01").write_text("x", encoding="utf-8")
    atual = logging.FileHandler(registros.pasta() / registros.ARQUIVO, encoding="utf-8")
    logging.getLogger().addHandler(atual)  # aberto, como no app em execução
    pasta_orion.mkdir(parents=True)
    (pasta_orion / "nota.txt").write_text("minha", encoding="utf-8")

    assert dados.apagar_tudo(ajustes) == []

    assert cofre.senhas == {}
    assert not config.caminho().exists()
    assert not registros.pasta().exists()
    assert (pasta_orion / "nota.txt").exists()
    assert atual not in logging.getLogger().handlers


@pytest.mark.parametrize("erro", [keyring.errors.KeyringError, OSError])
def test_falha_ao_apagar_e_relatada(monkeypatch, erro):
    def falhar(_):
        raise erro("sem cofre")

    monkeypatch.setattr(segredos, "apagar_todas", falhar)
    assert dados.apagar_tudo(config.padrao()) == ["chaves do Gerenciador de Credenciais"]


def test_depois_de_apagar_a_janela_fecha_sem_gravar(app, monkeypatch):
    janela = Janela()
    janela.show()
    config.salvar(janela.config)

    def apagar(dialogo):
        monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
        dialogo.apagar_tudo()

    monkeypatch.setattr(Configuracoes, "exec", apagar)
    janela.abrir_ajustes()

    assert not janela.isVisible()
    assert not config.caminho().exists()


def test_janela_reflete_o_que_foi_importado(app, tmp_path, monkeypatch):
    origem = tmp_path / "copia.json"
    origem.write_text(exportacao(ativo="pesado"), encoding="utf-8")
    janela = Janela()
    janela.contexto.lembradas.add("criar_arquivo")

    def importar(dialogo):
        monkeypatch.setattr(dialogo, "_confirmar_importacao", lambda *_: True)
        dialogo.importar(origem)

    monkeypatch.setattr(Configuracoes, "exec", importar)
    janela.abrir_ajustes()

    assert janela.botoes_de_perfil["pesado"].isChecked()
    assert janela.contexto.lembradas == set()
    janela.close()

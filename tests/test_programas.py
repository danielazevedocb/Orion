import json

import pytest

from app import config, dados
from app.avaliar import RegistroDeAvaliacao
from app.configuracoes import Configuracoes
from app.skills import Registro
from app.tools import abrir_app as ferramenta


def _exe(pasta, nome="editor.exe"):
    arquivo = pasta / nome
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_bytes(b"MZ")
    return str(arquivo)


def _liberar(*programas):
    ajustes = config.padrao()
    ajustes.programas_extras = tuple(programas)
    config.salvar(ajustes)


def _enum(registro):
    esquema = next(e for e in registro.esquemas() if e["function"]["name"] == "abrir_app")
    return esquema["function"]["parameters"]["properties"]["nome"]["enum"]


def test_programa_liberado_vale_sem_reabrir_o_app(tmp_path):
    registro = Registro()
    assert "meu editor" not in _enum(registro)
    caminho = _exe(tmp_path)

    _liberar(("meu editor", caminho))
    abertos = []
    ok, _ = ferramenta.abrir_app("o Meu Editor", iniciar=abertos.append)

    assert "meu editor" in _enum(registro)
    assert ok and [str(c) for c in abertos] == [caminho]


def test_arquivo_antigo_sem_o_campo():
    conteudo = config.para_dados(config.padrao())
    del conteudo["programas_extras"]

    assert config.de_dados(conteudo).programas_extras == ()


@pytest.mark.parametrize(
    ("nome", "arquivo"),
    [
        ("terminal", "cmd.exe"),
        ("shell", "PowerShell.exe"),
        ("script", "roda.bat"),
        ("atalho", "editor.lnk"),
        ("cobra", "python.exe"),
        ("notepad", "editor.exe"),
        ("calculadora", "editor.exe"),
        ("a/b", "editor.exe"),
        ("", "editor.exe"),
        ("nvapi-" + "a1b2" * 8, "editor.exe"),
    ],
)
def test_recusas(tmp_path, nome, arquivo):
    assert ferramenta.problema_no_programa(nome, _exe(tmp_path, arquivo))


@pytest.mark.parametrize(
    "caminho", ["editor.exe", r"\\servidor\x\editor.exe", r"C:\nao\existe.exe"]
)
def test_caminho_recusado(caminho):
    assert ferramenta.problema_no_programa("editor", caminho)


def test_config_editado_a_mao_e_revalidado(tmp_path):
    _liberar(("terminal", _exe(tmp_path, "cmd.exe")))

    assert ferramenta.extras() == {}
    assert not ferramenta.abrir_app("terminal", iniciar=pytest.fail)[0]


def test_avaliacao_ignora_os_programas_do_usuario(tmp_path):
    _liberar(("spotify", _exe(tmp_path)))
    registro = RegistroDeAvaliacao()

    assert _enum(registro) == list(ferramenta.APLICATIVOS)
    assert registro.executar("abrir_app", '{"nome": "spotify"}', None)[0] is False


def test_tela_adiciona_remove_e_salva(tmp_path):
    ajustes = config.padrao()
    dialogo = Configuracoes(ajustes)
    lista = dialogo.seguranca.programas

    lista.adicionar("cmd", _exe(tmp_path, "cmd.exe"))
    assert not lista.recusa.isHidden()
    lista.adicionar("Meu Editor", _exe(tmp_path))
    lista.adicionar("meu editor", _exe(tmp_path, "outro.exe"))
    lista.adicionar("outro", _exe(tmp_path, "outro.exe"))
    assert [nome for nome, _ in lista.liberados()] == ["meu editor", "outro"]

    lista.lista.setCurrentRow(1)
    lista.remover()
    assert dialogo.salvar()
    assert [nome for nome, _ in config.carregar().programas_extras] == ["meu editor"]


def test_importacao_mostra_e_filtra_programas(tmp_path):
    caminho = _exe(tmp_path)
    conteudo = {
        "formato": dados.FORMATO,
        "versao": dados.VERSAO,
        **config.para_dados(config.padrao()),
        "programas_extras": {"editor": caminho, "sumido": r"C:\nao\existe.exe"},
    }
    origem = tmp_path / "copia.json"
    origem.write_text(json.dumps(conteudo), encoding="utf-8")

    novo, recusadas = dados.ler_exportacao(origem)

    assert novo.programas_extras == (("editor", caminho),)
    assert recusadas == ["sumido"]
    assert f"editor ({caminho})" in dados.resumir(novo, recusadas)

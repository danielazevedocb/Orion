"""Transcrição de reuniões (v2, fase 7b): PCM, modelo de voz falso, ata em Markdown."""

import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app import config
from app.configuracoes import Configuracoes
from app.janela import Janela
from app.skills import Contexto, Registro
from app.tools import arquivos
from app.voice import captura, pcm, reuniao, stt
from app.voice.captura import Dispositivo, Gravador
from app.voice.reuniao import Processador
from app.voice.stt import ErroDeVoz, Trecho

app = QApplication.instance() or QApplication([])


def esperar(condicao, segundos=8.0):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.02)
    return False


# --- PCM ---


def escrever_pcm(caminho: Path, taxa: int, canais: int, segundos: float, freq=440.0):
    t = np.arange(int(taxa * segundos)) / taxa
    onda = (np.sin(2 * np.pi * freq * t) * 12000).astype(np.int16)
    quadros = np.repeat(onda[:, None], canais, axis=1)
    caminho.write_bytes(quadros.tobytes())
    return onda


@pytest.mark.parametrize(("taxa", "canais"), [(48_000, 2), (44_100, 2), (16_000, 1), (8_000, 1)])
def test_pcm_vira_mono_16k_float(tmp_path, taxa, canais):
    escrever_pcm(tmp_path / "a.pcm", taxa, canais, 3.0)

    audio = pcm.ler_mono_16k(tmp_path / "a.pcm", taxa, canais)

    assert audio.dtype == np.float32 and len(audio) == pytest.approx(3 * 16_000, abs=400)
    assert 0.2 < np.abs(audio).max() <= 1.0  # o som chegou, sem estourar


def test_pcm_mistura_os_canais(tmp_path):
    quadros = np.zeros((16_000, 2), dtype=np.int16)
    quadros[:, 0] = 10000  # só o canal esquerdo toca
    (tmp_path / "a.pcm").write_bytes(quadros.tobytes())

    audio = pcm.ler_mono_16k(tmp_path / "a.pcm", 16_000, 2)

    assert audio.mean() == pytest.approx(5000 / 32768, rel=0.01)


def test_pcm_vazio_truncado_e_cancelado(tmp_path):
    (tmp_path / "v.pcm").write_bytes(b"")
    assert len(pcm.ler_mono_16k(tmp_path / "v.pcm", 48_000, 2)) == 0

    (tmp_path / "t.pcm").write_bytes(bytes(10))  # 2 quadros e meio, estéreo
    assert len(pcm.ler_mono_16k(tmp_path / "t.pcm", 16_000, 2)) == 2

    escrever_pcm(tmp_path / "c.pcm", 48_000, 2, 2.0)
    assert len(pcm.ler_mono_16k(tmp_path / "c.pcm", 48_000, 2, cancelado=lambda: True)) == 0


# --- modelo de voz ---


class Info:
    duration = 10.0


class Segmento:
    def __init__(self, inicio, fim, texto):
        self.start, self.end, self.text = inicio, fim, texto


class ModeloFalso:
    def __init__(self, segmentos, erro=None):
        self.segmentos, self.erro, self.chamadas = segmentos, erro, []

    def transcribe(self, audio, **opcoes):
        self.chamadas.append(opcoes)
        if self.erro:
            raise self.erro
        return iter(self.segmentos), Info()


def test_usa_a_gpu_quando_carrega():
    modelo = ModeloFalso([Segmento(0, 2, " Olá ")])
    chamadas = []
    t = stt.Transcritor(lambda d, c, p: chamadas.append((d, c)) or modelo)

    assert t.carregar() == "GPU" and chamadas == [("cuda", "int8_float16")]
    trechos = t.transcrever(np.zeros(10, np.float32), "pt")

    assert trechos == [Trecho(0.0, 2.0, "Olá")]
    assert modelo.chamadas[0]["language"] == "pt" and modelo.chamadas[0]["vad_filter"] is True


def test_cai_para_a_cpu_se_a_gpu_nao_carrega():
    tentativas = []

    def fabrica(dispositivo, calculo, pasta):
        tentativas.append(dispositivo)
        if dispositivo == "cuda":
            raise ValueError("sem CUDA")
        return ModeloFalso([])

    t = stt.Transcritor(fabrica)

    assert t.carregar() == "CPU" and tentativas == ["cuda", "cpu"]


def test_dll_da_gpu_faltando_so_aparece_ao_calcular_e_repete_na_cpu():
    modelos = {
        "cuda": ModeloFalso([], erro=RuntimeError("Library cublas64_12.dll is not found")),
        "cpu": ModeloFalso([Segmento(0, 1, "oi")]),
    }
    t = stt.Transcritor(lambda d, c, p: modelos[d])

    trechos = t.transcrever(np.zeros(10, np.float32), "pt")

    assert [x.texto for x in trechos] == ["oi"] and t.dispositivo == "CPU"


def test_outro_erro_de_runtime_nao_e_escondido():
    t = stt.Transcritor(lambda d, c, p: ModeloFalso([], erro=RuntimeError("memória esgotada")))

    with pytest.raises(RuntimeError, match="memória"):
        t.transcrever(np.zeros(10, np.float32), "pt")


def test_sem_modelo_nenhum_da_mensagem_pronta():
    def fabrica(d, c, p):
        raise OSError("sem arquivos")

    with pytest.raises(ErroDeVoz, match="carregar"):
        stt.Transcritor(fabrica).carregar()


def test_idioma_auto_deixa_o_modelo_detectar_e_o_progresso_avanca():
    modelo = ModeloFalso([Segmento(0, 5, "a"), Segmento(5, 10, "b")])
    t = stt.Transcritor(lambda d, c, p: modelo)
    progresso = []

    t.transcrever(np.zeros(10, np.float32), "auto", progresso.append)

    assert modelo.chamadas[0]["language"] is None and progresso == [0.5, 1.0]


def test_modelo_baixado_olha_o_cache_sem_importar_nada():
    assert not stt.modelo_baixado()
    pasta = stt.pasta_dos_modelos() / f"models--{stt.REPOSITORIO}" / "snapshots" / "abc"
    pasta.mkdir(parents=True)
    (pasta / "model.bin").write_bytes(b"x")

    assert stt.modelo_baixado()


# --- ata ---

META = {"inicio": "2026-12-15T09:30:00", "titulo": "Planejamento", "confidencial": True}


def test_ata_junta_as_faixas_por_tempo_e_rotula_quem_fala():
    trechos = {
        "sistema": [Trecho(5, 8, "Bom dia, pessoal."), Trecho(8.5, 10, "Vamos começar.")],
        "microfone": [Trecho(11, 13, "Bom dia!")],
    }

    ata = reuniao.montar_ata(META, trechos, 65.0)

    assert ata.startswith("---\ntipo: reuniao\ndata: 2026-12-15T09:30:00\nduracao: 00:01:05\n")
    assert "confidencial: sim" in ata and 'titulo: "Planejamento"' in ata
    assert "# Planejamento" in ata
    # Falas seguidas de quem não parou (pausa de 0,5 s) viram um parágrafo só.
    assert "**[00:00:05] Participantes:** Bom dia, pessoal. Vamos começar." in ata
    assert ata.index("Participantes") < ata.index("Você") and "**[00:00:11] Você:** Bom dia!" in ata


def test_ata_sem_fala_e_titulo_que_tenta_escapar_do_cabecalho():
    meta = META | {"titulo": 'x"\n---\ntipo: outro', "confidencial": False}

    ata = reuniao.montar_ata(meta, {"sistema": []}, 5)

    assert "(nenhuma fala detectada)" in ata and "confidencial: nao" in ata
    cabecalho = ata.split("---\n")[1]
    assert cabecalho.count("titulo:") == 1 and "tipo: outro" not in cabecalho.split("titulo:")[0]
    assert ata.startswith("---\n") and ata.count("\n---\n") == 1  # abre e fecha uma vez só


def test_ata_sem_titulo_usa_a_data():
    ata = reuniao.montar_ata(META | {"titulo": ""}, {"sistema": []}, 1)

    assert "# Reunião de 15/12/2026 09:30" in ata


# --- processador ---


class TranscritorFalso:
    def __init__(self, por_faixa=None, erro=None, esperar=None):
        self.por_faixa = por_faixa or [
            [Trecho(1, 3, "fala do sistema")],
            [Trecho(4, 6, "fala do microfone")],
        ]
        self.erro, self.esperar, self.liberado, self.i = erro, esperar, False, 0

    def carregar(self):
        return "GPU"

    def transcrever(self, audio, idioma, ao_progresso, cancelado):
        if self.esperar:
            self.esperar.wait(5)
        if self.erro:
            raise self.erro
        resultado = self.por_faixa[self.i]
        self.i += 1
        ao_progresso(1.0)
        return [] if cancelado() else resultado

    def liberar(self):
        self.liberado = True


def gravacao_pronta(base: Path, nome="2026-12-15_093000", titulo="Planejamento", parada="usuario"):
    pasta = base / nome
    pasta.mkdir(parents=True)
    escrever_pcm(pasta / "sistema.pcm", 16_000, 1, 2.0)
    escrever_pcm(pasta / "microfone.pcm", 16_000, 1, 2.0)
    meta = {
        "versao": 1,
        "inicio": "2026-12-15T09:30:00",
        "titulo": titulo,
        "confidencial": True,
        "duracao_s": 65.0,
        "parada_por": parada,
        "faixas": {
            "sistema": {"arquivo": "sistema.pcm", "taxa": 16_000, "canais": 1, "quadros": 32000},
            "microfone": {
                "arquivo": "microfone.pcm",
                "taxa": 16_000,
                "canais": 1,
                "quadros": 32000,
            },
        },
    }
    (pasta / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return pasta


@pytest.fixture
def ambiente(tmp_path):
    atas = tmp_path / "atas"
    falso = TranscritorFalso()
    processador = Processador(lambda: falso, lambda: True, lambda: atas)
    return processador, falso, atas, captura.pasta()


def concluir(processador):
    assert esperar(lambda: processador.estado().resultado)
    return processador.estado()


def test_grava_a_ata_e_apaga_o_audio(ambiente):
    processador, falso, atas, base = ambiente
    pasta = gravacao_pronta(base)

    processador.enfileirar(pasta)
    estado = concluir(processador)

    assert estado.resultado == "pronta" and estado.ata.parent == atas
    assert estado.ata.name == "2026-12-15_0930 Planejamento.md"
    texto = estado.ata.read_text(encoding="utf-8")
    assert "fala do sistema" in texto and "fala do microfone" in texto
    assert not pasta.exists() and falso.liberado  # o modelo sai da GPU
    assert processador.pendentes() == []


def test_guarda_o_audio_se_a_opcao_estiver_ligada(ambiente):
    processador, _, _, base = ambiente
    atual = config.padrao()
    atual.reuniao_manter_audio = True
    config.salvar(atual)
    pasta = gravacao_pronta(base)

    processador.enfileirar(pasta)
    concluir(processador)

    assert (pasta / "sistema.pcm").exists()
    assert json.loads((pasta / "meta.json").read_text(encoding="utf-8"))["ata"].endswith(".md")
    assert processador.pendentes() == []  # já tem ata


def test_idioma_da_configuracao_chega_ao_modelo(ambiente):
    processador, falso, _, base = ambiente
    idiomas = []
    falso.transcrever = lambda a, idioma, p, c: idiomas.append(idioma) or []
    atual = config.padrao()
    atual.reuniao_idioma = "es"
    config.salvar(atual)

    processador.enfileirar(gravacao_pronta(base))
    concluir(processador)

    assert idiomas == ["es", "es"]


def test_sem_modelo_baixado_guarda_o_audio_e_orienta(tmp_path):
    base = captura.pasta()
    processador = Processador(TranscritorFalso, lambda: False, lambda: tmp_path / "atas")
    pasta = gravacao_pronta(base)

    processador.enfileirar(pasta)
    estado = concluir(processador)

    assert estado.resultado == "erro" and "AJUSTES" in estado.mensagem
    assert pasta.exists() and processador.pendentes() == [pasta]


def test_falha_na_transcricao_guarda_o_audio(tmp_path):
    base = captura.pasta()
    falso = TranscritorFalso(erro=ErroDeVoz("Não consegui carregar o modelo de voz."))
    processador = Processador(lambda: falso, lambda: True, lambda: tmp_path / "atas")
    pasta = gravacao_pronta(base)

    processador.enfileirar(pasta)
    estado = concluir(processador)

    assert estado.resultado == "erro" and "carregar" in estado.mensagem
    assert pasta.exists() and falso.liberado and not (tmp_path / "atas").exists()


def test_erro_inesperado_nao_derruba_a_fila(tmp_path):
    base = captura.pasta()
    falso = TranscritorFalso(erro=ZeroDivisionError())
    processador = Processador(lambda: falso, lambda: True, lambda: tmp_path / "atas")
    primeira, segunda = gravacao_pronta(base, "a"), gravacao_pronta(base, "b")

    processador.enfileirar(primeira)
    assert concluir(processador).resultado == "erro"
    processador.reconhecer()
    falso.erro = None
    processador.enfileirar(segunda)

    assert concluir(processador).resultado == "pronta" and primeira.exists()


def test_cancelar_guarda_o_audio_e_nao_gera_ata(tmp_path):
    base = captura.pasta()
    liberar = __import__("threading").Event()
    falso = TranscritorFalso(esperar=liberar)
    processador = Processador(lambda: falso, lambda: True, lambda: tmp_path / "atas")
    pasta = gravacao_pronta(base)
    processador.enfileirar(pasta)
    assert esperar(lambda: processador.estado().fase == "transcrevendo")

    processador._cancelar.set()
    liberar.set()
    assert esperar(lambda: processador.estado().fase == "ocioso")

    assert pasta.exists() and not (tmp_path / "atas").exists()
    assert processador.estado().resultado == ""


def test_pendentes_so_lista_gravacoes_paradas_sem_ata(ambiente):
    processador, _, _, base = ambiente
    parada = gravacao_pronta(base, "a")
    gravacao_pronta(base, "b")
    meta_b = base / "b" / "meta.json"
    dados = json.loads(meta_b.read_text(encoding="utf-8"))
    del dados["parada_por"]  # ainda gravando, ou o Orion caiu antes de fechar
    meta_b.write_text(json.dumps(dados), encoding="utf-8")
    meta_a = base / "a" / "meta.json"
    ja = json.loads(meta_a.read_text(encoding="utf-8")) | {"ata": "x.md"}
    (base / "c").mkdir()
    (base / "c" / "meta.json").write_text(json.dumps(ja), encoding="utf-8")

    assert processador.pendentes() == [parada]


def test_nome_da_ata_nao_aceita_caracteres_de_caminho(ambiente):
    processador, _, atas, base = ambiente
    pasta = gravacao_pronta(base, titulo="..\\..\\Windows: reunião/dev")

    processador.enfileirar(pasta)
    estado = concluir(processador)

    assert estado.ata.parent == atas and ".." not in estado.ata.name
    assert "\\" not in estado.ata.name and "/" not in estado.ata.name


def test_da_gravacao_ate_a_ata_sem_ninguem_clicar(tmp_path):
    from test_gravacao import AudioFalso, Relogio

    atas = tmp_path / "atas"
    falso = TranscritorFalso()
    processador = Processador(lambda: falso, lambda: True, lambda: atas)
    relogio = Relogio()
    audio = AudioFalso(relogio=relogio)
    gravador = Gravador(
        audio,
        relogio,
        lambda: datetime(2026, 12, 15, 9, 30),
        ao_terminar=lambda g: processador.enfileirar(g.pasta),
    )
    gravador.iniciar("Semanal", True, 180)
    relogio.agora += 2
    audio.entregar(Dispositivo("Caixas de som", 1, 48_000, 2), 2)
    audio.entregar(Dispositivo("Microfone USB", 2, 16_000, 1), 2)

    gravador.parar()
    estado = concluir(processador)

    assert estado.resultado == "pronta" and "Semanal" in estado.ata.name
    assert "fala do sistema" in estado.ata.read_text(encoding="utf-8")


# --- ação ---


def test_transcrever_reuniao_pega_a_mais_recente_e_nao_pede_clique(ambiente):
    processador, _, atas, base = ambiente
    gravacao_pronta(base, "2026-12-14_100000")
    recente = gravacao_pronta(base, "2026-12-15_093000")
    contexto = Contexto()
    contexto.processador = processador

    ok, mensagem = Registro().executar("transcrever_reuniao", {}, contexto)

    assert ok and "Ainda há 1 mais antiga" in mensagem and "Users" not in mensagem
    assert concluir(processador).resultado == "pronta"
    assert not recente.exists() and (base / "2026-12-14_100000").exists()


def test_transcrever_reuniao_sem_nada_ou_gravando(ambiente):
    processador, _, _, base = ambiente
    contexto = Contexto()
    contexto.processador = processador
    ok, mensagem = Registro().executar("transcrever_reuniao", {}, contexto)
    assert not ok and "Não há gravação" in mensagem

    from test_gravacao import AudioFalso, Relogio

    relogio = Relogio()
    contexto.gravador = Gravador(AudioFalso(relogio=relogio), relogio)
    contexto.gravador.iniciar("", True, 180)
    ok, mensagem = Registro().executar("transcrever_reuniao", {}, contexto)
    contexto.gravador.parar()
    assert not ok and "em andamento" in mensagem
    assert Registro().interpretar("transcrever reunião") == ("transcrever_reuniao", {})


# --- ferramenta de arquivos ---


def test_ferramenta_de_arquivos_nao_ve_as_atas(pasta_orion):
    atas = pasta_orion / "Reunioes"
    atas.mkdir(parents=True)
    (atas / "ata.md").write_text("conteúdo sigiloso", encoding="utf-8")
    (pasta_orion / "notas.txt").write_text("ok", encoding="utf-8")

    listagem = arquivos.listar()

    assert "notas.txt" in listagem and "Reunioes" not in listagem
    for caminho in ("Reunioes/ata.md", "reunioes\\ATA.MD", str(atas / "ata.md"), "Reunioes"):
        with pytest.raises(arquivos.ErroDeFerramenta, match="atas de reunião"):
            arquivos.ler(caminho)
    with pytest.raises(arquivos.ErroDeFerramenta):
        arquivos.criar("Reunioes/nova.md", "x")
    with pytest.raises(arquivos.ErroDeFerramenta):
        arquivos.listar("Reunioes")


# --- janela e ajustes ---


def test_janela_mostra_o_progresso_e_avisa_uma_vez_quando_a_ata_fica_pronta():
    janela = Janela()
    p = janela.processador
    assert janela.selo_transcricao.isHidden()

    p._mudar(fase="transcrevendo", progresso=0.42)
    janela._atualizar_transcricao()
    assert not janela.selo_transcricao.isHidden()
    janela.resize(1280, 720)
    janela._atualizar_transcricao()
    assert janela.selo_transcricao.text() == "TRANSCREVENDO 42%"
    janela.resize(1000, 640)  # estreita: o cabeçalho não comporta o texto inteiro
    janela._atualizar_transcricao()
    assert janela.selo_transcricao.text() == "ATA 42%"

    p._mudar(fase="ocioso", progresso=0.0, resultado="pronta", ata=Path("2026-12-15 Semanal.md"))
    janela._atualizar_transcricao()
    janela._atualizar_transcricao()

    lista = janela.notificacoes.lista
    textos = [lista.item(i).text() for i in range(lista.count())]
    assert sum("Ata pronta" in t for t in textos) == 1
    assert janela.selo_transcricao.isHidden()
    janela.close()


def test_janela_avisa_o_erro_da_transcricao_e_que_o_audio_foi_guardado():
    janela = Janela()
    janela.processador._mudar(resultado="erro", mensagem="O modelo de voz não foi baixado.")

    janela._atualizar_transcricao()

    lista = janela.notificacoes.lista
    assert any("Áudio guardado" in lista.item(i).text() for i in range(lista.count()))
    assert janela.processador.estado().resultado == ""
    janela.close()


def test_fim_da_gravacao_na_janela_enfileira_a_transcricao(monkeypatch):
    chamadas = []
    janela = Janela()
    monkeypatch.setattr(janela.processador, "enfileirar", chamadas.append)
    from test_gravacao import AudioFalso, Relogio

    relogio = Relogio()
    g = Gravador(
        AudioFalso(relogio=relogio),
        relogio,
        ao_terminar=lambda gr: janela.processador.enfileirar(gr.pasta),
    )
    g.iniciar("", True, 180)

    g.parar()

    assert len(chamadas) == 1 and chamadas[0].parent == captura.pasta()
    janela.close()


def test_ajustes_oferecem_baixar_so_quando_falta_o_modelo(monkeypatch):
    monkeypatch.setattr(stt, "modelo_baixado", lambda: False)
    faltando = Configuracoes(config.padrao())
    assert not faltando.seguranca.botao_modelo.isHidden()
    assert "ainda não baixado" in faltando.seguranca.estado_do_modelo.text()

    baixados = []
    monkeypatch.setattr(stt, "baixar_modelo", lambda: baixados.append(1))
    monkeypatch.setattr(stt, "modelo_baixado", lambda: bool(baixados))
    faltando.seguranca._baixar_modelo()
    faltando.seguranca.baixa.wait()
    app.processEvents()

    assert faltando.seguranca.botao_modelo.isHidden()
    assert "baixado e pronto" in faltando.seguranca.estado_do_modelo.text()


def test_ajustes_mostram_erro_de_download_sem_esconder_o_botao(monkeypatch):
    monkeypatch.setattr(stt, "modelo_baixado", lambda: False)

    def falhar():
        raise ErroDeVoz("Não consegui baixar o modelo de voz. Confira a internet.")

    monkeypatch.setattr(stt, "baixar_modelo", falhar)
    dialogo = Configuracoes(config.padrao())

    dialogo.seguranca._baixar_modelo()
    dialogo.seguranca.baixa.wait()
    app.processEvents()

    assert "internet" in dialogo.seguranca.estado_do_modelo.text()
    assert not dialogo.seguranca.botao_modelo.isHidden()
    assert dialogo.seguranca.botao_modelo.isEnabled()


def test_idioma_e_audio_vao_e_voltam_nos_ajustes_e_na_configuracao():
    atual = config.padrao()
    atual.reuniao_idioma, atual.reuniao_manter_audio = "en", True
    dialogo = Configuracoes(atual)
    assert dialogo.seguranca.idioma_reuniao.currentData() == "en"
    assert dialogo.seguranca.manter_audio.isChecked()

    dialogo.seguranca.idioma_reuniao.setCurrentIndex(3)
    dialogo.seguranca.manter_audio.setChecked(False)
    assert dialogo.salvar()

    salvo = config.carregar()
    assert salvo.reuniao_idioma == "auto" and salvo.reuniao_manter_audio is False


@pytest.mark.parametrize("idioma", ["fr", "", None, 5])
def test_idioma_invalido_volta_ao_padrao(idioma):
    bruto = config.para_dados(config.padrao()) | {"reuniao_idioma": idioma}

    assert config.de_dados(bruto).reuniao_idioma == "pt"


def test_no_aperto_do_cabecalho_o_progresso_cede_o_lugar_ao_aviso_de_offline():
    janela = Janela()
    janela.resize(1000, 640)
    janela.tentar.show()
    janela.processador._mudar(fase="transcrevendo", progresso=0.1)

    janela._atualizar_transcricao()

    assert janela.selo_transcricao.isHidden()
    janela.close()


def test_parar_e_pedir_transcricao_em_seguida_nao_repete_a_gravacao(tmp_path):
    import threading

    from test_gravacao import AudioFalso, Relogio

    segura = threading.Event()
    falso = TranscritorFalso(esperar=segura)
    chamadas = []
    original = falso.transcrever
    falso.transcrever = lambda *a: chamadas.append(1) or original(*a)
    processador = Processador(lambda: falso, lambda: True, lambda: tmp_path / "atas")
    relogio = Relogio()
    audio = AudioFalso(relogio=relogio)
    gravador = Gravador(audio, relogio, ao_terminar=lambda g: processador.enfileirar(g.pasta))
    contexto = Contexto()
    contexto.gravador, contexto.processador = gravador, processador
    gravador.iniciar("", True, 180)
    relogio.agora += 1
    audio.entregar(Dispositivo("Caixas de som", 1, 48_000, 2), 1)
    pasta = gravador.parar().pasta

    ok, mensagem = Registro().executar("transcrever_reuniao", {}, contexto)  # a gravação já corre
    processador.enfileirar(pasta)  # e pedir de novo é ignorado

    assert not ok and "Não há gravação" in mensagem and processador.pendentes() == []
    segura.set()
    assert concluir(processador).resultado == "pronta"
    assert len(list((tmp_path / "atas").glob("*.md"))) == 1 and len(chamadas) == 2  # 2 faixas


def test_fechar_a_janela_gravando_nao_dispara_transcricao():
    from test_gravacao import AudioFalso, Relogio

    janela = Janela()
    relogio = Relogio()
    janela.gravador._backend = AudioFalso(relogio=relogio)
    janela.gravador.iniciar("", True, 180)
    pasta = janela.gravador.estado().pasta

    janela.close()

    assert janela.processador._thread is None and not janela.processador.estado().resultado
    assert pasta.exists() and Processador().pendentes() == [pasta]  # fica para "transcrever"
    assert not reuniao.pasta_das_atas().exists()


def test_apagar_tudo_gravando_nao_dispara_transcricao_nem_deixa_ata(monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from test_gravacao import AudioFalso, Relogio

    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    janela = Janela()
    janela.gravador._backend = AudioFalso(relogio=Relogio())
    janela.gravador.iniciar("", True, 180)

    Configuracoes(janela.config, janela).apagar_tudo()

    assert janela.processador._thread is None and not janela.gravador.ativa
    assert not captura.pasta().exists() and not reuniao.pasta_das_atas().exists()
    janela.close()


def test_ajustes_nao_fecham_durante_o_download_do_modelo(monkeypatch):
    import threading

    segura = threading.Event()
    monkeypatch.setattr(stt, "modelo_baixado", lambda: False)
    monkeypatch.setattr(stt, "baixar_modelo", lambda: segura.wait(10))
    dialogo = Configuracoes(config.padrao())
    dialogo.show()

    dialogo.seguranca._baixar_modelo()
    dialogo.reject()

    assert dialogo.isVisible() and "espere terminar" in dialogo.estado.text()
    segura.set()
    dialogo.seguranca.baixa.wait()
    dialogo.reject()
    assert not dialogo.isVisible()

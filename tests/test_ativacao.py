"""Palavra de ativação "Orion" (v2, fase 8c): texto, segmentação e a vigia. Tudo falso."""

import time

import numpy as np
import pytest
from test_ditado import MicFalso, VadFalso, esperar, pcm_de

from app.voice import ativacao, stt
from app.voice.ditado import Ditado
from app.voice.vad import BLOCO, TAXA, Segmentador

# --- texto ---


@pytest.mark.parametrize(
    ("texto", "resto"),
    [
        ("Orion", ""),
        ("Orion, abre o bloco de notas.", "abre o bloco de notas."),
        ("órion abre o chrome", "abre o chrome"),
        ("Ei, Orion! Que horas são?", "Que horas são?"),
        ("OK Orion: resume a reunião", "resume a reunião"),
        ("Oryon, abre o paint", "abre o paint"),  # uma letra trocada
        ("Orian abre", "abre"),
        ("Orião, abre o paint", "abre o paint"),
        ("O Rion, abre o paint", "abre o paint"),  # o nome partido em dois
        ("Ori on abre", "abre"),
    ],
)
def test_acha_a_palavra_no_comeco(texto, resto):
    assert ativacao.procurar(texto) == (True, resto)


@pytest.mark.parametrize(
    "texto",
    [
        "abre o bloco de notas",
        "eu falei com o Orion ontem",  # a palavra no meio não acorda
        "a constelação de Orion é bonita",
        "Onion rings",  # uma letra de diferença, mas é outra palavra
        "Orlando abre",
        "",
        "e",
    ],
)
def test_nao_acorda_sem_a_palavra_no_comeco(texto):
    assert ativacao.procurar(texto)[0] is False


# --- segmentador ---


def bloco_de(amplitude, n=1):
    return np.full(BLOCO * n, amplitude, dtype=np.float32)


def segundos(s):
    return int(s * TAXA / BLOCO)


def alimentar(seg, partes):
    saida = []
    for amplitude, blocos in partes:
        saida += seg.alimentar(bloco_de(amplitude, blocos))
    return saida


def test_segmentador_entrega_uma_fala_com_a_folga_antes():
    seg = Segmentador(VadFalso())

    falas = alimentar(seg, [(0.0, segundos(1)), (0.5, segundos(1.0)), (0.0, segundos(0.8))])

    assert len(falas) == 1
    duracao = len(falas[0]) / TAXA
    assert 1.2 < duracao < 2.2  # folga + fala + pausa, sem o silêncio inteiro de antes


def test_segmentador_pausa_curta_nao_parte_a_fala():
    seg = Segmentador(VadFalso())

    falas = alimentar(
        seg,
        [(0.5, segundos(0.5)), (0.0, segundos(0.2)), (0.5, segundos(0.5)), (0.0, segundos(0.8))],
    )

    assert len(falas) == 1 and len(falas[0]) / TAXA > 1.2


def test_segmentador_descarta_estalo_curto():
    seg = Segmentador(VadFalso())

    assert alimentar(seg, [(0.5, 3), (0.0, segundos(1))]) == []  # 96 ms de som


def test_segmentador_descarta_fala_longa_e_volta_a_ouvir_na_pausa():
    seg = Segmentador(VadFalso(), maxima_s=2.0)

    falas = alimentar(
        seg,
        [(0.5, segundos(3)), (0.0, segundos(1)), (0.5, segundos(1)), (0.0, segundos(1))],
    )

    assert len(falas) == 1 and len(falas[0]) / TAXA < 2.5  # só a fala curta depois da pausa


def test_segmentador_aceita_pedacos_que_nao_fecham_um_bloco():
    seg = Segmentador(VadFalso())
    audio = np.concatenate([bloco_de(0.5, segundos(1)), bloco_de(0.0, segundos(1))])

    falas = []
    for i in range(0, len(audio), 700):  # 700 não divide 512
        falas += seg.alimentar(audio[i : i + 700])

    assert len(falas) == 1


# --- vigia ---


class ModeloPorFala:
    """Cada fala transcrita devolve o próximo texto; o aquecimento (1 s exato) não gasta nenhum."""

    def __init__(self, textos):
        self.textos, self.audios = list(textos), []

    def transcribe(self, audio, **opcoes):
        self.audios.append(len(audio))
        info = type("I", (), {"duration": max(len(audio) / 16_000, 0.1)})
        if len(audio) == 16_000 and not audio.any():
            return iter([]), info
        texto = self.textos.pop(0) if self.textos else ""
        seg = type("S", (), {"start": 0.0, "end": 1.0, "text": texto})
        return iter([seg] if texto else []), info


def vigia(textos, pausado=lambda: False, mic=None, **opcoes):
    mic = mic or MicFalso()
    modelo = ModeloPorFala(textos)
    d = Ditado(
        backend=mic,
        transcritor=lambda: stt.Transcritor(lambda disp, calc, pasta: modelo, modelo=stt.VOZ),
        detector=VadFalso,
        modelo_presente=lambda: True,
        **opcoes,
    )
    d.ligar()
    assert esperar(lambda: d.estado().fase == "pronta")
    d.vigiar(pausado)
    return d, mic, modelo


def falar(mic, segundos_de_fala=1.0):
    mic.enviar(pcm_de(segundos_de_fala, 0.5))
    mic.enviar(pcm_de(0.8, 0.0))


def test_orion_com_o_pedido_na_mesma_frase_entrega_so_o_pedido():
    d, mic, _ = vigia(["Orion, abre o bloco de notas."])
    assert d.estado().fase == "vigiando"

    falar(mic)

    assert esperar(lambda: d.estado().resultado == "texto")
    assert d.estado().texto == "abre o bloco de notas." and d.estado().fase == "vigiando"
    assert mic.fechado == 0  # continua de ouvidos abertos
    d.desligar()
    assert mic.fechado == 1


def test_so_orion_acorda_e_a_fala_seguinte_e_o_pedido():
    d, mic, _ = vigia(["Orion", "que horas são"])

    falar(mic)
    assert esperar(lambda: d.estado().acordado)
    assert d.estado().resultado == ""

    falar(mic)
    assert esperar(lambda: d.estado().resultado == "texto")
    assert d.estado().texto == "que horas são" and not d.estado().acordado
    d.desligar()


def test_conversa_sem_a_palavra_e_descartada():
    d, mic, modelo = vigia(["eu acho que sim", "pois é"])

    falar(mic)
    falar(mic)

    assert esperar(lambda: len(modelo.audios) >= 3)  # aquecimento + as duas falas
    time.sleep(0.1)
    assert d.estado().resultado == "" and not d.estado().acordado
    d.desligar()


def test_o_pedido_expira_se_ninguem_fala(monkeypatch):
    from app.voice import ditado

    monkeypatch.setattr(ditado, "COMANDO_S", 0.2)
    d, mic, _ = vigia(["Orion"])
    falar(mic)
    assert esperar(lambda: d.estado().acordado)

    assert esperar(lambda: not d.estado().acordado)
    assert d.estado().resultado == ""
    d.desligar()


def test_o_proprio_orion_ouvido_de_volta_e_descartado():
    interrompeu = []
    d, mic, _ = vigia(["Orion, abre o paint"])
    d.parar_vigia()
    d.vigiar(
        falando=lambda: True,
        ecos=lambda: ("Orion, abre o paint agora mesmo.",),
        ao_interromper=lambda: interrompeu.append(1),
    )

    falar(mic)
    time.sleep(0.3)

    assert d.estado().resultado == "" and interrompeu == []
    d.desligar()


def test_orion_por_cima_da_fala_dele_interrompe_e_entrega_o_pedido():
    interrompeu = []
    d, mic, _ = vigia(["Orion, para e abre o paint"])
    d.parar_vigia()
    d.vigiar(
        falando=lambda: True,
        ecos=lambda: ("Abri o bloco de notas para você.",),
        ao_interromper=lambda: interrompeu.append(1),
    )

    falar(mic)

    assert esperar(lambda: d.estado().resultado == "texto")
    assert interrompeu == [1] and d.estado().texto == "para e abre o paint"
    d.desligar()


def test_sem_o_orion_falando_a_palavra_nao_chama_o_corte():
    interrompeu = []
    d, mic, _ = vigia(["Orion, abre o paint"])
    d.parar_vigia()
    d.vigiar(falando=lambda: False, ao_interromper=lambda: interrompeu.append(1))

    falar(mic)

    assert esperar(lambda: d.estado().resultado == "texto") and interrompeu == []
    d.desligar()


def test_fala_comum_durante_a_fala_dele_nao_corta():
    interrompeu = []
    d, mic, modelo = vigia(["que dia bonito hoje"])
    d.parar_vigia()
    d.vigiar(falando=lambda: True, ao_interromper=lambda: interrompeu.append(1))

    falar(mic)

    assert esperar(lambda: len(modelo.audios) >= 2)
    time.sleep(0.1)
    assert interrompeu == [] and d.estado().resultado == ""
    d.desligar()


@pytest.mark.parametrize(
    ("texto", "ditas", "eco"),
    [
        ("abri o bloco de notas", ("Abri o bloco de notas para você.",), True),
        ("Abri o bloco de nota para vocês", ("Abri o bloco de notas para você.",), True),
        ("Orion", ("Eu sou o Orion, seu assistente.",), True),
        ("sim", ("Tudo bem, simples assim.",), False),  # "sim" não é palavra da frase
        ("Orion, para", ("Abri o bloco de notas para você.",), False),
        ("Orion", (), False),
    ],
)
def test_reconhece_eco_por_palavras(texto, ditas, eco):
    assert ativacao.eh_eco(texto, ditas) is eco


def test_parar_a_vigia_solta_o_microfone_e_volta_a_pronta():
    d, mic, _ = vigia([])

    d.parar_vigia()

    assert d.estado().fase == "pronta" and mic.fechado == 1
    d.ouvir()  # F9 funciona depois
    assert d.estado().fase == "ouvindo"
    d.desligar()


def test_microfone_mudo_derruba_a_vigia_com_erro(monkeypatch):
    from app.voice import ditado

    monkeypatch.setattr(ditado, "SEM_AUDIO_S", 0.2)
    d, _, _ = vigia([])

    assert esperar(lambda: d.estado().vigia_caiu)
    assert d.estado().fase == "pronta" and "não enviou áudio" in d.estado().mensagem
    d.reconhecer()
    assert not d.estado().vigia_caiu


def test_sem_microfone_a_vigia_nao_abre_e_volta_a_pronta():
    mic = MicFalso(dispositivo=None)
    d = Ditado(
        backend=mic,
        transcritor=lambda: stt.Transcritor(lambda *a: ModeloPorFala([]), modelo=stt.VOZ),
        detector=VadFalso,
        modelo_presente=lambda: True,
    )
    d.ligar()
    assert esperar(lambda: d.estado().fase == "pronta")

    with pytest.raises(stt.ErroDeVoz, match="microfone"):
        d.vigiar()
    assert d.estado().fase == "pronta"


def test_falha_do_modelo_numa_fala_nao_derruba_a_vigia():
    d, mic, modelo = vigia(["Orion, abre o paint"])
    original = modelo.transcribe
    chamadas = []

    def quebra_na_primeira(audio, **opcoes):
        chamadas.append(1)
        if len(chamadas) == 1:
            raise RuntimeError("quebrou")
        return original(audio, **opcoes)

    modelo.transcribe = quebra_na_primeira
    falar(mic)
    falar(mic)

    assert esperar(lambda: d.estado().resultado == "texto")
    d.desligar()


# --- configuração e AJUSTES ---


def test_palavra_de_ativacao_vem_desligada_e_volta_do_disco():
    from app import config

    assert config.padrao().voz_palavra_de_ativacao is False
    ligada = config.padrao()
    ligada.voz_palavra_de_ativacao = True

    assert config.de_dados(config.para_dados(ligada)).voz_palavra_de_ativacao is True
    assert (
        config.de_dados(
            {**config.para_dados(ligada), "voz_palavra_de_ativacao": "sim"}
        ).voz_palavra_de_ativacao
        is False
    )


def test_arquivo_importado_nunca_liga_o_microfone(tmp_path):
    from app import config, dados

    ligada = config.padrao()
    ligada.voz_palavra_de_ativacao = True
    destino = tmp_path / "copia.json"
    dados.exportar(ligada, destino)

    lida, _ = dados.ler_exportacao(destino)

    assert lida.voz_palavra_de_ativacao is False


def test_ajustes_mostram_e_salvam_a_palavra_de_ativacao():
    from PySide6.QtWidgets import QApplication

    from app import config
    from app.configuracoes import Configuracoes

    QApplication.instance() or QApplication([])
    dialogo = Configuracoes(config.padrao())
    assert not dialogo.seguranca.palavra_de_ativacao.isChecked()

    dialogo.seguranca.palavra_de_ativacao.setChecked(True)
    assert dialogo.salvar()

    assert config.carregar().voz_palavra_de_ativacao is True


# --- janela ---


@pytest.fixture
def janela():
    from PySide6.QtWidgets import QApplication
    from test_fala import MotorFalso, SaidaFalsa

    from app import config
    from app.janela import Janela
    from app.voice.tts import Falante

    QApplication.instance() or QApplication([])
    config.salvar(config.padrao())
    j = Janela()
    mic, modelo = MicFalso(), ModeloPorFala(["Orion, abre o bloco de notas"])
    j.mic, j.modelo = mic, modelo
    j.ditado = Ditado(
        backend=mic,
        transcritor=lambda: stt.Transcritor(lambda d, c, p: modelo, modelo=stt.VOZ),
        detector=VadFalso,
        modelo_presente=lambda: True,
    )
    j.motor, j.som = MotorFalso(), SaidaFalsa()
    j.falante = Falante(motor=lambda: j.motor, saida=lambda: j.som, modelo_presente=lambda: True)
    yield j
    j.close()


def ligar(janela):
    janela.alternar_voz()
    assert esperar(lambda: janela.ditado.estado().fase in ("pronta", "vigiando"))


def test_com_a_opcao_desligada_a_voz_nao_abre_o_microfone_sozinha(janela):
    ligar(janela)
    janela._atualizar_voz()
    time.sleep(0.1)

    assert janela.ditado.estado().fase == "pronta" and janela.mic.receber is None


def test_com_a_opcao_ligada_a_voz_vigia_e_o_pedido_cai_na_barra_sem_enviar(janela):
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()
    assert janela.ditado.estado().fase == "vigiando"
    assert janela.botao_microfone.text() == "OUÇO ORION"
    enviadas = len(janela.historico.mensagens)

    falar(janela.mic)
    assert esperar(lambda: janela.ditado.estado().resultado == "texto")
    janela._atualizar_voz()

    assert janela.entrada.toPlainText() == "abre o bloco de notas"
    assert len(janela.historico.mensagens) == enviadas  # nada foi ao modelo


def test_so_orion_mostra_que_acordou_no_botao(janela):
    janela.modelo.textos = ["Orion"]
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()

    falar(janela.mic)
    assert esperar(lambda: janela.ditado.estado().acordado)
    janela._atualizar_voz()

    assert janela.botao_microfone.text() == "OUVINDO"


def test_desmarcar_a_opcao_fecha_o_microfone(janela):
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()
    assert janela.ditado.estado().fase == "vigiando"

    janela.config.voz_palavra_de_ativacao = False
    janela._atualizar_voz()

    assert janela.ditado.estado().fase == "pronta" and janela.mic.fechado == 1


def test_gravando_a_reuniao_a_vigia_para_e_volta_depois(janela, monkeypatch):
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()
    monkeypatch.setattr(type(janela.gravador), "ativa", property(lambda self: True))

    janela._atualizar_voz()
    assert janela.ditado.estado().fase == "pronta" and janela.mic.fechado == 1

    monkeypatch.setattr(type(janela.gravador), "ativa", property(lambda self: False))
    janela._atualizar_voz()
    assert janela.ditado.estado().fase == "vigiando"


def test_f9_na_vigia_passa_o_microfone_para_a_fala(janela):
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()

    janela.falar()

    assert janela.ditado.estado().fase == "ouvindo"
    assert janela.mic.fechado == 1  # o da vigia foi fechado; o da fala está aberto


def test_vigia_que_cai_nao_tenta_de_novo_em_loop(janela, monkeypatch):
    from app.voice import ditado

    monkeypatch.setattr(ditado, "SEM_AUDIO_S", 0.2)
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()

    assert esperar(lambda: janela.ditado.estado().vigia_caiu)
    janela._atualizar_voz()
    janela._atualizar_voz()

    assert janela.ditado.estado().fase == "pronta"
    assert janela.notificacoes.lista.count() == 1


def test_desligar_a_voz_fecha_a_vigia(janela):
    janela.config.voz_palavra_de_ativacao = True
    ligar(janela)
    janela._atualizar_voz()

    janela.alternar_voz()

    assert janela.ditado.estado().fase == "desligada" and janela.mic.fechado == 1


def test_a_vigia_transcreve_com_a_dica_do_nome():
    from app.voice import ditado

    d, mic, modelo = vigia(["Orion, abre o paint"])
    dicas = []
    original = modelo.transcribe
    modelo.transcribe = lambda audio, **o: (
        dicas.append(o.get("initial_prompt")) or original(audio, **o)
    )

    falar(mic)

    assert esperar(lambda: d.estado().resultado == "texto")
    assert dicas == [ditado.DICA_DA_VIGIA] and dicas[0].startswith("Orion")
    d.desligar()

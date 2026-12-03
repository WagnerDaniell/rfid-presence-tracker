"""
Orquestrador principal do servidor de controle de presença RFID.

Integra a camada de comunicação Bluetooth (``bluetooth_handler.py``) com a
camada de persistência SQLite (``database.py``) para validar tags RFID em
tempo real, acionar os LEDs de feedback no Arduino e registrar auditoria
de acessos.

Execução (a partir da raiz do repositório):
    python server/server.py
"""

from datetime import datetime
import os
from pathlib import Path
import sys
import time
from typing import Optional

SERVER_DIR = Path(__file__).resolve().parent
ROOT_DIR = SERVER_DIR.parent

for _caminho in (str(SERVER_DIR), str(ROOT_DIR)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

import bluetooth_handler  # noqa: E402
import database  # noqa: E402


def _carregar_janela_debounce(padrao: float = 3.0) -> float:
    """Carrega a janela de debounce (em segundos) a partir do ambiente."""
    valor = os.getenv("DEBOUNCE_SECONDS")
    if valor is None:
        return padrao
    try:
        segundos = float(valor)
        return segundos if segundos >= 0 else padrao
    except ValueError:
        return padrao


# Janela (em segundos) para ignorar leituras repetidas consecutivas do mesmo UID.
JANELA_DEBOUNCE = _carregar_janela_debounce(3.0)

# Intervalo (em segundos) entre verificações da fila serial quando não há leitura.
INTERVALO_LEITURA = 0.1


def _horario_formatado() -> str:
    """Retorna a data e hora atuais no formato DD/MM/AAAA HH:MM:SS."""
    return datetime.now().strftime("%d/%m/%Y %H:%M:%S")


def leitura_em_debounce(
    uid: str,
    ultimo_uid: Optional[str],
    ultimo_timestamp: Optional[float],
    agora: float,
    janela_debounce: Optional[float] = None,
) -> bool:
    """
    Indica se a leitura atual deve ser ignorada por repetição recente.

    Retorna True quando o mesmo UID foi processado há menos de
    ``janela_debounce`` segundos.
    """
    if ultimo_uid is None or ultimo_timestamp is None:
        return False

    janela = JANELA_DEBOUNCE if janela_debounce is None else janela_debounce
    return uid == ultimo_uid and (agora - ultimo_timestamp) < janela


def processar_uid(uid: str) -> bool:
    """
    Valida um UID no banco de dados, responde ao Arduino e registra o log.

    Retorna True quando o acesso é permitido e False quando é negado.
    """
    usuario = database.buscar_usuario(uid)
    horario = _horario_formatado()

    if usuario is not None and usuario["ativo"]:
        nome = usuario["nome"]
        bluetooth_handler.enviar_resposta(True)
        database.registrar_log(uid, nome, "PERMITIDO")
        print(f"[{horario}] ACESSO PERMITIDO -> {nome} ({uid})")
        return True

    if usuario is None:
        nome_log = "Desconhecido"
        motivo = "Tag não cadastrada"
    else:
        nome_log = usuario["nome"]
        motivo = f"Usuário bloqueado - {nome_log}"

    bluetooth_handler.enviar_resposta(False)
    database.registrar_log(uid, nome_log, "NEGADO")
    print(f"[{horario}] ACESSO NEGADO -> {motivo} ({uid})")
    return False


def iniciar_servidor(janela_debounce: Optional[float] = None) -> None:
    """
    Inicializa o banco SQLite, conecta ao HC-05 e executa o loop principal
    de validação em tempo real até ser interrompido (Ctrl+C).
    """
    database.inicializar_banco()

    ultimo_uid: Optional[str] = None
    ultimo_timestamp: Optional[float] = None

    try:
        if bluetooth_handler.conectar() is None:
            print("[Servidor] Não foi possível iniciar: falha na conexão Bluetooth.")
            return

        print("[Servidor] Servidor RFID iniciado. Aguardando aproximação de tags...")
        print("[Servidor] Pressione Ctrl+C para encerrar com segurança.")

        while True:
            uid = bluetooth_handler.ler_uid()

            if uid is not None:
                agora = time.time()
                if not leitura_em_debounce(
                    uid, ultimo_uid, ultimo_timestamp, agora, janela_debounce
                ):
                    ultimo_uid = uid
                    ultimo_timestamp = agora
                    processar_uid(uid)
                continue

            if not bluetooth_handler.esta_conectado():
                print("[Servidor] Conexão Bluetooth perdida. Encerrando servidor.")
                break

            time.sleep(INTERVALO_LEITURA)
    except KeyboardInterrupt:
        print("\n[Servidor] Encerramento solicitado pelo usuário (Ctrl+C).")
    finally:
        bluetooth_handler.desconectar()


if __name__ == "__main__":
    iniciar_servidor()

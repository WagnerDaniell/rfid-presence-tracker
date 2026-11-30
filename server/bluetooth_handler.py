"""
Módulo de comunicação Bluetooth (HC-05) com o Arduino.

Isola toda a dependência do pyserial: nenhum outro módulo do sistema
precisa importar ``serial``. O restante do servidor usa apenas as
funções públicas abaixo.

Contrato com o firmware (firmware/firmware.ino):
    - Entrada: o Arduino envia o UID da tag em hexadecimal maiúsculo,
      com os bytes separados por espaço e terminado em nova linha.
      Exemplo: "04 A2 1F 8B\\r\\n" (UIDs de 4, 7 ou 10 bytes).
    - Saída: o servidor responde com um único byte:
        b"1" -> presença registrada (LED verde)
        b"0" -> tag não cadastrada / erro (LED vermelho)

Funções públicas:
    conectar(porta, baud_rate)  -> abre a conexão serial
    ler_uid()                   -> retorna o UID lido ou None
    enviar_resposta(autorizado) -> envia b"1" ou b"0" ao Arduino
    desconectar()               -> fecha a conexão com segurança
    esta_conectado()            -> indica se a conexão está ativa

Teste manual com o hardware (a partir da raiz do repositório):
    python server/bluetooth_handler.py
"""

import re
import sys
import time
from typing import Optional

import serial

from config import SERIAL_PORT, BAUD_RATE

# Tempo (em segundos) aguardado após abrir a porta, para o HC-05/Arduino
# estabilizarem. Os testes podem alterar este valor para 0.
TEMPO_ESTABILIZACAO = 2

# UID válido: de 4 a 10 bytes em hexadecimal, separados por um espaço.
# Ex.: "04 A2 1F 8B". Qualquer outra coisa é tratada como ruído.
PADRAO_UID = re.compile(r"^[0-9A-F]{2}( [0-9A-F]{2}){3,9}$")

# Conexão serial ativa (None quando desconectado).
_conexao = None


def _limpar_conexao() -> None:
    """Fecha a conexão atual (se houver) sem lançar exceções."""
    global _conexao
    if _conexao is not None:
        try:
            _conexao.close()
        except Exception:
            pass
    _conexao = None


def esta_conectado() -> bool:
    """Retorna True se existe uma conexão serial aberta."""
    return _conexao is not None and _conexao.is_open


def conectar(porta: Optional[str] = None, baud_rate: Optional[int] = None):
    """
    Abre a conexão serial com o módulo HC-05.

    Usa SERIAL_PORT e BAUD_RATE do config.py quando os parâmetros não
    são informados. Se já houver uma conexão aberta, ela é reaproveitada.

    Retorna a instância da conexão aberta, ou None em caso de falha.
    """
    global _conexao

    if esta_conectado():
        return _conexao

    if porta is None:
        porta = SERIAL_PORT
    if baud_rate is None:
        baud_rate = BAUD_RATE

    try:
        print(f"[Bluetooth] Conectando na porta {porta} ({baud_rate} baud)...")
        _conexao = serial.serial_for_url(porta, baudrate=baud_rate, timeout=1)

        # Aguarda a estabilização e descarta o ruído inicial do buffer.
        time.sleep(TEMPO_ESTABILIZACAO)
        _conexao.reset_input_buffer()

        print(f"[Bluetooth] Conectado na porta {porta}.")
        return _conexao
    except serial.SerialException as erro:
        print(f"[Bluetooth] Erro ao abrir a porta {porta}: {erro}")
        print(
            "[Bluetooth] Verifique se o HC-05 está pareado e ligado, e se a "
            "porta COM configurada em SERIAL_PORT no arquivo .env está correta."
        )
        _limpar_conexao()
        return None


def ler_uid() -> Optional[str]:
    """
    Lê um UID enviado pelo Arduino, se houver dados disponíveis.

    Não bloqueia quando não há dados. Retorna o UID em maiúsculas
    (ex.: "04 A2 1F 8B") ou None se não houver leitura válida.
    """
    if not esta_conectado():
        return None

    try:
        if _conexao.in_waiting <= 0:
            return None

        linha = _conexao.readline()
    except (serial.SerialException, OSError) as erro:
        print(f"[Bluetooth] Erro ao ler da porta serial: {erro}")
        print("[Bluetooth] Conexão perdida. Verifique o módulo HC-05.")
        _limpar_conexao()
        return None

    uid = linha.decode("utf-8", errors="ignore").strip().upper()

    if not uid:
        return None

    if not PADRAO_UID.match(uid):
        # Ruído ou mensagem fora do formato esperado: ignora.
        return None

    return uid


def enviar_resposta(autorizado: bool) -> bool:
    """
    Envia a resposta ao Arduino: b"1" (LED verde) ou b"0" (LED vermelho).

    Retorna True se a resposta foi enviada com sucesso, False caso contrário.
    """
    if not esta_conectado():
        print("[Bluetooth] Aviso: não há conexão ativa para enviar a resposta.")
        return False

    resposta = b"1" if autorizado else b"0"

    try:
        _conexao.write(resposta)
        _conexao.flush()
        return True
    except (serial.SerialException, OSError) as erro:
        print(f"[Bluetooth] Erro ao enviar resposta: {erro}")
        print("[Bluetooth] Conexão perdida. Verifique o módulo HC-05.")
        _limpar_conexao()
        return False


def desconectar() -> None:
    """Fecha a conexão serial. Pode ser chamada várias vezes com segurança."""
    if _conexao is None:
        return

    estava_aberta = _conexao.is_open
    _limpar_conexao()

    if estava_aberta:
        print("[Bluetooth] Conexão encerrada.")


if __name__ == "__main__":
    # Teste manual com o hardware real: lê tags e alterna os LEDs
    # (primeira leitura -> verde, segunda -> vermelho, e assim por diante).
    if conectar() is None:
        print("[Bluetooth] Não foi possível conectar. Encerrando o teste.")
        sys.exit(1)

    print("[Bluetooth] Aproxime uma tag RFID do leitor.")
    print("[Bluetooth] As respostas alternam entre LED verde e LED vermelho.")
    print("[Bluetooth] Pressione Ctrl+C para sair.")

    proxima_autorizada = True

    try:
        while True:
            uid = ler_uid()

            if uid is not None:
                print(f"[Bluetooth] UID lido: {uid}")

                if enviar_resposta(proxima_autorizada):
                    if proxima_autorizada:
                        print("[Bluetooth] Enviado '1' -> LED VERDE deve acender.")
                    else:
                        print("[Bluetooth] Enviado '0' -> LED VERMELHO deve acender.")

                proxima_autorizada = not proxima_autorizada

            if not esta_conectado():
                print("[Bluetooth] Conexão perdida. Encerrando o teste.")
                break

            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\n[Bluetooth] Teste interrompido pelo usuário.")
    finally:
        desconectar()

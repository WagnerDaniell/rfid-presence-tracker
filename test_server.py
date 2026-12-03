"""Testes unitários e de integração da Task 4 (server/server.py)."""

import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent
SERVER_DIR = ROOT_DIR / "server"

for _caminho in (str(SERVER_DIR), str(ROOT_DIR)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)


def _garantir_dependencias_opcionais():
    """Cria stubs mínimos caso pyserial/python-dotenv não estejam instalados."""
    try:
        import dotenv  # noqa: F401
    except ModuleNotFoundError:
        dotenv_stub = types.ModuleType("dotenv")
        dotenv_stub.load_dotenv = lambda *args, **kwargs: False
        sys.modules["dotenv"] = dotenv_stub

    try:
        import serial  # noqa: F401
        return True
    except ModuleNotFoundError:
        serial_stub = types.ModuleType("serial")
        serial_stub.SerialException = type("SerialException", (Exception,), {})
        serial_stub.serial_for_url = MagicMock()
        sys.modules["serial"] = serial_stub
        return False


PYSERIAL_DISPONIVEL = _garantir_dependencias_opcionais()

import bluetooth_handler  # noqa: E402
import database  # noqa: E402

_spec_servidor = importlib.util.spec_from_file_location(
    "rfid_server", SERVER_DIR / "server.py"
)
servidor = importlib.util.module_from_spec(_spec_servidor)
_spec_servidor.loader.exec_module(servidor)


class TestServidorRFID(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.db_path = Path(self.temp_dir.name) / "acesso_rfid.db"

        patcher_db = patch.object(database, "DB_PATH", self.db_path)
        patcher_db.start()
        self.addCleanup(patcher_db.stop)

        database.inicializar_banco()
        bluetooth_handler._conexao = None

    def test_tag_cadastrada_e_ativa_permite_acesso(self):
        database.cadastrar_usuario("04 A2 1F 8B", "Wagner", "Aluno")

        saida = io.StringIO()
        with patch.object(
            servidor.bluetooth_handler, "enviar_resposta", return_value=True
        ) as mock_enviar, contextlib.redirect_stdout(saida):
            autorizado = servidor.processar_uid("04 A2 1F 8B")

        self.assertTrue(autorizado)
        mock_enviar.assert_called_once_with(True)

        logs = database.listar_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["uid"], "04 A2 1F 8B")
        self.assertEqual(logs[0]["usuario_nome"], "Wagner")
        self.assertEqual(logs[0]["status"], "PERMITIDO")

        padrao_terminal = (
            r"^\[\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}\] "
            r"ACESSO PERMITIDO -> Wagner \(04 A2 1F 8B\)$"
        )
        self.assertRegex(saida.getvalue().strip(), padrao_terminal)

    def test_tag_nao_cadastrada_nega_acesso(self):
        saida = io.StringIO()
        with patch.object(
            servidor.bluetooth_handler, "enviar_resposta", return_value=True
        ) as mock_enviar, contextlib.redirect_stdout(saida):
            autorizado = servidor.processar_uid("FF EE DD CC")

        self.assertFalse(autorizado)
        mock_enviar.assert_called_once_with(False)

        logs = database.listar_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["uid"], "FF EE DD CC")
        self.assertEqual(logs[0]["usuario_nome"], "Desconhecido")
        self.assertEqual(logs[0]["status"], "NEGADO")

        padrao_terminal = (
            r"^\[\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}\] "
            r"ACESSO NEGADO -> Tag não cadastrada \(FF EE DD CC\)$"
        )
        self.assertRegex(saida.getvalue().strip(), padrao_terminal)

    def test_tag_bloqueada_nega_acesso_preservando_nome(self):
        database.cadastrar_usuario("04 A2 1F 8B", "Pedro", "Aluno")
        database.alternar_status_usuario("04 A2 1F 8B")

        saida = io.StringIO()
        with patch.object(
            servidor.bluetooth_handler, "enviar_resposta", return_value=True
        ) as mock_enviar, contextlib.redirect_stdout(saida):
            autorizado = servidor.processar_uid("04 A2 1F 8B")

        self.assertFalse(autorizado)
        mock_enviar.assert_called_once_with(False)

        logs = database.listar_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["usuario_nome"], "Pedro")
        self.assertEqual(logs[0]["status"], "NEGADO")

        padrao_terminal = (
            r"^\[\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}\] "
            r"ACESSO NEGADO -> Usuário bloqueado - Pedro \(04 A2 1F 8B\)$"
        )
        self.assertRegex(saida.getvalue().strip(), padrao_terminal)

    def test_debounce_segurar_mesma_tag_por_2_segundos_gera_apenas_1_log(self):
        database.cadastrar_usuario("04 A2 1F 8B", "Wagner", "Aluno")

        leituras = [
            "04 A2 1F 8B",  # t = 10.0s -> processa (1º log)
            "04 A2 1F 8B",  # t = 11.0s -> ignora (1s depois)
            "04 A2 1F 8B",  # t = 12.0s -> ignora (2s segurando a tag na antena)
            None,           # fila vazia -> KeyboardInterrupt encerra o loop
        ]
        tempos = [10.0, 11.0, 12.0]

        with (
            patch.object(servidor.bluetooth_handler, "conectar", return_value=MagicMock()),
            patch.object(servidor.bluetooth_handler, "esta_conectado", return_value=True),
            patch.object(servidor.bluetooth_handler, "ler_uid", side_effect=leituras),
            patch.object(servidor.bluetooth_handler, "enviar_resposta", return_value=True) as mock_enviar,
            patch.object(servidor.bluetooth_handler, "desconectar") as mock_desconectar,
            patch.object(servidor.time, "time", side_effect=tempos),
            patch.object(servidor.time, "sleep", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            servidor.iniciar_servidor(janela_debounce=3.0)

        mock_enviar.assert_called_once_with(True)
        self.assertEqual(len(database.listar_logs()), 1)
        mock_desconectar.assert_called_once()

    def test_debounce_libera_outra_tag_imediata_e_mesma_tag_apos_janela(self):
        database.cadastrar_usuario("04 A2 1F 8B", "Wagner", "Aluno")
        database.cadastrar_usuario("11 22 33 44", "Maria", "Professora")

        leituras = [
            "04 A2 1F 8B",  # t = 0.0s -> processa Wagner
            "04 A2 1F 8B",  # t = 1.5s -> ignora (debounce)
            "11 22 33 44",  # t = 2.0s -> tag diferente: processa Maria imediatamente
            "11 22 33 44",  # t = 3.0s -> ignora Maria (apenas 1.0s após t=2.0s)
            "11 22 33 44",  # t = 5.1s -> 3.1s após t=2.0s: processa Maria novamente
            None,
        ]
        tempos = [0.0, 1.5, 2.0, 3.0, 5.1]

        with (
            patch.object(servidor.bluetooth_handler, "conectar", return_value=MagicMock()),
            patch.object(servidor.bluetooth_handler, "esta_conectado", return_value=True),
            patch.object(servidor.bluetooth_handler, "ler_uid", side_effect=leituras),
            patch.object(servidor.bluetooth_handler, "enviar_resposta", return_value=True) as mock_enviar,
            patch.object(servidor.bluetooth_handler, "desconectar") as mock_desconectar,
            patch.object(servidor.time, "time", side_effect=tempos),
            patch.object(servidor.time, "sleep", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            servidor.iniciar_servidor(janela_debounce=3.0)

        self.assertEqual(mock_enviar.call_count, 3)
        logs = database.listar_logs()
        self.assertEqual(len(logs), 3)
        self.assertEqual(
            [item["usuario_nome"] for item in logs],
            ["Maria", "Maria", "Wagner"],
        )
        mock_desconectar.assert_called_once()

    def test_falha_ao_conectar_inicializa_banco_e_encerra_limpo(self):
        novo_db = Path(self.temp_dir.name) / "novo_banco.db"
        with (
            patch.object(database, "DB_PATH", novo_db),
            patch.object(servidor.bluetooth_handler, "conectar", return_value=None) as mock_conectar,
            patch.object(servidor.bluetooth_handler, "ler_uid") as mock_ler,
            patch.object(servidor.bluetooth_handler, "desconectar") as mock_desconectar,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            servidor.iniciar_servidor()

        self.assertTrue(novo_db.exists())
        mock_conectar.assert_called_once()
        mock_ler.assert_not_called()
        mock_desconectar.assert_called_once()

    def test_queda_conexao_encerra_loop_e_chama_desconectar(self):
        with (
            patch.object(servidor.bluetooth_handler, "conectar", return_value=MagicMock()),
            patch.object(servidor.bluetooth_handler, "ler_uid", return_value=None),
            patch.object(servidor.bluetooth_handler, "esta_conectado", return_value=False),
            patch.object(servidor.bluetooth_handler, "desconectar") as mock_desconectar,
            contextlib.redirect_stdout(io.StringIO()) as saida,
        ):
            servidor.iniciar_servidor()

        self.assertIn("Conexão Bluetooth perdida", saida.getvalue())
        mock_desconectar.assert_called_once()

    @unittest.skipUnless(PYSERIAL_DISPONIVEL, "Requer pyserial instalado para porta loop://")
    def test_integracao_porta_serial_simulada_loop(self):
        database.cadastrar_usuario("04 A2 1F 8B", "Wagner", "Aluno")

        with (
            patch.object(bluetooth_handler, "TEMPO_ESTABILIZACAO", 0),
            patch.object(bluetooth_handler, "SERIAL_PORT", "loop://"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            conexao = bluetooth_handler.conectar()
            self.assertIsNotNone(conexao)
            try:
                # Simula o Arduino enviando UID válido pelo HC-05
                conexao.write(b"04 A2 1F 8B\r\n")

                leituras_feitas = 0

                def dormir_e_parar(_intervalo):
                    nonlocal leituras_feitas
                    leituras_feitas += 1
                    if leituras_feitas >= 1:
                        raise KeyboardInterrupt

                with patch.object(servidor.time, "sleep", side_effect=dormir_e_parar):
                    servidor.iniciar_servidor(janela_debounce=3.0)
            finally:
                bluetooth_handler.desconectar()

        logs = database.listar_logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["status"], "PERMITIDO")
        self.assertFalse(bluetooth_handler.esta_conectado())


if __name__ == "__main__":
    unittest.main()

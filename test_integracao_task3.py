"""Testa o contrato Bluetooth/SQLite, sem hardware ou dependências externas."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch, MagicMock
import database

class TestIntegracao(unittest.TestCase):
    def test_contrato(self):
        serial = types.ModuleType('serial')
        serial.SerialException = type('SerialException', (Exception,), {})
        config = types.ModuleType('config')
        config.SERIAL_PORT, config.BAUD_RATE = 'COM5', 9600
        with patch.dict(sys.modules, {'serial': serial, 'config': config}), tempfile.TemporaryDirectory() as tmp, patch.object(database, 'DB_PATH', Path(tmp) / 'teste.db'):
            spec = importlib.util.spec_from_file_location('bluetooth_test', Path(__file__).parent / 'server' / 'bluetooth_handler.py')
            bt = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bt)
            conn = MagicMock(is_open=True, in_waiting=12)
            bt._conexao = conn
            database.inicializar_banco()
            database.cadastrar_usuario('04 A2 1F 8B', 'Pedro', 'Aluno')
            for raw, expected in [(b'04 a2 1f 8b\r\n', True), (b'AA BB CC DD\r\n', False), (b'04 A2 1F 8B\r\n', False)]:
                conn.readline.return_value = raw
                uid = bt.ler_uid()
                self.assertIsNotNone(uid)
                user = database.buscar_usuario(uid)
                allowed = bool(user and user['ativo'])
                self.assertEqual(allowed, expected)
                self.assertTrue(bt.enviar_resposta(allowed))
                conn.write.assert_called_with(b'1' if allowed else b'0')
                database.registrar_log(uid, user['nome'] if user else 'Desconhecido', 'PERMITIDO' if allowed else 'NEGADO')
                if expected:
                    database.alternar_status_usuario(uid)
            self.assertEqual([x['status'] for x in database.listar_logs()], ['NEGADO','NEGADO','PERMITIDO'])
            bt.desconectar()
            conn.close.assert_called_once()

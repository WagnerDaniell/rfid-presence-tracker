from contextlib import closing
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import database as db


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'acesso_rfid.db'
        p = patch.object(db, 'DB_PATH', self.path)
        p.start()
        self.addCleanup(p.stop)
        db.inicializar_banco()

    def test_schema(self):
        with closing(sqlite3.connect(self.path)) as conn:
            for tabela, campos in [('usuarios', ['id','uid','nome','cargo','ativo','criado_em']), ('logs_acesso', ['id','uid','usuario_nome','status','data_hora'])]:
                self.assertEqual([r[1] for r in conn.execute(f'PRAGMA table_info({tabela})')], campos)

    def test_fluxo_obrigatorio(self):
        self.assertTrue(db.cadastrar_usuario('04 A2 1F 8B', 'Pedro', 'Aluno'))
        self.assertIs(db.buscar_usuario('04 A2 1F 8B')['ativo'], True)
        self.assertIs(db.alternar_status_usuario('04 A2 1F 8B'), False)
        self.assertIs(db.buscar_usuario('04 A2 1F 8B')['ativo'], False)
        db.registrar_log('04 A2 1F 8B', 'Pedro', 'NEGADO')
        self.assertEqual(db.listar_logs()[0]['status'], 'NEGADO')

    def test_normalizacao(self):
        db.cadastrar_usuario(' 04 a2 1f 8b ', 'Pedro', 'Aluno')
        self.assertEqual(db.buscar_usuario(' 04 a2 1f 8b ')['uid'], '04 A2 1F 8B')

    def test_duplicado(self):
        self.assertTrue(db.cadastrar_usuario('AA', 'Pedro', 'Aluno'))
        self.assertFalse(db.cadastrar_usuario(' aa ', 'Outro', 'Aluno'))
        self.assertEqual(db.buscar_usuario('AA')['nome'], 'Pedro')

    def test_inexistente(self):
        self.assertIsNone(db.buscar_usuario('AA'))
        self.assertIsNone(db.alternar_status_usuario('AA'))

    def test_reativacao_preserva_historico(self):
        db.cadastrar_usuario('AA', 'Pedro', 'Aluno')
        db.registrar_log('AA', 'Pedro', 'PERMITIDO')
        db.alternar_status_usuario('AA')
        self.assertIs(db.alternar_status_usuario('AA'), True)
        self.assertEqual(len(db.listar_logs()), 1)

    def test_persistencia(self):
        db.cadastrar_usuario('AA', 'Pedro', 'Aluno')
        db.registrar_log('AA', 'Pedro', 'PERMITIDO')
        db.inicializar_banco()
        self.assertEqual(db.buscar_usuario('AA')['nome'], 'Pedro')
        self.assertEqual(len(db.listar_logs()), 1)

    def test_injecao_sql(self):
        ataque = "AA' OR 1=1 --"
        db.cadastrar_usuario('AA', "D'Ávila", 'Aluno')
        self.assertIsNone(db.buscar_usuario(ataque))
        self.assertIsNone(db.alternar_status_usuario(ataque))
        self.assertTrue(db.cadastrar_usuario(ataque, 'Teste', None))
        self.assertEqual(db.buscar_usuario('AA')['nome'], "D'Ávila")
        self.assertEqual(len(db.listar_usuarios()), 2)

    def test_logs_limite_ordem_timestamp(self):
        for i in range(25):
            db.registrar_log(str(i), 'Desconhecido', 'NEGADO')
        self.assertEqual(len(db.listar_logs()), 20)
        self.assertEqual([r['uid'] for r in db.listar_logs(3)], ['24','23','22'])
        datetime.strptime(db.listar_logs(1)[0]['data_hora'], '%Y-%m-%d %H:%M:%S')
        self.assertEqual(db.listar_logs(0), [])

    def test_status_invalido(self):
        with self.assertRaises(ValueError):
            db.registrar_log('AA', None, 'INVALIDO')
        self.assertEqual(db.listar_logs(), [])

    def test_limite_invalido(self):
        with self.assertRaises(ValueError):
            db.listar_logs(-1)

    def test_listar_usuarios(self):
        db.cadastrar_usuario('AA', 'Pedro', 'Aluno')
        db.cadastrar_usuario('BB', 'Maria', 'Professora')
        db.alternar_status_usuario('BB')
        self.assertEqual([u['ativo'] for u in db.listar_usuarios()], [True, False])

    def test_campos_obrigatorios(self):
        with self.assertRaises(ValueError):
            db.cadastrar_usuario(' ', 'Pedro', None)
        with self.assertRaises(ValueError):
            db.cadastrar_usuario('AA', ' ', None)


if __name__ == '__main__':
    unittest.main()

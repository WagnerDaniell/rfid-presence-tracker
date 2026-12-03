"""Persistência SQLite de usuários e tentativas de acesso RFID."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / 'acesso_rfid.db'


@contextmanager
def _conexao():
    conexao = sqlite3.connect(DB_PATH)
    conexao.row_factory = sqlite3.Row
    try:
        with conexao:
            yield conexao
    finally:
        conexao.close()


def _agora():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def _usuario(linha):
    if linha is None:
        return None
    dados = dict(linha)
    dados['ativo'] = dados['ativo'] == 1
    return dados


def inicializar_banco():
    """Cria o banco e suas tabelas sem apagar dados existentes."""
    with _conexao() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT UNIQUE NOT NULL,
            nome TEXT NOT NULL,
            cargo TEXT,
            ativo INTEGER DEFAULT 1,
            criado_em TEXT
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS logs_acesso (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT NOT NULL,
            usuario_nome TEXT,
            status TEXT NOT NULL,
            data_hora TEXT NOT NULL
        )''')


def buscar_usuario(uid: str):
    """Retorna um dicionário com ativo booleano, ou None."""
    with _conexao() as conn:
        return _usuario(conn.execute('SELECT * FROM usuarios WHERE uid = ?',
                                    (uid.strip().upper(),)).fetchone())


def cadastrar_usuario(uid, nome, cargo):
    """Retorna True no cadastro ou False se o UID já existe."""
    uid = uid.strip().upper()
    nome = nome.strip()
    if not uid or not nome:
        raise ValueError('UID e nome são obrigatórios.')
    try:
        with _conexao() as conn:
            conn.execute('INSERT INTO usuarios (uid, nome, cargo, criado_em) VALUES (?, ?, ?, ?)',
                         (uid, nome, cargo, _agora()))
    except sqlite3.IntegrityError:
        return False
    return True


def alternar_status_usuario(uid):
    """Retorna o novo estado booleano, ou None se o UID não existe."""
    uid = uid.strip().upper()
    with _conexao() as conn:
        cursor = conn.execute('UPDATE usuarios SET ativo = CASE WHEN ativo = 1 THEN 0 ELSE 1 END WHERE uid = ?', (uid,))
        if cursor.rowcount == 0:
            return None
        return conn.execute('SELECT ativo FROM usuarios WHERE uid = ?', (uid,)).fetchone()['ativo'] == 1


def listar_usuarios():
    """Lista todos os usuários para integração com a Task 5."""
    with _conexao() as conn:
        return [_usuario(linha) for linha in conn.execute('SELECT * FROM usuarios ORDER BY id')]


def registrar_log(uid, usuario_nome, status):
    """Registra uma tentativa de acesso, inclusive de tags desconhecidas."""
    if status not in ('PERMITIDO', 'NEGADO'):
        raise ValueError('Status deve ser PERMITIDO ou NEGADO.')
    with _conexao() as conn:
        conn.execute('INSERT INTO logs_acesso (uid, usuario_nome, status, data_hora) VALUES (?, ?, ?, ?)',
                     (uid.strip().upper(), usuario_nome, status, _agora()))


def listar_logs(limite=20):
    """Retorna os logs mais recentes, com desempate pelo ID."""
    if not isinstance(limite, int) or isinstance(limite, bool) or limite < 0:
        raise ValueError('Limite deve ser um inteiro não negativo.')
    with _conexao() as conn:
        return [dict(linha) for linha in conn.execute(
            'SELECT * FROM logs_acesso ORDER BY data_hora DESC, id DESC LIMIT ?', (limite,))]

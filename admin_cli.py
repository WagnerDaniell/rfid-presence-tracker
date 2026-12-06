import re
from datetime import datetime

import database




def normalizar_uid(texto):
    """Normaliza para o formato do firmware.
    Retorna None se não for um UID hexadecimal válido (4 a 10 bytes)."""
    limpo = re.sub(r"\s+", "", texto).upper()
    if not re.fullmatch(r"[0-9A-F]{8,20}", limpo) or len(limpo) % 2:
        return None
    return " ".join(limpo[i:i + 2] for i in range(0, len(limpo), 2))


def ler_obrigatorio(prompt):
    """Repete a pergunta até o usuário digitar algo não vazio."""
    while True:
        valor = input(prompt).strip()
        if valor:
            return valor
        print("Campo obrigatório, não pode ficar vazio.")


def ler_uid(prompt):
    """Repete até receber um UID válido; retorna já normalizado."""
    while True:
        uid = normalizar_uid(ler_obrigatorio(prompt))
        if uid:
            return uid
        print("UID inválido. Use hexadecimal, ex.: 04 A2 1F 8B")


def formatar_data(data_hora):
    try:
        return datetime.strptime(data_hora, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M:%S")
    except (ValueError, TypeError):
        return str(data_hora)


# ---------- opções do menu ----------

def cadastrar_tag():
    print("\n--- Cadastrar nova tag ---")
    uid = ler_uid("UID da tag: ")
    nome = ler_obrigatorio("Nome: ")
    cargo = ler_obrigatorio("Cargo/Matrícula: ")

    try:
        cadastrado = database.cadastrar_usuario(uid, nome, cargo)
    except ValueError as erro:
        print(f"Erro: {erro}")
        return

    if cadastrado:
        print(f"Tag {uid} cadastrada para {nome}.")
    else:
        print(f"Aviso: o UID {uid} já está cadastrado.")


def listar_usuarios_cli():
    print("\n--- Usuários cadastrados ---")
    usuarios = database.listar_usuarios()
    if not usuarios:
        print("Nenhum usuário cadastrado.")
        return

    print(f"{'ID':<4} {'UID':<24} {'NOME':<25} {'CARGO':<20} STATUS")
    print("-" * 85)
    for u in usuarios:
        status = "ATIVO" if u["ativo"] else "BLOQUEADO"
        print(f"{u['id']:<4} {u['uid']:<24} {u['nome'][:25]:<25} "
              f"{(u['cargo'] or '-')[:20]:<20} {status}")


def alternar_status_cli():
    print("\n--- Ativar / Bloquear acesso ---")
    entrada = ler_obrigatorio("UID ou ID do usuário: ")

    # Número curto = ID do usuário (um UID tem no mínimo 8 dígitos hex).
    if entrada.isdigit() and len(entrada) < 8:
        usuario = next((u for u in database.listar_usuarios() if u["id"] == int(entrada)), None)
        if usuario is None:
            print(f"Nenhum usuário com ID {entrada}.")
            return
        uid = usuario["uid"]
    else:
        uid = normalizar_uid(entrada)
        if uid is None:
            print("UID inválido. Use hexadecimal, ex.: 04 A2 1F 8B")
            return

    novo_estado = database.alternar_status_usuario(uid)
    if novo_estado is None:
        print(f"UID {uid} não encontrado.")
    else:
        print(f"UID {uid} agora está {'ATIVO' if novo_estado else 'BLOQUEADO'}.")


def consultar_logs_cli():
    print("\n--- Últimos 20 acessos ---")
    logs = database.listar_logs(20)
    if not logs:
        print("Nenhum log registrado.")
        return

    print(f"{'DATA/HORA':<20} {'NOME':<25} {'UID':<24} STATUS")
    print("-" * 80)
    for log in logs:
        print(f"{formatar_data(log['data_hora']):<20} "
              f"{(log['usuario_nome'] or '-')[:25]:<25} {log['uid']:<24} {log['status']}")


# ---------- menu ----------

def exibir_menu():
    print("\n=== Administração RFID ===")
    print("[1] Cadastrar nova tag")
    print("[2] Listar usuários cadastrados")
    print("[3] Ativar / Bloquear acesso de uma tag")
    print("[4] Consultar últimos logs de acesso")
    print("[0] Sair")


def main():
    database.inicializar_banco()
    acoes = {
        "1": cadastrar_tag,
        "2": listar_usuarios_cli,
        "3": alternar_status_cli,
        "4": consultar_logs_cli,
    }

    try:
        while True:
            exibir_menu()
            opcao = input("Escolha uma opção: ").strip()
            if opcao == "0":
                break
            acao = acoes.get(opcao)
            if acao:
                acao()
            else:
                print("Opção inválida. Tente novamente.")
    except (KeyboardInterrupt, EOFError):
        print()
    print("Saindo...")


if __name__ == "__main__":
    main()
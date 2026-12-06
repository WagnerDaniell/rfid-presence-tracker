# 📡 RFID Presence Tracker (Controle de Presença e Acesso via NFC + Bluetooth)

Sistema embarcado automatizado de controle de presença e acesso em tempo real baseado no microcontrolador **ATmega328P (Arduino Uno)**, combinando leitura de identificadores físicos (**RFID/NFC**), transmissão sem fio via **Bluetooth Serial (`JDY31_ROBO`)**, arquitetura de firmware modular não bloqueante (**FSM**), manipulação direta de registradores (`DDRD`/`PORTD`), sinalização proporcional (**PWM**), telemetria analógica filtrada (**ADC 10-bit**), interrupção externa de emergência (**`INT0`**) e persistência local em **SQLite** com painel administrativo **CLI**.

---

## 💡 Arquitetura e Funcionamento do Sistema

Em ambientes acadêmicos e corporativos, o registro manual de presença consome tempo e está sujeito a falhas ou fraudes. Este projeto implementa uma solução completa de ponta a ponta (hardware + firmware embarcado + servidor Python + SQLite + CLI):

1. **Identificação Física Individual (SPI):** Ao aproximar uma tag MIFARE (13,56 MHz) do leitor **MFRC522**, o microcontrolador captura o **UID** em formato hexadecimal (ex.: `A5 C6 F8 04`) sem bloquear o processamento.
2. **Sinalização Proporcional (PWM):** Um LED Amarelo conectado ao pino **`~D5` (`PD5`)** pulsa suavemente em modo de espera (*stand-by*) e acelera a pulsação enquanto aguarda resposta do servidor.
3. **Ponte Sem Fio (UART / Bluetooth):** O Arduino transmite o UID ao host via módulo Bluetooth **JDY-31 (`JDY31_ROBO`)** a `9600` baud (com recepção remanejada para o **Pino 4** para liberar o pino `INT0`).
4. **Validação, Debounce e Auditoria (Python + SQLite):** O servidor local consulta o banco `acesso_rfid.db`, aplica trava anti-duplicidade (*debounce* configurável de 3 segundos) e registra o log da tentativa (`PERMITIDO` ou `NEGADO`).
5. **Retorno Visual via Registradores (`DDRD` / `PORTD`):** O servidor retorna um byte de controle e o firmware aciona diretamente os bits do **Port D**:
   - 🟢 **Byte `'1'` / `'S'` → LED Verde (`PD7` / Pino 7):** Acesso permitido e presença registrada (`2000 ms`).
   - 🔴 **Byte `'0'` / `'N'` (ou *timeout* de `3000 ms`) → LED Vermelho (`PD6` / Pino 6):** Tag não cadastrada ou bloqueada (`2000 ms`).
6. **Telemetria Analógica (`A0`) & Interrupção Crítica (`INT0`):** Enquanto o canal `A0` realiza monitoramento analógico contínuo com filtro digital de média móvel de 10 amostras, um botão de emergência conectado ao **Pino 2 (`INT0`)** interrompe imediatamente qualquer estado da FSM para acionar o modo de alerta visual.

---

## 🔄 Fluxo Completo de Comunicação e Estados

```mermaid
sequenceDiagram
    autonumber
    actor Usuario as Usuário
    participant NFC as Leitor RC522 (SPI)
    participant MCU as Arduino Uno (FSM)
    participant BT as Bluetooth (JDY-31)
    participant SRV as Servidor Python (server.py)
    participant DB as SQLite (acesso_rfid.db)
    participant LEDs as Atuadores (PORTD / PWM)

    Note over MCU,LEDs: ESTADO_AGUARDANDO_TAG (LED Amarelo PWM suave + Leitura ADC A0)
    Usuario->>NFC: Aproxima o Cartão / Chaveiro
    NFC->>MCU: Captura UID via barramento SPI
    MCU->>BT: Envia UID via SoftwareSerial (Pino 3 TX, 9600 baud)
    Note over MCU,LEDs: ESTADO_AGUARDANDO_RESPOSTA (LED Amarelo PWM rápido)
    BT-->>SRV: Recebe linha na Porta COM (ex.: COM11)
    SRV->>SRV: Aplica trava de debounce (3s)
    SRV->>DB: Consulta UID na tabela usuarios
    
    alt Usuário Cadastrado e Ativo
        DB-->>SRV: Retorna dados do usuário (ativo = True)
        SRV->>DB: Grava log "PERMITIDO" com timestamp
        SRV-->>BT: Envia byte "1"
        BT->>MCU: Recebe "1" no Pino 4 (RX)
        MCU->>LEDs: Aciona PD7 (LED Verde) por 2s via PORTD
    else Tag Desconhecida, Bloqueada ou Timeout (3s)
        DB-->>SRV: Retorna None ou ativo = False
        SRV->>DB: Grava log "NEGADO" com timestamp
        SRV-->>BT: Envia byte "0"
        BT->>MCU: Recebe "0" no Pino 4 (RX)
        MCU->>LEDs: Aciona PD6 (LED Vermelho) por 2s via PORTD
    end
```

---

## 🧩 Arquitetura Modular e Papel de Cada Arquivo

### 1. Firmware Embarcado (`firmware/`)
Desenvolvido em C/C++ para o **ATmega328P** com escalonamento cooperativo via `millis()` (**zero `delay()`**):
- **`firmware/hardware.h`:** Define a pinagem física, máscaras de bits dos registradores (`BIT_LED_VERMELHO`, `BIT_LED_VERDE`), a flag compartilhada `extern volatile bool emergencia_acionada` e a interface pública dos *drivers*.
- **`firmware/hardware.cpp`:** Implementa o controle direto de `DDRD` e `PORTD`, modulação PWM no pino `~5`, aquisição ADC de 10 bits (`A0`) com buffer circular de média móvel (N = 10), comunicação SPI/Bluetooth e a Rotina de Serviço de Interrupção (**ISR**) no pino `INT0` com *debounce* de `200 ms`.
- **`firmware/firmware.ino`:** Gerencia a **Máquina de Estados Finitos (FSM)** com 5 estados (`ESTADO_AGUARDANDO_TAG`, `ESTADO_AGUARDANDO_RESPOSTA`, `ESTADO_ACESSO_PERMITIDO`, `ESTADO_ACESSO_NEGADO` e `ESTADO_EMERGENCIA`) e a telemetria serial periódica.

### 2. Servidor & Persistência (Python)
- **`server/config.py`:** Carrega parâmetros do `.env` (`BLUETOOTH_PORT`, `BLUETOOTH_BAUDRATE`, `DEBOUNCE_SECONDS`).
- **`server/bluetooth_handler.py`:** Gerencia abertura/fechamento seguro da porta `COM`, leitura sanitizada dos UIDs e envio dos sinais `'1'` e `'0'`.
- **`database.py`:** Camada de persistência em **SQLite** (`acesso_rfid.db`) com tabelas `usuarios` e `logs_acesso`, consultas parametrizadas (`?`) e bloqueio lógico sem perda de histórico.
- **`server/server.py`:** Orquestrador em tempo real que integra Bluetooth e SQLite, controla o *debounce* e encerra a conexão com segurança via `Ctrl + C`.
- **`admin_cli.py`:** Interface administrativa interativa no terminal para cadastrar tags, listar usuários, ativar/bloquear acessos e auditar os últimos 20 logs.

---

## 🔌 Mapeamento das Conexões Físicas (Pinout — Arduino Uno)

### 1. Leitor RFID MFRC522 (Barramento SPI)
> ⚠️ **Atenção:** O módulo RC522 opera estritamente em **3.3V**. Conectá-lo ao pino 5V pode danificar o componente.

| Pino no RC522 | Função | Conexão Arduino Uno |
| :--- | :--- | :---: |
| **VCC (3.3V)** | Alimentação principal *(estrita)* | **3.3V** |
| **GND** | Aterramento comum | **GND** |
| **RST** | Reset do leitor | **Pino 9** |
| **SDA (SS)** | Seleção do chip (*Slave Select*) | **Pino 10** |
| **MOSI** | Entrada de dados (*Master Out Slave In*) | **Pino 11** |
| **MISO** | Saída de dados (*Master In Slave Out*) | **Pino 12** |
| **SCK** | Clock de sincronismo SPI | **Pino 13** |

### 2. Módulo Bluetooth JDY-31 / HC-05 (UART / SoftwareSerial)
> ⚠️ **Proteção de Nível Lógico:** O pino `RXD` do módulo Bluetooth opera em **3.3V**, enquanto o `TX` do Arduino envia **5V**. Utilize um **divisor de tensão** (ex.: resistores de `2,2kΩ`) na linha `Pino 3 → RXD`. O pino `TXD` do módulo foi alocado no **Pino 4** para manter o **Pino 2 (`INT0`)** exclusivo para a interrupção externa.

| Pino no Módulo BT | Função | Conexão Arduino Uno |
| :--- | :--- | :---: |
| **VCC** | Alimentação do módulo | **5V** |
| **GND** | Aterramento comum | **GND** |
| **RXD** | Recepção do módulo ← Transmissão Arduino | **Pino 3** (TX via divisor de tensão) |
| **TXD** | Transmissão do módulo → Recepção Arduino | **Pino 4** (RX SoftwareSerial) |

### 3. LEDs, Sensor Analógico e Interrupção Externa

| Componente | Registrador / Periférico | Função | Conexão Arduino Uno |
| :--- | :--- | :--- | :---: |
| 🚨 **Botão de Emergência** | `PD2` / `INT0` (`INPUT_PULLUP`) | Dispara/normaliza `ESTADO_EMERGENCIA` via ISR (`FALLING`) | **Pino 2** + **GND** |
| 🟡 **LED Amarelo** | `PD5` / `OC0B` (Timer0 PWM) | Pulso suave (*stand-by*) e rápido (aguardando servidor) | **Pino ~5** (c/ resistor) |
| 🔴 **LED Vermelho** | `PD6` (`DDRD` / `PORTD`) | Acesso Negado (`'0'`) ou alerta piscante de emergência | **Pino 6** (c/ resistor) |
| 🟢 **LED Verde** | `PD7` (`DDRD` / `PORTD`) | Acesso Permitido (`'1'`) | **Pino 7** (c/ resistor) |
| 📈 **Divisor Resistivo** | `PC0` / `ADC0` (10-bit) | Sensor analógico filtrado por média móvel (10 amostras) | **Pino A0** |

---

## 📁 Estrutura do Repositório

```text
rfid-presence-tracker/
├── assets/
│   └── circuit_image.png        # Diagrama ilustrativo da montagem física
├── firmware/
│   ├── firmware.ino             # Máquina de Estados Finitos (FSM) não bloqueante
│   ├── hardware.h               # Mapeamento de pinos, máscaras de registradores e protótipos
│   └── hardware.cpp             # Drivers de registradores (PORTD), PWM, ADC, ISR e SPI/BT
├── server/
│   ├── bluetooth_handler.py     # Comunicação serial Bluetooth (pyserial)
│   ├── config.py                # Carregamento de variáveis de ambiente (.env)
│   └── server.py                # Orquestrador principal de validação em tempo real
├── admin_cli.py                 # Interface CLI para gestão de usuários e auditoria de logs
├── database.py                  # Camada de persistência SQLite (acesso_rfid.db)
├── requirements.txt             # Dependências Python do projeto
├── .gitignore                   # Ignora venv, .env e arquivos locais .db
└── README.md                    # Documentação técnica do projeto
```

---

## 🚀 Instalação e Execução

### 1. Pré-requisitos
- **Hardware:** Arduino Uno montado conforme a pinagem acima com os arquivos da pasta `firmware/` (`firmware.ino`, `hardware.h` e `hardware.cpp`) compilados e carregados via Arduino IDE.
- **Bluetooth:** Módulo `JDY31_ROBO` (ou `HC-05`) pareado no sistema operacional (PIN padrão `1234` ou `0000`) e porta serial de saída identificada (ex.: `COM11`).
- **Software:** Python 3.10 ou superior.

### 2. Configurar o Ambiente Virtual e Dependências
Na raiz do repositório (`rfid-presence-tracker/`):

```bash
python -m venv venv
# No Windows (CMD):
venv\Scripts\activate
# No Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

Crie um arquivo `.env` na raiz (ou ajuste `server/config.py`) definindo a porta Bluetooth correspondente ao seu computador:

```env
BLUETOOTH_PORT=COM11
BLUETOOTH_BAUDRATE=9600
DEBOUNCE_SECONDS=3.0
```

### 3. Cadastrar Tags no Painel Administrativo (`admin_cli.py`)
Antes de iniciar a validação em tempo real, abra o menu administrativo para registrar os usuários autorizados no SQLite:

```bash
python admin_cli.py
```

Opções disponíveis no terminal:
- `[1]` Cadastrar nova tag (ex.: UID `A5 C6 F8 04`, Nome e Cargo/Matrícula)
- `[2]` Listar usuários cadastrados e seus status (`ATIVO` / `BLOQUEADO`)
- `[3]` Ativar ou bloquear o acesso de uma tag por UID ou ID
- `[4]` Consultar os últimos 20 logs de acesso registrados
- `[0]` Sair

### 4. Iniciar o Servidor de Controle de Acesso (`server.py`)
> 💡 **Nota:** Certifique-se de fechar o Monitor Serial da Arduino IDE antes de iniciar o script Python para não disputar portas seriais.

```bash
python server/server.py
```

Aproxime uma tag RFID do leitor MFRC522 para acompanhar a validação no terminal e o acionamento dos LEDs na bancada (ou pressione o botão de emergência no Pino 2 para testar a interrupção `INT0`). Pressione `Ctrl + C` para encerrar o servidor com segurança.

---

## 📄 Licença
Distribuído sob a licença MIT. Livre para uso acadêmico e desenvolvimento de projetos de Sistemas Embarcados e Internet das Coisas (IoT).
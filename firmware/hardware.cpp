#include "hardware.h"
#include <SPI.h>
#include <MFRC522.h>
#include <SoftwareSerial.h>

static SoftwareSerial bluetooth(BT_RX_PIN, BT_TX_PIN);
static MFRC522 mfrc522(SS_PIN, RST_PIN);

// Flag alterada dentro da interrupção externa (obrigatório volatile)
volatile bool emergencia_acionada = false;

// Buffer circular para filtro de média móvel de 10 amostras (ADC 10 bits)
static const int NUM_AMOSTRAS = 10;
static int buffer_adc[NUM_AMOSTRAS];
static int indice_adc = 0;
static long soma_adc = 0;

// Rotina de Serviço de Interrupção (ISR) para o botão de emergência (Pino 2 / INT0)
void isr_botao_emergencia() {
  static unsigned long ultimo_pulso_isr = 0;
  unsigned long agora = millis();

  // Debounce de 200 ms dentro da ISR para evitar múltiplos disparos por ruído mecânico
  if (agora - ultimo_pulso_isr > 200UL) {
    emergencia_acionada = !emergencia_acionada;
    ultimo_pulso_isr = agora;
  }
}

void hardware_init() {
  Serial.begin(9600);
  bluetooth.begin(9600);

  // Configura PD6 (Pino 6) e PD7 (Pino 7) como SAÍDA diretamente no registrador DDRD
  DDRD |= (1 << BIT_LED_VERMELHO) | (1 << BIT_LED_VERDE);
  apagar_leds_status();

  // Configura Pino ~5 como saída PWM
  pinMode(LED_AMARELO_PWM, OUTPUT);
  analogWrite(LED_AMARELO_PWM, 0);

  // Configura Pino 2 com resistor pull-up interno e vincula interrupção externa INT0
  pinMode(BOTAO_EMERGENCIA_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(BOTAO_EMERGENCIA_PIN), isr_botao_emergencia, FALLING);

  // Pré-carrega o buffer circular do filtro de média móvel com leituras iniciais de A0
  for (int i = 0; i < NUM_AMOSTRAS; i++) {
    int leitura = analogRead(SENSOR_ADC_PIN);
    buffer_adc[i] = leitura;
    soma_adc += leitura;
  }

  SPI.begin();
  mfrc522.PCD_Init();

  Serial.println(F("Sistema RFID + Bluetooth (FSM + PWM + ADC + ISR + Registradores) iniciado."));
  mfrc522.PCD_DumpVersionToSerial();
}

void set_led_verde(bool ligado) {
  if (ligado) {
    PORTD |= (1 << BIT_LED_VERDE);
  } else {
    PORTD &= ~(1 << BIT_LED_VERDE);
  }
}

void set_led_vermelho(bool ligado) {
  if (ligado) {
    PORTD |= (1 << BIT_LED_VERMELHO);
  } else {
    PORTD &= ~(1 << BIT_LED_VERMELHO);
  }
}

void apagar_leds_status() {
  PORTD &= ~((1 << BIT_LED_VERDE) | (1 << BIT_LED_VERMELHO));
}

void atualizar_atuador_pwm(bool modo_espera, bool ativo) {
  static unsigned long ultimo_passo_pwm = 0;
  static int brilho = 0;
  static int passo = 5;

  if (!ativo) {
    brilho = 0;
    passo = 5;
    analogWrite(LED_AMARELO_PWM, 0);
    return;
  }

  // Em stand-by pulsa suavemente (25 ms); aguardando servidor pulsa rápido (8 ms)
  unsigned long intervalo = modo_espera ? 25UL : 8UL;
  int brilho_maximo = modo_espera ? 160 : 255;

  unsigned long agora = millis();
  if (agora - ultimo_passo_pwm >= intervalo) {
    ultimo_passo_pwm = agora;
    brilho += passo;

    if (brilho >= brilho_maximo) {
      brilho = brilho_maximo;
      passo = -5;
    } else if (brilho <= 5) {
      brilho = 5;
      passo = 5;
    }

    analogWrite(LED_AMARELO_PWM, brilho);
  }
}

int ler_adc_filtrado() {
  int nova_amostra = analogRead(SENSOR_ADC_PIN);

  soma_adc -= buffer_adc[indice_adc];
  buffer_adc[indice_adc] = nova_amostra;
  soma_adc += nova_amostra;

  indice_adc = (indice_adc + 1) % NUM_AMOSTRAS;

  return (int)(soma_adc / NUM_AMOSTRAS);
}

float converter_adc_para_volts(int leitura_adc) {
  return (leitura_adc * 5.0f) / 1023.0f;
}

bool ler_e_enviar_uid(String &uid_saida) {
  if (!mfrc522.PICC_IsNewCardPresent() || !mfrc522.PICC_ReadCardSerial()) {
    return false;
  }

  uid_saida = "";
  for (byte i = 0; i < mfrc522.uid.size; i++) {
    if (mfrc522.uid.uidByte[i] < 0x10) {
      uid_saida += "0";
    }
    uid_saida += String(mfrc522.uid.uidByte[i], HEX);
    if (i < mfrc522.uid.size - 1) {
      uid_saida += " ";
    }
  }
  uid_saida.toUpperCase();

  Serial.print(F("UID lido: "));
  Serial.println(uid_saida);
  bluetooth.println(uid_saida);

  mfrc522.PICC_HaltA();
  mfrc522.PCD_StopCrypto1();
  return true;
}

char ler_resposta_servidor() {
  while (bluetooth.available() > 0) {
    char c = bluetooth.read();
    if (c == '1' || c == 'S' || c == '0' || c == 'N') {
      return c;
    }
  }
  return '\0';
}

void enviar_telemetria_serial(int adc_filtrado, float tensao) {
  Serial.print(F("[TELEMETRIA] ADC(10-bit): "));
  Serial.print(adc_filtrado);
  Serial.print(F(" | Tensao: "));
  Serial.print(tensao, 2);
  Serial.print(F("V | Emergencia: "));
  Serial.println(emergencia_acionada ? F("ATIVA") : F("NORMAL"));
}
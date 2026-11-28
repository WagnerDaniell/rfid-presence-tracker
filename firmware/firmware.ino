#include <SPI.h>
#include <MFRC522.h>
#include <SoftwareSerial.h>

// Pinos do Leitor RFID RC522
#define RST_PIN         9
#define SS_PIN          10

// Pinos dos LEDs de Feedback
#define LED_VERDE       7
#define LED_VERMELHO    6

// Comunicação Bluetooth HC-05 (RX no Arduino = Pino 2, TX no Arduino = Pino 3)
SoftwareSerial bluetooth(2, 3);
MFRC522 mfrc522(SS_PIN, RST_PIN);

void setup() {
  Serial.begin(9600);
  bluetooth.begin(9600);
  
  pinMode(LED_VERDE, OUTPUT);
  pinMode(LED_VERMELHO, OUTPUT);
  digitalWrite(LED_VERDE, LOW);
  digitalWrite(LED_VERMELHO, LOW);

  SPI.begin();
  mfrc522.PCD_Init();
  delay(50);

  Serial.println(F("Sistema RFID + Bluetooth iniciado."));
  mfrc522.PCD_DumpVersionToSerial();
}

void loop() {
  // 1. Verifica se recebeu resposta do servidor Python via Bluetooth
  if (bluetooth.available() > 0) {
    char resposta = bluetooth.read();

    if (resposta == '1' || resposta == 'S') {
      // Acesso autorizado / Presença registrada
      digitalWrite(LED_VERDE, HIGH);
      digitalWrite(LED_VERMELHO, LOW);
      delay(2000);
      digitalWrite(LED_VERDE, LOW);
    } 
    else if (resposta == '0' || resposta == 'N') {
      // Tag não cadastrada / Erro
      digitalWrite(LED_VERMELHO, HIGH);
      digitalWrite(LED_VERDE, LOW);
      delay(2000);
      digitalWrite(LED_VERMELHO, LOW);
    }
  }

  // 2. Aguarda aproximação de um novo cartão/tag RFID
  if (!mfrc522.PICC_IsNewCardPresent()) {
    return;
  }

  if (!mfrc522.PICC_ReadCardSerial()) {
    return;
  }

  // Monta a string do UID em hexadecimal (ex: A1 B2 C3 D4)
  String uidString = "";
  for (byte i = 0; i < mfrc522.uid.size; i++) {
    if (mfrc522.uid.uidByte[i] < 0x10) {
      uidString += "0";
    }
    uidString += String(mfrc522.uid.uidByte[i], HEX);
    if (i < mfrc522.uid.size - 1) {
      uidString += " ";
    }
  }
  uidString.toUpperCase();

  // Envia o UID tanto para o Monitor Serial (debug) quanto para o HC-05
  Serial.print(F("UID lido: "));
  Serial.println(uidString);
  bluetooth.println(uidString);

  // Pisca rápido o LED verde como feedback imediato de leitura física
  digitalWrite(LED_VERDE, HIGH);
  delay(150);
  digitalWrite(LED_VERDE, LOW);

  // Encerra comunicação com a tag atual e evita leituras duplicadas seguidas
  mfrc522.PICC_HaltA();
  mfrc522.PCD_StopCrypto1();
  delay(1000);
}
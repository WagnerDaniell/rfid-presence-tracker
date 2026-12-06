#ifndef HARDWARE_H
#define HARDWARE_H

#include <Arduino.h>

// Pinos do Leitor RFID RC522 (SPI)
#define RST_PIN              9
#define SS_PIN               10

// Atuador PWM (LED Amarelo no Pino ~5 / PD5)
#define LED_AMARELO_PWM      5

// LEDs discretos controlados diretamente via registradores DDRD / PORTD
// Pino 6 = PD6 (LED Vermelho) | Pino 7 = PD7 (LED Verde)
#define BIT_LED_VERMELHO     PD6
#define BIT_LED_VERDE        PD7

// Botão de Emergência (Interrupção Externa INT0 no Pino 2)
#define BOTAO_EMERGENCIA_PIN 2

// Sensor Analógico ADC 10 bits (Monitoramento de tensão / divisor resistivo)
#define SENSOR_ADC_PIN       A0

// Comunicação Bluetooth (RX no Arduino = Pino 4, TX no Arduino = Pino 3)
#define BT_RX_PIN            4
#define BT_TX_PIN            3

// Flag modificada dentro da ISR (obrigatório volatile)
extern volatile bool emergencia_acionada;

// Inicializa registradores dos LEDs, PWM, ADC, ISR, Serial, Bluetooth e RC522
void hardware_init();

// Controle direto via registradores PORTD (sem digitalWrite)
void set_led_verde(bool ligado);
void set_led_vermelho(bool ligado);
void apagar_leds_status();

// Controle PWM não bloqueante (millis) do atuador LED Amarelo
void atualizar_atuador_pwm(bool modo_espera, bool ativo);

// Conversor ADC 10 bits com filtro de média móvel
int ler_adc_filtrado();
float converter_adc_para_volts(int leitura_adc);

// Leitura não bloqueante do RFID e envio via Bluetooth
bool ler_e_enviar_uid(String &uid_saida);

// Verifica resposta do servidor Python ('1'/'S' ou '0'/'N')
char ler_resposta_servidor();

// Envia telemetria periódica do ADC e estado de emergência pela Serial
void enviar_telemetria_serial(int adc_filtrado, float tensao);

#endif
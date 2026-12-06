#include "hardware.h"

// Estados da Máquina de Estados Finitos (FSM)
enum EstadoSistema {
  ESTADO_AGUARDANDO_TAG,
  ESTADO_AGUARDANDO_RESPOSTA,
  ESTADO_ACESSO_PERMITIDO,
  ESTADO_ACESSO_NEGADO,
  ESTADO_EMERGENCIA
};

EstadoSistema estado_atual = ESTADO_AGUARDANDO_TAG;
unsigned long tempo_inicio_estado = 0;
unsigned long tempo_ultima_leitura = 0;
unsigned long tempo_ultima_telemetria = 0;
unsigned long tempo_pisca_emergencia = 0;
bool led_emergencia_estado = false;

const unsigned long TEMPO_EXIBICAO_RESULTADO_MS = 2000UL;
const unsigned long TIMEOUT_SERVIDOR_MS         = 3000UL;
const unsigned long COOLDOWN_LEITURA_MS         = 1000UL;
const unsigned long INTERVALO_TELEMETRIA_MS     = 2000UL;

void transicionar_para(EstadoSistema novo_estado) {
  estado_atual = novo_estado;
  tempo_inicio_estado = millis();
}

void setup() {
  hardware_init();
  transicionar_para(ESTADO_AGUARDANDO_TAG);
}

void loop() {
  unsigned long agora = millis();

  // 1. Leitura contínua do ADC (10 bits) com filtro de média móvel e telemetria serial
  int adc_filtrado = ler_adc_filtrado();
  if (agora - tempo_ultima_telemetria >= INTERVALO_TELEMETRIA_MS) {
    tempo_ultima_telemetria = agora;
    enviar_telemetria_serial(adc_filtrado, converter_adc_para_volts(adc_filtrado));
  }

  // 2. Prioridade máxima: Interrupção externa de emergência (ISR - Pino 2)
  if (emergencia_acionada && estado_atual != ESTADO_EMERGENCIA) {
    atualizar_atuador_pwm(false, false);
    set_led_verde(false);
    Serial.println(F("!!! ALERTA: INTERRUPCAO DE EMERGENCIA ACIONADA !!!"));
    transicionar_para(ESTADO_EMERGENCIA);
  }

  // 3. Máquina de Estados Finitos (FSM) não bloqueante
  switch (estado_atual) {
    case ESTADO_EMERGENCIA: {
      if (agora - tempo_pisca_emergencia >= 250UL) {
        tempo_pisca_emergencia = agora;
        led_emergencia_estado = !led_emergencia_estado;
        set_led_vermelho(led_emergencia_estado);
      }

      if (!emergencia_acionada) {
        apagar_leds_status();
        Serial.println(F("Emergencia normalizada. Retornando ao modo de espera."));
        transicionar_para(ESTADO_AGUARDANDO_TAG);
      }
      break;
    }

    case ESTADO_AGUARDANDO_TAG: {
      ler_resposta_servidor();
      apagar_leds_status();
      atualizar_atuador_pwm(true, true);

      if (agora - tempo_ultima_leitura >= COOLDOWN_LEITURA_MS) {
        String uid;
        if (ler_e_enviar_uid(uid)) {
          tempo_ultima_leitura = agora;
          transicionar_para(ESTADO_AGUARDANDO_RESPOSTA);
        }
      }
      break;
    }

    case ESTADO_AGUARDANDO_RESPOSTA: {
      atualizar_atuador_pwm(false, true);

      char resposta = ler_resposta_servidor();
      if (resposta == '1' || resposta == 'S') {
        atualizar_atuador_pwm(false, false);
        set_led_vermelho(false);
        set_led_verde(true);
        transicionar_para(ESTADO_ACESSO_PERMITIDO);
      } else if (resposta == '0' || resposta == 'N') {
        atualizar_atuador_pwm(false, false);
        set_led_verde(false);
        set_led_vermelho(true);
        transicionar_para(ESTADO_ACESSO_NEGADO);
      } else if (agora - tempo_inicio_estado >= TIMEOUT_SERVIDOR_MS) {
        atualizar_atuador_pwm(false, false);
        set_led_verde(false);
        set_led_vermelho(true);
        transicionar_para(ESTADO_ACESSO_NEGADO);
      }
      break;
    }

    case ESTADO_ACESSO_PERMITIDO:
    case ESTADO_ACESSO_NEGADO: {
      if (agora - tempo_inicio_estado >= TEMPO_EXIBICAO_RESULTADO_MS) {
        apagar_leds_status();
        transicionar_para(ESTADO_AGUARDANDO_TAG);
      }
      break;
    }
  }
}
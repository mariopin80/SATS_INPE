#include <Arduino.h>
#include <Wire.h>
#include <string.h>
#include "Obc.h"
#include "Obc_required.h"
#include "sc_timer_service.h"
#include "SatsI2CProtocol.h"

// UNO mestre: executa apenas o statechart OBC gerado pelo CREATE.
static Obc obc;
static sc_timer_service_t relogioObc;
static sc_timer_t tarefasObc[OBC_MAX_PARALLEL_TIME_EVENTS];
static sc_single_subscription_observer obsIniciar, obsLer, obsCancelar;

static uint32_t ultimoMillis;
static uint32_t ultimaConsulta;
static uint32_t ultimoErro;
static uint8_t sequencia = 0;
static uint8_t comandoPendente = 0;
static uint8_t ultimoEstadoPl = SATS_STATUS_IDLE;
static bool recebidoAntes = false;
static ObcStates ultimoEstadoExibido = Obc_last_state;

static void escreverEstado(ObcStates estado) {
  switch (estado) {
    case obc__region0_OCIOSO: Serial.print(F("OCIOSO")); break;
    case obc__region0_AguardaPronto: Serial.print(F("AguardaPronto")); break;
    case obc__region0_SolicitaDados: Serial.print(F("SolicitaDados")); break;
    case obc__region0_AguardaDados: Serial.print(F("AguardaDados")); break;
    case obc__region0_CONCLUIDO: Serial.print(F("CONCLUIDO")); break;
    case obc__region0_FalhaTimeout: Serial.print(F("FalhaTimeout")); break;
    default: Serial.print(F("inativo")); break;
  }
}

// Observa a maquina gerada; nao produz eventos nem altera transicoes.
static void mostrarMudancaEstado() {
  const ObcStates atual = obc.stateConfVector[0];
  if (atual == ultimoEstadoExibido) return;
  digitalWrite(LED_BUILTIN, atual == obc__region0_OCIOSO ? HIGH : LOW);
  Serial.print(F("OBC: estado="));
  escreverEstado(atual);
  Serial.println(F(""));
  ultimoEstadoExibido = atual;
}

static void tempoObc(void *maquina, sc_eventid evento) {
  obc_raise_time_event((Obc *)maquina, evento);
}
extern "C" void obc_set_timer(Obc *maquina, sc_eventid evento, sc_time ms, sc_boolean periodico) {
  sc_timer_set(&relogioObc, maquina, evento, ms, periodico);
}
extern "C" void obc_unset_timer(Obc *maquina, sc_eventid evento) {
  sc_timer_unset_for_machine(&relogioObc, evento, maquina);
}

static void agendarComando(uint8_t comando) {
  comandoPendente = comando;
}
static void aoIniciar(sc_object_ref) {
  agendarComando(SATS_CMD_START);
  Serial.println(F("OBC: iniciar -> I2C START"));
}
static void aoLer(sc_object_ref) {
  agendarComando(SATS_CMD_READ);
  Serial.println(F("OBC: ler -> I2C READ"));
}
static void aoCancelar(sc_object_ref) {
  agendarComando(SATS_CMD_CANCEL);
  Serial.println(F("OBC: timeout -> I2C CANCEL"));
}

static void enviarComando() {
  if (comandoPendente == 0) return;
  const uint8_t comando = comandoPendente;
  comandoPendente = 0;
  Wire.beginTransmission((uint8_t)SATS_PL_ADDRESS);
  Wire.write(comando);
  Wire.write(sequencia);
  const uint8_t resultado = Wire.endTransmission();
  if (resultado != 0) {
    Serial.print(F("I2C: envio sem confirmacao, codigo "));
    Serial.println((int)resultado);
  }
  if (Wire.getWireTimeoutFlag()) Wire.clearWireTimeoutFlag();
}

static void consultarPl() {
  if (millis() - ultimaConsulta < SATS_POLL_INTERVAL_MS) return;
  ultimaConsulta = millis();
  if (comandoPendente != 0) return;
  if (!obc_is_state_active(&obc, obc__region0_AguardaPronto) &&
      !obc_is_state_active(&obc, obc__region0_AguardaDados)) return;

  uint8_t resposta[SATS_RESPONSE_BYTES];
  const uint8_t quantidade = Wire.requestFrom((uint8_t)SATS_PL_ADDRESS,
                                               (uint8_t)SATS_RESPONSE_BYTES);
  if (quantidade != SATS_RESPONSE_BYTES) {
    while (Wire.available()) Wire.read();
    if (millis() - ultimoErro >= 1000UL) {
      ultimoErro = millis();
      Serial.println(F("I2C: sem resposta completa da PL"));
    }
    if (Wire.getWireTimeoutFlag()) Wire.clearWireTimeoutFlag();
    return;
  }
  for (uint8_t i = 0; i < SATS_RESPONSE_BYTES; ++i) resposta[i] = (uint8_t)Wire.read();
  if (resposta[0] != sequencia) return;

  ultimoEstadoPl = resposta[1];
  if (resposta[1] == SATS_STATUS_READY &&
      obc_is_state_active(&obc, obc__region0_AguardaPronto)) {
    Serial.println(F("I2C READY -> OBC: pronto"));
    obcIface_raise_pronto(&obc);
  } else if (resposta[1] == SATS_STATUS_DATA &&
             obc_is_state_active(&obc, obc__region0_AguardaDados)) {
    const uint32_t bits = (uint32_t)resposta[2] | ((uint32_t)resposta[3] << 8) |
                          ((uint32_t)resposta[4] << 16) | ((uint32_t)resposta[5] << 24);
    int32_t valor;
    memcpy(&valor, &bits, sizeof(valor));
    Serial.print(F("I2C DATA -> OBC: dados="));
    Serial.println((long)valor);
    obcIface_raise_dados(&obc, valor);
  }
}

static void mostrarEstado() {
  Serial.print(F("OBC="));
  escreverEstado(obc.stateConfVector[0]);
  Serial.print(F("; dadoOBC="));
  Serial.print((long)obcIface_get_dadoOBC(&obc));
  Serial.print(F("; recebido="));
  Serial.println(obcIface_get_recebido(&obc) ? F("true") : F("false"));
  Serial.print(F("PL ultimo estado I2C="));
  Serial.print((int)ultimoEstadoPl);
  Serial.print(F("; comando pendente="));
  Serial.println((int)comandoPendente);
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  Wire.begin(); // Sem endereco: OBC e mestre.
  Wire.setWireTimeout(25000UL, true); // 25 ms para evitar travamento do barramento.
  sc_timer_service_init(&relogioObc, tarefasObc, OBC_MAX_PARALLEL_TIME_EVENTS, tempoObc);
  obc_init(&obc);
  sc_single_subscription_observer_init(&obsIniciar, NULL, aoIniciar);
  sc_single_subscription_observer_subscribe(&obsIniciar, obcIface_get_iniciar(&obc));
  sc_single_subscription_observer_init(&obsLer, NULL, aoLer);
  sc_single_subscription_observer_subscribe(&obsLer, obcIface_get_ler(&obc));
  sc_single_subscription_observer_init(&obsCancelar, NULL, aoCancelar);
  sc_single_subscription_observer_subscribe(&obsCancelar, obcIface_get_cancelar(&obc));
  obc_enter(&obc);
  mostrarMudancaEstado();
  ultimoMillis = millis();
  Serial.println(F("SATS OBC I2C: n=iniciar; s=estado"));
}

void loop() {
  const uint32_t agora = millis();
  uint32_t transcorrido = agora - ultimoMillis;
  ultimoMillis = agora;
  while (transcorrido > 0) {
    sc_timer_service_proceed(&relogioObc, 1);
    mostrarMudancaEstado();
    --transcorrido;
  }

  enviarComando();
  consultarPl();
  mostrarMudancaEstado();

  if (obcIface_get_recebido(&obc) && !recebidoAntes) {
    Serial.print(F("RESULTADO OBC: "));
    Serial.println((long)obcIface_get_dadoOBC(&obc));
  }
  recebidoAntes = obcIface_get_recebido(&obc);

  while (Serial.available()) {
    const char comando = (char)Serial.read();
    if (comando == 's') {
      mostrarEstado();
    } else if (comando == 'n') {
      if (!obc_is_state_active(&obc, obc__region0_OCIOSO)) {
        Serial.println(F("Aguarde o OBC voltar a OCIOSO."));
        continue;
      }
      sequencia = (sequencia == 255) ? 1 : (uint8_t)(sequencia + 1);
      recebidoAntes = false;
      obcIface_raise_comecar(&obc);
    }
  }
  mostrarMudancaEstado();
}

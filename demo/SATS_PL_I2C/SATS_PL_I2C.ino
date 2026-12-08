#include <Arduino.h>
#include <Wire.h>
#include "Pl.h"
#include "Pl_required.h"
#include "sc_timer_service.h"
#include "SatsI2CProtocol.h"

// UNO periferico I2C: executa apenas o statechart PL gerado pelo CREATE.
static Pl pl;
static sc_timer_service_t relogioPl;
static sc_timer_t tarefasPl[PL_MAX_PARALLEL_TIME_EVENTS];
static sc_single_subscription_observer obsPronto;
static sc_single_subscription_observer_sc_integer obsDados;
static uint32_t ultimoMillis;
static uint8_t sequenciaAtual = 0;
static uint8_t estadoAtual = SATS_STATUS_IDLE;
static PlStates ultimoEstadoExibido = Pl_last_state;

static void escreverEstado(PlStates estado) {
  switch (estado) {
    case pl__region0_PRONTA: Serial.print(F("PRONTA")); break;
    case pl__region0_ADQUIRINDO: Serial.print(F("ADQUIRINDO")); break;
    case pl__region0_DadosProntos: Serial.print(F("DadosProntos")); break;
    case pl__region0_AguardaLeitura: Serial.print(F("AguardaLeitura")); break;
    case pl__region0_EnviaDados: Serial.print(F("EnviaDados")); break;
    default: Serial.print(F("inativo")); break;
  }
}

// Observa a maquina gerada; nao produz eventos nem altera transicoes.
static void mostrarMudancaEstado() {
  const PlStates atual = pl.stateConfVector[0];
  if (atual == ultimoEstadoExibido) return;
  digitalWrite(LED_BUILTIN, atual == pl__region0_PRONTA ? HIGH : LOW);
  Serial.print(F("PL: estado="));
  escreverEstado(atual);
  Serial.println(F(""));
  ultimoEstadoExibido = atual;
}

// A Wire chama estas funcoes em contexto de interrupcao no UNO AVR.
// Apenas dois bytes por comando; processamento do statechart fica no loop().
#define FILA_TAMANHO 4
static volatile uint8_t filaComando[FILA_TAMANHO];
static volatile uint8_t filaSequencia[FILA_TAMANHO];
static volatile uint8_t inicioFila = 0;
static volatile uint8_t fimFila = 0;
static volatile uint8_t resposta[SATS_RESPONSE_BYTES] = {0, SATS_STATUS_IDLE, 0, 0, 0, 0};

static void atualizarResposta(uint8_t seq, uint8_t estado, int32_t valor) {
  const uint32_t bits = (uint32_t)valor;
  const uint8_t nova[SATS_RESPONSE_BYTES] = {
      seq, estado, (uint8_t)bits, (uint8_t)(bits >> 8),
      (uint8_t)(bits >> 16), (uint8_t)(bits >> 24)};
  noInterrupts();
  for (uint8_t i = 0; i < SATS_RESPONSE_BYTES; ++i) resposta[i] = nova[i];
  interrupts();
  estadoAtual = estado;
}

static void receberI2C(int quantidade) {
  if (quantidade != 2) {
    while (Wire.available()) Wire.read();
    return;
  }
  const uint8_t comando = (uint8_t)Wire.read();
  const uint8_t seq = (uint8_t)Wire.read();
  if (comando < SATS_CMD_START || comando > SATS_CMD_CANCEL || seq == 0) return;
  const uint8_t proximo = (uint8_t)((inicioFila + 1) % FILA_TAMANHO);
  if (proximo != fimFila) {
    filaComando[inicioFila] = comando;
    filaSequencia[inicioFila] = seq;
    inicioFila = proximo;
  }
}

static void responderI2C() {
  uint8_t copia[SATS_RESPONSE_BYTES];
  for (uint8_t i = 0; i < SATS_RESPONSE_BYTES; ++i) copia[i] = resposta[i];
  Wire.write(copia, SATS_RESPONSE_BYTES);
}

static void tempoPl(void *maquina, sc_eventid evento) {
  pl_raise_time_event((Pl *)maquina, evento);
}
extern "C" void pl_set_timer(Pl *maquina, sc_eventid evento, sc_time ms, sc_boolean periodico) {
  sc_timer_set(&relogioPl, maquina, evento, ms, periodico);
}
extern "C" void pl_unset_timer(Pl *maquina, sc_eventid evento) {
  sc_timer_unset_for_machine(&relogioPl, evento, maquina);
}
static void aoPronto(sc_object_ref) {
  atualizarResposta(sequenciaAtual, SATS_STATUS_READY, 0);
  Serial.println(F("PL: pronto -> I2C READY"));
}
static void aoDados(sc_object_ref, sc_integer valor) {
  atualizarResposta(sequenciaAtual, SATS_STATUS_DATA, valor);
  Serial.print(F("PL: dados -> I2C DATA="));
  Serial.println((long)valor);
}

static void processarComando(uint8_t comando, uint8_t seq) {
  if (comando == SATS_CMD_START) {
    if (seq == sequenciaAtual) return; // Mensagem duplicada nao e novo evento.
    Serial.println(F("I2C START -> PL: iniciar"));
    plIface_raise_iniciar(&pl);
    if (pl_is_state_active(&pl, pl__region0_ADQUIRINDO)) {
      sequenciaAtual = seq;
      atualizarResposta(seq, SATS_STATUS_BUSY, 0);
    }
  } else if (seq == sequenciaAtual && comando == SATS_CMD_READ) {
    Serial.println(F("I2C READ -> PL: ler"));
    plIface_raise_ler(&pl);
  } else if (seq == sequenciaAtual && comando == SATS_CMD_CANCEL) {
    Serial.println(F("I2C CANCEL -> PL: cancelar"));
    plIface_raise_cancelar(&pl);
    if (pl_is_state_active(&pl, pl__region0_PRONTA)) {
      atualizarResposta(seq, SATS_STATUS_IDLE, 0);
    }
  }
}

static void processarFila() {
  while (fimFila != inicioFila) {
    const uint8_t indice = fimFila;
    const uint8_t comando = filaComando[indice];
    const uint8_t seq = filaSequencia[indice];
    fimFila = (uint8_t)((indice + 1) % FILA_TAMANHO);
    processarComando(comando, seq);
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  sc_timer_service_init(&relogioPl, tarefasPl, PL_MAX_PARALLEL_TIME_EVENTS, tempoPl);
  pl_init(&pl);
  sc_single_subscription_observer_init(&obsPronto, NULL, aoPronto);
  sc_single_subscription_observer_subscribe(&obsPronto, plIface_get_pronto(&pl));
  sc_single_subscription_observer_sc_integer_init(&obsDados, NULL, aoDados);
  sc_single_subscription_observer_sc_integer_subscribe(&obsDados, plIface_get_dados(&pl));
  pl_enter(&pl);
  mostrarMudancaEstado();
  Wire.begin((uint8_t)SATS_PL_ADDRESS);
  Wire.onReceive(receberI2C);
  Wire.onRequest(responderI2C);
  ultimoMillis = millis();
  Serial.print(F("SATS PL I2C: endereco 0x"));
  Serial.print(SATS_PL_ADDRESS, HEX);
  Serial.println(F("; s=estado"));
}

void loop() {
  const uint32_t agora = millis();
  uint32_t transcorrido = agora - ultimoMillis;
  ultimoMillis = agora;
  while (transcorrido > 0) {
    sc_timer_service_proceed(&relogioPl, 1);
    mostrarMudancaEstado();
    --transcorrido;
  }
  processarFila();
  mostrarMudancaEstado();

  while (Serial.available()) {
    const char comando = (char)Serial.read();
    if (comando == 's') {
      Serial.print(F("PL="));
      escreverEstado(pl.stateConfVector[0]);
      Serial.print(F("; dadoPL="));
      Serial.print((long)plIface_get_dadoPL(&pl));
      Serial.print(F("; estado I2C="));
      Serial.println((int)estadoAtual);
    }
  }
  mostrarMudancaEstado();
}

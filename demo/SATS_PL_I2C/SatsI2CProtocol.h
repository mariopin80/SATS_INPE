#ifndef SATS_I2C_PROTOCOL_H
#define SATS_I2C_PROTOCOL_H

#include <stdint.h>

// Protocolo da demonstracao, comum aos dois sketches.
// Endereco I2C de 7 bits da PL (escolhido para este prototipo).
#define SATS_PL_ADDRESS 0x13
#define SATS_POLL_INTERVAL_MS 25UL
#define SATS_RESPONSE_BYTES 6

// Escrita do mestre para a PL: [comando, sequencia].
#define SATS_CMD_START  1
#define SATS_CMD_READ   2
#define SATS_CMD_CANCEL 3

// Leitura do mestre: [sequencia, estado, dado0, dado1, dado2, dado3].
// O dado e um inteiro de 32 bits com byte menos significativo primeiro.
#define SATS_STATUS_IDLE  0
#define SATS_STATUS_BUSY  1
#define SATS_STATUS_READY 2
#define SATS_STATUS_DATA  3

#endif

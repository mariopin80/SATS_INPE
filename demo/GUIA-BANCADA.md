# Bancada SATS com dois Arduino UNO R3

1. Use um cabo USB de dados por placa. Identifique a porta COM de cada Arduino antes de começar.
2. Com as placas desenergizadas, ligue SDA a SDA (A4), SCL a SCL (A5) e GND a GND. Cada placa recebe alimentação pelo seu USB. O OBC é o controlador I²C e a carga útil responde em `0x13` (endereço de 7 bits).
3. Em **Demonstrador SATS → Arquivos**, localize os dois sketches e abra a localização de cada um. Na Arduino IDE, com o core **Arduino AVR Boards** instalado, compile e grave `SATS_OBC_I2C` e `SATS_PL_I2C` em suas respectivas placas. A FQBN do UNO R3 é `arduino:avr:uno`. A biblioteca `Wire` vem com esse core. Os arquivos C e H necessários à máquina de estados acompanham cada sketch.
4. Crie uma execução HIL com fonte **Portas seriais**. Em **Bancada**, selecione as duas COM, use 115200 baud e conecte. Feche outros monitores que usem essas portas.
5. No OBC, envie `n` para iniciar e `s` para consultar. Na carga útil, envie `s` para consultar. O LED do pino 13 fica ligado quando o OBC está em OCIOSO ou a PL em PRONTA. Salve o log combinado no ensaio.

O endereço I²C `0x13` é distinto do dado de demonstração, **42 em decimal**. Os arquivos de estados gerados pelo CREATE foram mantidos. Os sketches de integração incluem a configuração de transporte e o monitoramento. Algumas capturas históricas da Nota 2 podem mostrar o endereço antigo `0x42`.

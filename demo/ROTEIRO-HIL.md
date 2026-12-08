# Ensaio HIL do demonstrador SATS

## Fluxo nominal

1. Registre a revisão do modelo e das duas placas na execução HIL.
2. Conecte os dois monitores da bancada. Aguarde a inicialização e confirme OCIOSO no OBC e PRONTA na PL.
3. Envie `n` no OBC. Observe a passagem por AguardaPronto e ADQUIRINDO.
4. Após cerca de 5 segundos, verifique o resultado 42 no OBC e o retorno aos estados OCIOSO e PRONTA.
5. Envie `s` em cada painel e salve o log combinado. Repita o ensaio e compare os resultados.

## Timeout enquanto aguarda pronto

Faça ensaio separado. Desenergize para retirar a carga útil do barramento, reconecte apenas o OBC e envie `n`. Verifique a ida a FalhaTimeout após cerca de 10 s e o retorno a OCIOSO. Salve o log na execução correspondente. A cobertura de timeout em AguardaDados fica fora deste roteiro.

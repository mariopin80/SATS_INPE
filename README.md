# SATS Testbed v0.1.0

Aplicação acadêmica da disciplina SQG-214 para organizar projetos SATS, acompanhar duas portas seriais e compilar ou gravar os firmwares da bancada. O demonstrador usa um computador de bordo (OBC) e uma carga útil (PL) em dois Arduino Uno R3.

## Abrir no Windows

1. Extraia o ZIP e abra **SATS_Testbed.exe**. O aplicativo abre uma janela local no Edge ou Chrome, ou uma aba no navegador padrão. Os modelos, a interface e o monitoramento funcionam localmente.
2. Selecione **Abrir demonstrador**. Em **Bancada**, clique em **Conectar simulação**. Digite `n` no painel OBC e pressione Enter. Após cerca de 5 s, o exemplo apresenta **RESULTADO OBC: 42**. Digite `s` para consultar o estado.
3. Clique em **Salvar log combinado**. O TXT fica na execução ativa e pode ser baixado pelo aviso ou por **Ensaios → Logs**. Use **Encerrar** para fechar a aplicação.

O executável é portátil e não tem assinatura digital. Para compilar ou gravar, instale **Arduino AVR Boards** no Gerenciador de Placas da Arduino IDE 2. A tela **Firmware** detecta o Arduino CLI nas instalações comuns da IDE 2, junto ao executável ou no PATH. Use **Configurar Arduino CLI** para indicar o caminho completo de uma instalação em outra pasta. A documentação oficial lista as [opções de instalação do Arduino CLI](https://docs.arduino.cc/arduino-cli/installation/). A compilação e a gravação requerem os cores e dependências da placa escolhida.

## Trabalhar em um projeto

| Área | Operações |
| --- | --- |
| Arquivos | Importar XML do UPPAAL, modelos do CREATE, fontes C/C++ em arquivos ou ZIP, sketches, bibliotecas, guias, roteiros e logs. Cada importação recebe uma pasta e um SHA-256. Modelos, código, sketches e bibliotecas recebem revisão. |
| Ensaios | Criar execuções MIL, SIL ou HIL, definir o caso e indicar as revisões de modelo e firmware, quando conhecidas. Vincular logs e arquivar os roteiros. |
| Bancada | Conectar duas portas simultâneas, alterar os nomes da bancada e dos painéis, configurar 20 baud rates da IDE 2, consultar a captura e exportar TXT. Os painéis têm controles separados. |
| Firmware | Compilar um sketch para uma FQBN com as bibliotecas escolhidas. Gravar os binários de uma compilação em uma porta. Consultar relatórios e binários por revisão. |

O botão **Abrir pasta** leva ao diretório do projeto. No Windows, os dados ficam em `%LOCALAPPDATA%\SATS Testbed\projetos`. Cada projeto tem um `projeto.json` e subpastas para modelos, códigos, firmware, guias e ensaios. A captura serial original é registrada como JSONL dentro da execução. Faça cópias da pasta de projetos para transportar o acervo.

### Usar as duas placas

1. Com as placas desenergizadas, ligue SDA (A4) a SDA, SCL (A5) a SCL e GND a GND. Conecte cada placa ao computador com seu próprio cabo USB de dados.
2. Em **Ensaios**, crie uma execução HIL e selecione **Portas seriais**. No demonstrador, a FQBN do Uno R3 é `arduino:avr:uno`. Compile os sketches **SATS_OBC_I2C** e **SATS_PL_I2C** e escolha a COM da placa correspondente para cada gravação.
3. Selecione a COM de cada placa nos monitores, use **115200 baud** e clique em **Conectar**. Feche outros programas que tenham aberto as mesmas portas.
4. Envie `n` ao OBC e observe os dois monitores. A carga útil responde no endereço I²C de sete bits **0x13** e o dado de exemplo é **42 em decimal**. No fluxo nominal, o OBC volta a **OCIOSO** e a carga útil a **PRONTA**.

A área **Arquivos** do demonstrador inclui o guia de montagem, o roteiro HIL, os modelos, as exportações originais do CREATE e os sketches. Os arquivos de máquinas de estados gerados pelo CREATE foram preservados. A adaptação do exemplo configura `0x13` no transporte I²C e no banner serial da carga útil.

### Monitor e registro

- Cada painel tem seleção de porta e baud rate, conexão, timestamp, modo por mensagem, comando com Enter, terminador do envio, reset, limpeza visual e exportação TXT. O modo por mensagem recebe LF, CR e CRLF, inclusive se CR e LF chegarem em leituras distintas.
- O botão **Reset** fecha e reabre somente sua porta, em 8N1 e com DTR/RTS ativos. No Uno R3, a abertura da porta pode acionar o auto-reset. O sistema espera brevemente a inicialização e registra a solicitação. Confirme o reinício pelo banner enviado pela placa.
- **Limpar** atua sobre a visualização. A captura continua e o TXT inclui o histórico, RX, TX e eventos. O TXT combinado segue a ordem de captura do aplicativo e identifica os dois painéis. A resolução de milissegundos se refere ao relógio do computador.
- A gravação usa o resultado da compilação selecionada. Se o painel da mesma placa estiver conectado, a aplicação libera essa porta e tenta reconectá-la no fim. O outro painel continua conectado. As revisões indicadas ao criar uma execução são declaradas pelo operador. As gravações feitas pelo aplicativo têm relatórios com revisão, porta, FQBN e compilação.
- A simulação é uma função da interface para demonstração. Os arquivos exportados mostram essa origem. As atividades MIL, SIL e HIL feitas em outras ferramentas entram por importação. A verificação formal acontece no UPPAAL, a geração no CREATE e a execução física nas placas. A integração do FEM e a geração direta a partir de XML ficam para versões futuras.

## Compilar o aplicativo a partir do código

Requer **Go 1.25 ou posterior**. Na raiz deste código, execute:

```powershell
go build -buildvcs=false -trimpath -ldflags="-s -w -H=windowsgui" -o SATS_Testbed.exe .
```

No Linux, use `go run -buildvcs=false . --no-browser --data-dir ./dados-teste` e abra a URL local exibida. Os arquivos HTML, CSS, JavaScript e o demonstrador são incorporados no executável via Go `embed`.

## Referências e créditos

- Identidade visual baseada na [Portaria nº 1.637/2025/SEI-INPE](https://www.gov.br/inpe/pt-br/atos-normativos/repositorio-de-arquivos/port1637v2025.pdf). A interface usa o PNG em cores da logomarca individual, obtido na [página oficial do INPE](https://www.gov.br/inpe/pt-br/central-de-conteudo/logomarcas-oficiais/logomarcas-oficiais/), em sua proporção original.
- Os fontes C das máquinas de estados e seus componentes de runtime são exportações do itemis CREATE. A Arduino CLI é uma dependência externa. Os avisos das dependências Go estão em [TERCEIROS.txt](TERCEIROS.txt).

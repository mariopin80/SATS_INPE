# SATS Testbed v0.1.3

Aplicação acadêmica da disciplina SQG-214. Organiza os artefatos e as evidências de cada projeto SATS e monitora duas portas seriais em uma janela desktop em Python e PySide6.

## Abrir no Windows

1. Extraia **toda a pasta** do ZIP para o computador. Abra `SATS_Testbed.exe` dentro dela. O pacote portátil já inclui Python, Qt e pySerial.
2. Clique em **Abrir demonstrador → Conectar simulação**. Digite `n` no OBC e pressione Enter. O fluxo nominal apresenta **RESULTADO OBC: 42** após cerca de cinco segundos. O comando `s` consulta o estado de cada painel.
3. Use **Salvar log combinado** para registrar a captura na execução ativa. Os logs podem ser abertos em **Ensaios → Ver logs**.

O executável é para Windows 10/11 x64 e não tem assinatura digital. O ZIP inclui o inicializador e os arquivos de execução que o acompanham.

## Áreas do projeto

| Área | Operações |
| --- | --- |
| **Arquivos** | Importar modelos UPPAAL e CREATE, código C/C++ gerado, sketches completos, bibliotecas, guias, roteiros e logs. Abrir os originais ou a pasta do projeto. Exportar o projeto inteiro em ZIP. Cada importação guarda seus arquivos, revisão e SHA-256. |
| **Ensaios** | Criar e editar execuções MIL, SIL ou HIL, com ID do requisito, resultados esperado e observado, veredito e revisões por componente. A tabela de roteiros mostra todas as fases do projeto e os logs podem ser consultados por execução. |
| **Bancada** | Conectar e configurar os dois monitores seriais de forma independente. Enviar comandos, escolher o terminador, reiniciar a porta, limpar a visualização e salvar logs individuais ou combinados. |

Cada vínculo de origem aponta para uma revisão do passo anterior. A ordem é UPPAAL → CREATE → código gerado → sketch Arduino. Use **Vincular origem** em **Arquivos** para registrar essa relação após uma importação. Selecionar um sketch no formulário de execução preenche as origens conhecidas. O operador pode vincular manualmente as revisões sem origem registrada.

Os projetos ficam em `%LOCALAPPDATA%\SATS Testbed\projetos`. Novos projetos usam o nome da missão na pasta. Novos artefatos versionados ficam diretamente na pasta da revisão, por exemplo `modelos/UPPAAL/v1.0/modelo.xml`. Projetos e artefatos da v0.1.0 e v0.1.1 abrem nos caminhos em que foram salvos. Feche a versão anterior antes de usar a nova.

As bandeiras abaixo de **Ambiente local** alternam entre português do Brasil e inglês. O aplicativo salva a preferência para a próxima abertura.

A barra lateral segue a ordem **Arquivos → Ensaios → Bancada**. No formulário de ensaios, os campos **Resultado esperado** e **Resultado observado** têm pelo menos três linhas visíveis.

Os ensaios usam pastas como `ensaios/HIL/001-Fluxo nominal/`. O arquivo `captura.jsonl` e os logs ficam diretamente nessa pasta. Roteiros ficam em `ensaios/HIL/roteiros/`. Nomes repetidos recebem sufixos legíveis. Ao abrir projetos anteriores, o aplicativo reorganiza as pastas dos ensaios, mantendo seus identificadores, hashes e vínculos no índice. O registro temporário da reorganização permite recuperar a estrutura anterior caso uma falha interrompa a operação.

## Usar os dois Arduino Uno R3

1. Use a Arduino IDE para gravar `SATS_OBC_I2C` no OBC e `SATS_PL_I2C` na carga útil. Os sketches do demonstrador estão em **Arquivos**. Abra a pasta completa do sketch para conservar os arquivos `.c` e `.h`. O core **Arduino AVR Boards** inclui a biblioteca `Wire`.
2. Com as placas desenergizadas, ligue SDA (A4) a SDA, SCL (A5) a SCL e GND a GND. Conecte cada placa ao computador por USB e feche os monitores da Arduino IDE.
3. Crie uma execução HIL com fonte **Portas seriais**. Na bancada, selecione as duas portas COM a **115200 baud**. Envie `n` no OBC para iniciar o ciclo.
4. No fluxo nominal, o OBC volta a **OCIOSO** e a carga útil a **PRONTA**. O endereço I²C de sete bits da carga útil é `0x13`. O dado demonstrado é `42` em decimal.

O botão **Reset** fecha e reabre somente a porta selecionada com DTR e RTS ativos. O banner do sketch confirma o reinício quando o auto-reset está disponível. **Limpar** atua na visualização e mantém os bytes da captura no ensaio. Os timestamps registram a ordem observada pelo aplicativo no computador.

A compilação e a gravação pela própria aplicação ficam para uma versão posterior. A simulação da interface é identificada no log. A bancada física usa um ensaio com **Portas seriais**.

## Executar a partir do código

Use Python 3.12 ou 3.13 com as dependências em `requirements.txt`.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m sats_testbed
```

O argumento `--data-dir caminho` abre uma pasta de trabalho alternativa. Para construir o pacote Windows x64 em Linux ou Windows, o script `packaging/build_windows.py` usa Zig 0.14.1, o ZIP oficial CPython embutível 3.13.12 x64, as três wheels de `requirements.txt` para Windows e os avisos de terceiros indicados em `packaging/AVISOS.txt`. Execute `python packaging/build_windows.py --help` para ver os argumentos.

## Identidade visual

A janela mantém a logomarca individual, o cabeçalho claro, a barra lateral azul-escura e os destaques em azul e laranja da v0.1.0. A marca segue a [Portaria nº 1.637/2025/SEI-INPE](https://www.gov.br/inpe/pt-br/atos-normativos/repositorio-de-arquivos/port1637v2025.pdf).

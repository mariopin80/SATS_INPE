# SATS Testbed v0.1.5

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

## Novidades da v0.1.5

Os títulos de Arquivos, Ensaios e Bancada passam a ter uma bolinha laranja à esquerda. Os rótulos superiores e seus traços foram removidos. O painel inferior de Arquivos mostra as ações, sem o resumo técnico. Os hashes continuam disponíveis em Verificar integridade. O ID do ensaio deixa de aparecer nos detalhes da tela e permanece nos registros e relatórios.

As ações de Ensaios ficam em uma única linha, na ordem **Editar ensaio → Repetir ensaio → Excluir ensaio → Abrir na bancada → Gerar relatório → Ver logs → Importar log**. Gerar relatório mantém o formato HTML existente. As mudanças se aplicam aos dois idiomas.

## Novidades da v0.1.4

- Novos projetos começam sem ensaios. Importe os materiais e use **Nova execução** para cadastrar seu primeiro caso de teste. A bancada precisa de uma execução antes de capturar dados. O demonstrador continua com seu exemplo.
- O menu **Projeto**, no cabeçalho, permite **Renomear projeto** e **Importar projeto (.zip)**. A importação valida estrutura, vínculos e hashes e cria uma cópia independente. A identidade dos artefatos e ensaios permanece no projeto importado. Conflitos de pasta recebem sufixos, sem substituir projetos existentes. Pacotes de versões anteriores são aceitos e reorganizados quando necessário.
- As janelas de arquivos e pastas usam os seletores nativos. Seus controles seguem o idioma do Windows. Títulos e filtros definidos pela aplicação seguem a bandeira escolhida. O aplicativo memoriza as últimas pastas de importação por tipo e as pastas de exportação.
- **Arquivos → Editar** altera o nome exibido ou restaura o nome da importação, mantendo arquivos, revisão, hash e vínculos. **Excluir arquivo** solicita confirmação e preserva arquivos vizinhos. Arquivos referenciados por ensaios ou por outros artefatos ficam protegidos contra exclusão. A janela informa os vínculos.
- **Verificar integridade** confere o artefato selecionado. **Verificar projeto** confere todos os artefatos registrados. A comparação mostra Íntegro, Alterado, Ausente ou Falha na leitura e os hashes para comparação. O hash registrado não é atualizado por essa operação.
- Em **Ensaios**, as revisões de OBC e carga útil e os resultados de V&V aparecem em tabelas. A coluna e o filtro de veredito podem ser combinados com a fase. Fase, caso e fonte continuam bloqueados na edição de uma execução existente.
- **Repetir ensaio** abre um novo cadastro com a configuração do ensaio de origem. A confirmação gera uma execução independente, com nova identificação e pasta, sem reaproveitar resultados observados, veredito ou captura. A referência à origem fica no índice.
- **Excluir ensaio** pede confirmação e remove a execução, sua captura e logs exclusivos. Se estiver ativo, a captura é encerrada antes da exclusão. Modelos, códigos e roteiros compartilhados são preservados. É possível excluir o último ensaio.
- **Gerar relatório** salva um HTML independente no idioma selecionado, com dados do ensaio, resultados, revisões, hashes e caminhos relativos das evidências. Abra-o em um navegador ou use a impressão do sistema para gerar PDF. Os hashes apresentados são as referências registradas na importação.

Exclusões usam um registro de recuperação para restaurar dados se uma falha interromper a atualização. Alterações de nome e importações tratam falhas parciais. O cabeçalho exibe **Mario Pin - SQG-214 - 2026** nos dois idiomas.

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

# Controle de Faturas

Aplicativo desktop para registrar compras de cartão, acompanhar parcelas pendentes, consultar a previsão mensal e registrar o pagamento da fatura.

## Requisitos

- Python 3.10 ou superior
- Windows, macOS ou Linux com ambiente gráfico disponível

## Instalação e execução

Na pasta do projeto, instale o aplicativo e suas dependências:

```powershell
py -m pip install -e .
```

Inicie a interface:

```powershell
py -m controle_fatura.main
```

No macOS ou Linux, use `python3` no lugar de `py`.

## Executável para Windows

Instale as dependências de empacotamento:

```powershell
py -m pip install -e ".[build]"
```

Gere o executável sem janela de console:

```powershell
py -m PyInstaller --noconfirm --clean --onefile --windowed --name ControleFatura --paths src --collect-all customtkinter --collect-all tkcalendar --collect-all babel run_app.py
```

O arquivo será criado em `dist/ControleFatura.exe`. O banco SQLite continua sendo criado por usuário em `%USERPROFILE%\.controle-fatura\controle.sqlite3`; distribua apenas o executável, não o banco local.

## Funcionalidades

- Cadastro de compras à vista ou parceladas, com categoria (inicialmente “Operacional”), titularidade, cartão, data e mês da primeira fatura.
- Edição de nome, categoria, cartão, titularidade e data de compra, preservando parcelas e pagamentos registrados.
- Distribuição dos centavos residuais entre as parcelas para que a soma corresponda exatamente ao valor total.
- Tabela de compras ordenável por coluna, com busca por nome, categoria ou cartão, filtro de titularidade, valor da próxima parcela, meses restantes e total ainda em aberto.
- Previsão de faturas por mês, considerando apenas parcelas não pagas.
- Pagamento idempotente da fatura do mês atual e exclusão de compras selecionadas.

Os valores são armazenados em centavos inteiros e cada compra com suas parcelas é gravada em uma transação. As parcelas pagas permanecem registradas para preservar o estado do histórico; a previsão e os totais em aberto deixam de incluí-las.

## Dados locais

O banco SQLite é criado em `~/.controle-fatura/controle.sqlite3`. Para usar outro arquivo, defina `CONTROLE_FATURA_DB` antes de iniciar o aplicativo. Essa opção também é útil para manter cópias de teste separadas dos dados pessoais.

Não há executor de SQL livre na interface. As operações de leitura e escrita disponíveis são implementadas nos serviços e no repositório, para que regras e persistência possam ser alteradas sem acoplar o banco à tela.

## Testes

```powershell
$env:PYTHONPATH = "src"
py -m unittest discover -s tests -v
```

## Organização

- `src/controle_fatura/domain.py`: modelos de leitura do domínio.
- `src/controle_fatura/service.py`: validação, distribuição de valores e regras de aplicação.
- `src/controle_fatura/repository.py`: esquema e operações SQLite.
- `src/controle_fatura/ui.py`: interface CustomTkinter.
- `src/controle_fatura/main.py`: composição e inicialização do aplicativo.
- `tests/`: testes do serviço e do repositório usando bancos temporários.

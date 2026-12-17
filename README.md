# gasolina: raspagem e processamento dos preços dos combustíveis disponibilizados pelo PROCON de Joinville/SC

## Introdução

O PROCON de Joinville/SC, disponibiliza, por meio do seu _site_, [o preço dos combustíveis em todos os postos de gasolina do município](https://www.joinville.sc.gov.br/publicacoes/pesquisas-de-precos-combustiveis-2024/).

Assim, o objetivo deste projeto é coletar esses dados e alimentar um banco de dados, a partir do qual é gerado um _dashboard_ e tabelas nas quais é possível fazer a filtragem por bairro.

O _back-end_ do projeto é estruturado em:

* **scraper**: faz a raspagem do site do PROCON e determina o arquivo PDF a ser baixado.
* **parser**: processa o arquivo PDF, carregando os valores dele no banco de dados.
* **api**: uma API utilizando o fastapi, com um _front-end_ simples.

O _front-end_ é implemetado no diretório `templates` dentro de `api`, usando Bootstrap, bootstrap-table e chart.js. 

## Requisitos

* Python 3.15 (é a versão usada nas imagens do scraper e da API).
* Para o *scraper*:
	* requests;
	* BeautifulSoup, com o html5lib.
* Para o parser:
	* [pymupdf](https://github.com/pymupdf/PyMuPDF/)
	* requests.
* Para a API:
	* FastAPI e SQLAlchemy.
* Para o front-end:
    * não há nenhuma dependência em específico
* TODO: ver o uso de um ORM, substituindo o uso de SQL puro.

As versões ficam fixadas em `requirements.txt` (scraper e parser) e em `api/requirements.txt` (API). Para montar o ambiente de desenvolvimento em `.venv`, com o [uv](https://docs.astral.sh/uv/):

    uv venv --python 3.15
    uv pip install -r requirements.txt -r api/requirements.txt

## Execução

* Para rodar o _scraper_ dentro de um _container_:
	* Construir o _container_ - usei o podman, mas é igual para o Docker - a partir da raiz:
		`podman build -t docker-scraper -f scraper/Dockerfile .`
	* Como o _scraper_ escreve para um diretório, é preciso executar o _container_ indicando onde gravar os dados.
		`podman run -d -v [local onde gravar os dados]:/app/data docker-scraper:latest`
        É ideal que o local seja um caminho absoluto, para evitar ambiguidades.

* Para rodar o _parser_:
	* No diretório `parser`, rodar o _script_ `run_parser.sh`, fornecendo um arquivo adequado como parâmetro.
	* O _parser_ envia a pesquisa para a API (`POST /pesquisa/importar`). Ele lê as variáveis de ambiente `GASOLINA_API_BASE` (se não estiver setada, usa `http://127.0.0.1:8000`) e `GASOLINA_API_KEY` (ver "Chave da API", abaixo). Para enviar para produção: `set -a; source gasolina.env; set +a` antes de rodar.

* Para rodar a _api_ durante o desenvolvimento:
    * No diretório `api`, rodar `fastapi dev main.py` para o modo de desenvolvedor.

* Para rodar em ambiente de desenvolvimento, com um BD separado:
    * Setar a variável de ambiente `DB_PATH` para o nome do BD a ser utilizado. Se essa variável não estiver setada, presume-se que estamos usando o BD completo. 
    
## Deploy 

Primeiramente, é preciso construir o _container_: `podman build -t gasolina-api -f api/Dockerfile .`.

Para facilitar o _deploy_, adicionei a máquina remota no `podman system connection add REMOTE ssh://[USUÁRIO]@[ENDEREÇO DA MÁQUINA]:[PORTA]/run/user/[UID]/podman/podman.sock` e, então, basta executar o comando `podman image scp gasolina-api:latest REMOTE::`. É preciso que o acesso via `ssh` a essa máquina remota esteja sendo feito por chave e não por senha (se a chave tiver senha, ela precisa estar carregada no `ssh-agent`).

Em seguida, na máquina remota, é preciso executar o comando `podman run -dt -v [LOCAL ONDE FICA O BD]:/data:Z --name gasolina-api -p 8000:8000 --replace gasolina-api` para subir o servidor. O local onde fica o BD deve ser configurado conforme o servidor.  

No servidor já deverá existir um proxy reverso, como o Apache ou o nginx, operacional. Ele irá receber as requisições na porta 80 e encaminhar para a porta 8000. 

Um mínimo exemplo de configuração do _nginx_ é:

    server {

            server_name [URL DA APLICAÇÃO];

            listen 80;
            listen [::]:80;

            location / {
                    proxy_pass http://localhost:8000;
                    include uwsgi_params;
            }

    }

sendo preciso, também, gerar um certificado (se estivermos usando o _Let's Encrypt_, por exemplo) e configurar o nginx corretamente. Não vou entrar em detalhes aqui, porque cada configuração do _nginx_ será diferente.

Para gerenciar a execução do _container_, temos duas opções:

* A forma "manual", usando o `podman run`, como visto acima. Normalmente é usável em desenvolvimento.
* Escrever um arquivo `.container`, para uso com [quadlet](https://www.redhat.com/en/blog/quadlet-podman), o equivalente ao Docker Compose no podman. Isso pode ser obtido criando-se um arquivo `gasolina.container` no diretório _home_ do usuário sob o qual a aplicação irá executar, cujo conteúdo poderá ser, minimamente:

    ```
    [Container]
    Image=localhost/gasolina-api:latest
    AutoUpdate=registry
    PublishPort=8000:8000
    Network=host
    Volume=/home/renan/gasolina/data:/data:Z
    EnvironmentFile=%h/.config/containers/systemd/gasolina.env

    [Service]
    Restart=always

    [Install]
    WantedBy=default.target
    ```

Novamente, as configurações irão variar conforme o caso de uso. Feito o _deploy_, é preciso reiniciar o _container_ (no caso de usarmos quadlet, basta reiniciar o serviço). Com o `Makefile`, `make restart-service` faz tudo: constrói, copia e reinicia; `make deploy` sozinho **não** reinicia o serviço.

### Chave da API

As rotas de escrita (`POST /pesquisa/nova`, `/distribuidora/nova`, `/posto/novo`, `/preco/novo` e `/pesquisa/importar`) exigem o _header_ `X-API-Key` com o valor da variável de ambiente `GASOLINA_API_KEY` do servidor. Sem a chave (ou com a chave errada), a API responde 401; se a variável não estiver setada no servidor, a escrita fica desativada (403). As rotas de leitura (`GET`) continuam abertas.

* No servidor, a chave fica em `~/.config/containers/systemd/gasolina.env` (permissão `600`), no formato `GASOLINA_API_KEY=...`, e é carregada pelo `EnvironmentFile=` do `gasolina.container`.
* Na máquina de desenvolvimento, uma cópia fica em `gasolina.env`, na raiz do repositório (permissão `600`), junto com `GASOLINA_API_BASE`. **Esse arquivo não é versionado** (`*.env` está no `.gitignore`).
* Para trocar a chave: gerar uma nova (`openssl rand -hex 32`), atualizar os dois arquivos e rodar `systemctl --user restart gasolina` no servidor.

### Voltando para a versão anterior

Antes de cada _deploy_, guardar a imagem que está no ar: `podman tag gasolina-api:latest gasolina-api:previous` (no servidor). Se algo der errado:

    podman tag gasolina-api:previous gasolina-api:latest && systemctl --user restart gasolina

### Logs

Os logs da aplicação estão no `podman logs systemd-gasolina` (o `journalctl --user -u gasolina` pode não mostrar nada).

### Registro de _deploys_

#### 2026-09-23: branch `revisao-desempenho-robustez`

Antes do _deploy_, a produção rodava exatamente o código da `main` (conferido por _hash_ dos arquivos da API). Verificações feitas no BD de produção (`/home/renan/gasolina/data/pesquisas.db`), todas sem problemas:

* Nenhum preço duplicado para o mesmo par (pesquisa, posto), então o novo índice único pôde ser criado;
* `PRAGMA foreign_key_check` sem órfãos e `PRAGMA integrity_check` = `ok` (agora as chaves estrangeiras são aplicadas);
* As 39 datas de pesquisa já estavam no formato `AAAAMMDD`, que passou a ser exigido;
* `BairroPosto` já aceitava nulo no BD (2 postos sem bairro).

O que foi feito:

1. No servidor: `podman tag gasolina-api:latest gasolina-api:previous` (imagem antiga: `032c02eedb88`);
2. No servidor: criada a chave da API em `~/.config/containers/systemd/gasolina.env` e adicionado o `EnvironmentFile=` ao `gasolina.container` (o original ficou em `gasolina.container.bak-20260923`);
3. Localmente: `podman build -t gasolina-api -f api/Dockerfile .` (imagem nova: `63f5ee3db603`) e `podman image scp gasolina-api:latest BLOG::`;
4. No servidor: `systemctl --user daemon-reload && systemctl --user restart gasolina`.

Depois do _deploy_:

* `/`, `/environment` (`PROD`), `/ultima_pesquisa`, `/historico/72`, `/pesquisas` e `https://gasolina.renanbirck.rocks/` respondem 200;
* `POST` sem chave ou com chave errada: 401; com a chave certa (e dados inválidos, para não gravar nada): 422;
* O BD passou para o modo WAL e ganhou os índices `uix_pesquisa_posto` e `ix_precos_posto` (criados pela própria API ao iniciar). O _backup_ diário (`dump_database.sh`, com `sqlite3 .dump`) continua funcionando com WAL.

Pendências (opcionais): remover a tabela `result` (101 linhas, sobra de alguma importação manual) do BD de produção e limpar as imagens `<none>` do servidor (`podman image prune`). O filtro de `POST` no nginx (`~/blog-docker/nginx/sites/gasolina`) continua comentado, mas agora a própria API exige a chave.

#### 2026-12-17: branch `atualizacao-python-3.15`

Antes do _deploy_, o código da API em produção era idêntico ao da `main` e ao da branch (conferido por _hash_ dos 15 arquivos da API); mudou só a imagem, do Python 3.13.2 para o 3.15.3, com as dependências reinstaladas. O `pip-audit` dos pacotes da imagem antiga apontava 16 alertas em 3 pacotes (certifi 2026.7.22, dnspython 2.8.0 e pip 24.3.1); a imagem nova não tem vulnerabilidades conhecidas.

O que foi feito:

1. No servidor: `podman tag gasolina-api:latest gasolina-api:previous` (imagem antiga: `63f5ee3db603`; a `previous` anterior, `032c02eedb88`, ficou sem _tag_);
2. Localmente: `podman build --pull=newer -t gasolina-api -f api/Dockerfile .` (imagem nova: `9da7eb723966`) e `podman save gasolina-api:latest | ssh -p 2222 renan@renanbirck.rocks podman load`, que equivale ao `podman image scp` (a conexão `BLOG` do podman não estava configurada na máquina local);
3. No servidor: `systemctl --user restart gasolina`.

Depois do _deploy_:

* O _container_ roda o Python 3.15.3 e o _log_ não mostra erros;
* `/`, `/environment` (`PROD`), `/ultima_pesquisa`, `/historico/72` e `/pesquisas` respondem 200, tanto no servidor quanto em `https://gasolina.renanbirck.rocks/`;
* `POST` sem chave ou com chave errada: 401; com a chave certa (e dados inválidos, para não gravar nada): 422.

## Coisas a fazer:

(em nenhuma ordem)
### Scraper e parser:
* Automatizar o _scraping_.
* Fazer a raspagem comunicar via API em vez de chamadas SQL diretamente no BD. Já funciona, mas ainda falta simplificar o código e fazer em _batch_ em vez de uma entrada por vez.
* Elaborar uma forma de, do zero, criar uma carga inicial de dados (talvez usando os PDFs de 2023 a 2025) e construir o BD sem precisar fornecer um binário no repositório. Parcialmente resolvido, com "dump" do BD.

### API:
* ~~Atualmente, a imagem está muito grande. Ver se eu consigo reduzir o tamanho dela.~~ Resolvido usando Alpine, e não Debian.
* Integrar os testes com o _container_.
* Configurar Actions para rodar os testes e fazer o _deploy_ automaticamente.
* Adicionar autenticação e _logging_. Parcialmente resolvido: as rotas de escrita exigem a chave da API.
* Fazer com que seja possível usar outro BD (ex. PostgreSQL) no back-end.
* Documentar os _endpoints_ da API. 

### Front-end: 
* Integração com o Google Maps ou OpenStreetMap. 
* Usar TypeScript e algum framework, como React ou vue, no front-end; ou explorar outras bibliotecas para geração de tabelas.
* Mais análises (preço médio, máximo, mínimo, etc...).

## Problemas encontrados
* A tabela fornecida pela prefeitura é inconsistente, com postos repetidos ou que mudaram de nome. Isso irá influenciar na estrutura do BD. 

## Licença

Licenciado sob a licença MIT; ver o arquivo LICENSE para mais detalhes.

# SubExtractor

Ferramenta de linha de comando para extrair faixas de legenda de arquivos de
vídeo. O container inclui Python, FFmpeg/ffprobe, `mkvextract`, pgsrip, Tesseract e
o [fork VobSub2SRT](https://github.com/ferreira-igor/VobSub2SRT).

## Executar com Docker

Na raiz do projeto, construa a imagem:

```sh
docker build -t subextractor .
```

Monte a pasta que contém os vídeos. As legendas são criadas ao lado dos vídeos,
então a pasta montada precisa permitir escrita. No Linux, execute com seu UID e
GID para preservar as permissões dos arquivos:

```sh
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$PWD/videos:/media" \
  subextractor /media
```

Para processar um único arquivo, informe o caminho dentro do container:

```sh
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$PWD/videos:/media" \
  subextractor "/media/filme.mkv" --dry-run y
```

As opções após o caminho são as mesmas da execução local; consulte a ajuda com:

```sh
docker run --rm subextractor --help
```

A imagem converte legendas VobSub (`dvd_subtitle`) para SRT usando VobSub2SRT
e legendas PGS usando pgsrip. Ela inclui os pacotes de idioma Tesseract
reconhecidos pelo projeto.

## Imagem publicada

O GitHub Actions compila imagens para AMD64 e ARM64, publica no GitHub
Container Registry e assina a imagem com Cosign. Alterações na branch `main`
que afetem a imagem publicam as tags `main`, `latest` e uma tag com o SHA;
pull requests apenas compilam. A publicação também pode ser iniciada
manualmente pela aba Actions.

Após a publicação, a imagem pode ser obtida com:

```sh
docker pull ghcr.io/ferreira-igor/subextractor:latest
```

O pacote no GHCR precisa estar público para permitir downloads sem autenticação.

## Executar com Docker Compose

Coloque os vídeos em `./videos` (ou defina `MEDIA_DIR` com outro caminho).
Inicie o agendador com:

```sh
HOST_UID="$(id -u)" HOST_GID="$(id -g)" \
  docker compose up --build -d
```

O Compose configura as opções do script por variáveis de ambiente. Os valores
padrão estão definidos no próprio `compose.yaml` e podem ser substituídos pelo
ambiente do shell ou por um arquivo `.env`:

```dotenv
TZ=America/Sao_Paulo
SCHEDULER=0 5 * * *
STARTUP_SCAN=1
LANGS=en,pt,pt-BR
INCLUDE_FORCED=0
INCLUDE_SDH=0
IGNORE_VOBSUB=0
IGNORE_COMMENTARY=1
IGNORE_SIGNS_SONGS=1
UNKNOWN_LANG=skip
OVERWRITE=0
DRY_RUN=0
LOG_LEVEL=INFO
```

Variáveis booleanas aceitam `0` (desativado) ou `1` (ativado). `STARTUP_SCAN=1`
faz uma varredura ao iniciar o container; depois, o processamento segue o
cronograma. O padrão é executar todos os dias às 5h no fuso
`America/Sao_Paulo`. O agendador não sobrepõe execuções: horários que ocorrerem
durante um processamento são ignorados. Consulte a saída com
`docker compose logs -f` e pare o serviço com `docker compose down`.

Para executar manualmente, substitua o entrypoint do serviço:

```sh
HOST_UID="$(id -u)" HOST_GID="$(id -g)" \
  docker compose run --rm --entrypoint python subextractor \
  /app/subextractor.py /media --dry-run y
```

Remova `--dry-run y` para extrair as legendas; use `--help` no lugar de
`/media --dry-run y` para consultar todas as opções.
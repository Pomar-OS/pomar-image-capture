# Captura de Imagem

A Captura de Imagem (Image Capture) do macOS para o Pomar OS: importa fotos e vídeos de câmeras, iPhone, celulares
e cartões de memória, e digitaliza documentos e fotos no scanner. Executável: `macbook-captura-imagem`.

## Arquivos

| Arquivo | O que é |
|---|---|
| `captura_imagem.py` | o app (janela, barra lateral, ícones/lista, importação, painel do scanner) |
| `captura_dados.py` | o motor, sem janelas: dispositivos, lista, EXIF, histórico, importação, comandos do scanimage, PDF |
| `instalar.sh` | instala (root; `instalar.sh [usuário]`, `--remover`) e os pacotes que faltarem |
| `macbook-captura-imagem.desktop`, `.svg` | atalho e ícone |
| `teste_captura_imagem.py` | testes sem tela com dispositivos falsos (21 casos) |

## Dispositivos (motores)

Tudo é lido por programas do Ubuntu, sem serviço próprio rodando:

- **Cartões e câmeras em modo disco**: pastas `DCIM` em `/media/<usuário>`, `/run/media/<usuário>` e `/media`.
- **Celulares Android (MTP), câmeras PTP e iPhone (AFC)**: pelo GVFS (`gvfs-backends`, `gvfs-fuse`). O que já está
  montado aparece em `/run/user/<uid>/gvfs`; o que ainda não está (`gio mount -li`) é montado com `gio mount` quando
  o usuário clica nele. Procura `DCIM` até dois níveis abaixo (armazenamento interno e cartão SD).
- **Câmeras que o GVFS não pegou**: `gphoto2` de linha de comando (`--auto-detect`, `--list-files`, `--get-file`,
  `--get-thumbnail`); um pedido por vez, porque a câmera não atende dois.
- **iPhone sem GVFS**: `libimobiledevice-utils` + `ifuse` (monta em `~/.cache/pomar/captura-imagem/iphone/<udid>`,
  desmonta ao fechar). Sem confiança no computador, a tela diz para desbloquear o iPhone e tocar em “Confiar”.
- **Scanners**: SANE (`sane-utils`; `sane-airscan` para os de rede e USB sem driver). `scanimage -L` lista, `-A` dá
  os modos, resoluções e o tamanho do vidro; a digitalização sai em PNM pela saída padrão e o app converte.

Conectar e desconectar: `QFileSystemWatcher` nas pastas de montagem e no `/dev/bus/usb` (uma pasta por barramento).
Nada é varrido em intervalos; uma mudança espera 0,9 s e procura de novo (os scanners só quando muda algo no USB).

## Importar

- “Importar para:” Imagens, Fotos, Mesa, ou Outra… (as últimas quatro pastas escolhidas ficam no menu).
- **Fotos**: copia para a pasta de importação do Fotos (`~/Imagens/Fotos/AAAA/MM`, pela data do EXIF, a mesma regra
  do `fotos.py`), põe essa pasta na biblioteca do Fotos se ele tiver pastas escolhidas, e abre o Fotos — as fotos
  aparecem em “Importações”.
- Histórico em `~/.local/share/pomar/captura-imagem/importados.json` (nome + tamanho + data do arquivo no
  dispositivo): o que já veio ganha a **marca verde** e não é copiado de novo; arquivo com o mesmo nome e tamanho já
  no destino também é pulado. Nome igual com conteúdo diferente vira `IMG_0001 (2).JPG`.
- A cópia vai para um arquivo temporário oculto e só ganha o nome final depois de conferido o tamanho.
- **Apagar após importar** começa sempre desligado (não é guardado) e pede confirmação a cada importação; só apaga o
  que foi copiado e conferido naquela vez. Fora isso o app nunca apaga nada do dispositivo (não há botão de apagar).

## Scanner

Visualizar (prévia a 75 ppp do vidro inteiro), seleção arrastando sobre a prévia (alças nos cantos, mover pelo
meio, medida em cm), Tipo (Cor / Preto e Branco / Texto — Texto usa o Lineart do scanner ou limiariza o cinza),
Resolução (as que o scanner aceita), Tamanho (Área Inteira, Seleção, A4, Carta, Ofício, A5, 10 × 15), Detectar Itens
Separados (acha as fotos soltas no vidro e grava uma por arquivo), Digitalizar para (Imagens, Documentos, Mesa,
Pré-Visualização, Outra…), Nome e Formato (JPEG, PNG, PDF com “Combinar em um único documento”, TIFF). Nomes como
no Mac: `Digitalização.jpg`, `Digitalização 1.jpg`…

## Atalhos

⌘1 / ⌘2 ícones / lista · ⌘+ / ⌘− tamanho das miniaturas (ou ⌘ + rolagem) · ⌘A selecionar tudo · ⌥⌘A desmarcar ·
Espaço visualização rápida · ⌘↩ importar · ⇧⌘↩ importar tudo · ⌘R procurar dispositivos · ⌘E ejetar ·
⌃⌘S barra lateral · ⌘W fechar.

## Testes

`python3 teste_captura_imagem.py [caminho/do/app]` — HOME falso, um cartão `EOS_DIGITAL/DCIM`, um celular “montado”
numa pasta que imita o GVFS, um iPhone que só existe na saída de um `gio` falso, e `gphoto2`, `scanimage`, `gio`,
`ifuse`, `ffmpeg` falsos que só registram a chamada. O último caso confere que nenhum programa de verdade (câmera,
webcam, scanner) foi chamado.

Na VM: um DCIM falso em `/media/teste/EOS_DIGITAL` e o backend `test` do SANE por uma pasta de configuração só do
teste (`SANE_CONFIG_DIR=/tmp/sane-teste`, com `dll.conf` = `test`), sem mudar o `/etc/sane.d`.

## Limites

- Cartão SD não montado não aparece: quem monta é o sistema (ou os Arquivos).
- Não gira nem apaga fotos individuais no dispositivo (o Mac tem esses botões; aqui ficaram de fora de propósito).
- “Ao conectar, abrir:” (abrir um app sozinho quando o dispositivo é conectado) não existe.
- O tamanho que o gphoto2 informa é em KB; o histórico usa esse valor arredondado.

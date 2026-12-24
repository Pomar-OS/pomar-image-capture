# Integrar: Captura de Imagem (a Image Capture do macOS)

Tudo está em `scripts/remote/arquivos/captura-imagem/`. Fora desta pasta nada foi alterado (o Fotos não tem API de
importação por linha de comando; a Captura de Imagem usa a mesma pasta e a mesma regra do `fotos.py` — ver README).
O nome visível vem do pacote de marca pela chave **`capturaimagem`** (proposta abaixo); sem a chave, o app usa
“Captura de Imagem”. O botão “Mostrar …” usa `marca.texto('Mostrar {no:finder}')` (fica “Mostrar nos Arquivos”
quando a marca Pomar tiver `finder=Arquivos`, gênero mp).

## 1. Instalação (75-macos.sh)

Junto dos outros apps do macOS (antes do bloco "7) Aplica agora na sessão aberta" e antes do `aplicar-marca.sh`,
que reescreve o `Name=` pelo `X-Pomar-Nome={capturaimagem}` do .desktop):

```bash
# Captura de Imagem (Image Capture): câmeras/celulares pelo GVFS e gphoto2, iPhone pelo GVFS ou ifuse, scanner pelo SANE
bash "$ARQ/captura-imagem/instalar.sh" "$DESKTOP_USER" || aviso "Captura de Imagem não instalada"
```

No bloco `--remover`:

```bash
  bash "$ARQ/captura-imagem/instalar.sh" --remover || true
```

Pacotes (o `instalar.sh` instala só os que faltam, com `--no-install-recommends`):
`gphoto2` (traz libgphoto2), `gvfs-backends` e `gvfs-fuse` (já instalados pelo 75-macos para Servidores),
`libimobiledevice-utils`, `ifuse`, `sane-utils` (scanimage; traz libsane1), `sane-airscan` (scanners eSCL/WSD sem
driver), `ffmpeg` (miniatura de vídeo; já vem com a Música/Gravador). Se preferir, acrescente-os à lista `apt_i` do
75-macos.sh.

## 2. Marca (marca/pomar/nomes, marca/apple/nomes, comum/marca.py) — não editei

```
# marca/pomar/nomes
capturaimagem=Captura de Imagem
capturaimagem.genero=f
palavras.capturaimagem=image capture;importar fotos;scanner;
# marca/apple/nomes
capturaimagem=Captura de Imagem
capturaimagem.genero=f
```

E em `comum/marca.py`, `PADRAO`: `'capturaimagem': 'Captura de Imagem', 'capturaimagem.genero': 'f',
'palavras.capturaimagem': 'image capture;importar fotos;scanner;'` (o `teste_marca.py` confere PADRAO = pomar/nomes).
Inglês para a página: “Image Capture”.

## 3. Colheita / Apps (macos/launchpad.py) — não editei

Como no Mac, fica na pasta **Utilitários** e não vai para a Dock. Em `MAPA`:
`'macbook-captura-imagem.desktop': UTILITARIOS,` (junto de `'macbook-gravador.desktop': UTILITARIOS`).

## 4. Testes (85-testes.sh)

```bash
teste_app "Captura de Imagem"    captura-imagem/teste_captura_imagem.py /usr/local/bin/macbook-captura-imagem
```

O teste roda offscreen com HOME falso e dispositivos falsos (cartão `EOS_DIGITAL/DCIM`, celular numa pasta que imita
o GVFS, iPhone só na saída do `gio` falso) e troca `gphoto2`, `gio`, `scanimage`, `idevice_id`, `ifuse`,
`idevicepair`, `ideviceinfo`, `fusermount`, `umount`, `udisksctl`, `ffmpeg`, `ffprobe`, `macbook-fotos`,
`macbook-previa` e `arquivos` por programas que só registram a chamada; falha se algum programa de verdade for
chamado. 21 casos, ~15 s.

Checagens:

```bash
chk "Captura de Imagem: gphoto2"     "command -v gphoto2"
chk "Captura de Imagem: scanimage"   "command -v scanimage"
chk "Captura de Imagem: GVFS (MTP)"  "[ -x /usr/libexec/gvfsd-mtp ]"
chk "Captura de Imagem: ifuse"       "command -v ifuse"
```

Capturas (DCIM de exemplo numa pasta que não é do usuário; scanner virtual do SANE só para o app):

```bash
  app 51-captura-imagem          env POMAR_CAPTURA_MIDIA=/tmp/demo-midia POMAR_CAPTURA_DADOS=/tmp/demo-captura macbook-captura-imagem
  app 51b-captura-imagem-scanner env SANE_CONFIG_DIR=/tmp/sane-teste POMAR_CAPTURA_MIDIA=/tmp/vazio macbook-captura-imagem
```

(preparar antes: `/tmp/demo-midia/EOS_DIGITAL/DCIM/100CANON/` com algumas fotos e
`mkdir -p /tmp/sane-teste && echo test > /tmp/sane-teste/dll.conf`; apagar depois.)

## 5. docs/DECISOES.md

| Data | Decisão | Motivo |
|---|---|---|
| 2026-12-24 | Captura de Imagem própria (`macbook-captura-imagem`, PyQt5) no lugar de Shotwell/gThumb/Simple Scan | A Image Capture do Mac num só app: dispositivos e scanners na barra lateral, ícones/lista com marca verde do que já veio, “Importar para:” e painel do scanner com prévia e seleção. Nenhum app do Linux junta câmera e scanner com esse visual |
| 2026-12-24 | Celulares (MTP), câmeras (PTP) e iPhone (AFC) pelo GVFS; montados com `gio mount` só quando escolhidos | O GVFS já vem no Pomar (Servidores) e é o único caminho que serve aos três sem serviço novo; o app lê a pasta FUSE como se fosse um cartão |
| 2026-12-24 | `gphoto2` de linha de comando para as câmeras que o GVFS não pegou; `ifuse` para o iPhone sem GVFS | Leves e no Ubuntu 24.04; um pedido por vez à câmera (ela não atende dois) |
| 2026-12-24 | Scanner pelo `scanimage` (sane-utils) em PNM pela saída padrão; o app grava JPEG/PNG/TIFF/PDF (QPdfWriter) | Funciona com qualquer backend do SANE e versão do scanimage; PDF no tamanho real pela resolução; `sane-airscan` cobre as multifuncionais de rede sem driver |
| 2026-12-24 | Conectar/desconectar por `QFileSystemWatcher` nas montagens e no `/dev/bus/usb`, sem varredura periódica | Custo zero parado; o `scanimage -L` (lento) só roda quando muda algo no USB |
| 2026-12-24 | Histórico de importados por nome + tamanho + data do arquivo no dispositivo (`~/.local/share/pomar/captura-imagem/importados.json`) | É o que dá para saber sem ler o arquivo inteiro (MTP e câmera são lentos); sem hash |
| 2026-12-24 | “Apagar após importar” sempre começa desligado, pede confirmação a cada vez e só apaga o que foi copiado e conferido; sem botão de apagar ou girar no dispositivo | Proteger as fotos do usuário: o original só sai do celular/câmera depois da cópia conferida |
| 2026-12-24 | Importar para o Fotos = copiar para `~/Imagens/Fotos/AAAA/MM` (regra do `fotos.py`) e abrir o Fotos | O Fotos não expõe importação por linha de comando; a pasta é a mesma da importação dele, e as fotos caem em “Importações” |
| 2026-12-24 | Fundos, textos, caixas e divisor pintados à mão; menus de escolha no Fusion | O Kvantum (MacTahoe) ignora fundos e cores de folha de estilo (a barra ficava transparente sobre o papel de parede) |

## 6. scripts/publicar/apps.py

```python
    dict(repo='pomar-image-capture', nome='Captura de Imagem', en='Image Capture', pagina='captura-de-imagem',
         papel='Captura de Imagem', papel_en='Image Capture',
         fontes=['captura-imagem'], bin='macbook-captura-imagem',
         imagens=['captura-de-imagem', 'captura-de-imagem-scanner'],
         resumo='Importe fotos e vídeos de câmeras, iPhone, celulares e cartões, e digitalize no scanner.',
         resumo_en='Import photos and videos from cameras, iPhone, phones and memory cards, and scan documents.',
         itens=['Câmeras, iPhone, celulares Android e cartões aparecem sozinhos na barra lateral ao conectar',
                'Fotos e vídeos em ícones (com o controle de tamanho) ou em lista: nome, data, tamanho e dimensões',
                '“Importar para:” Imagens, Fotos, Mesa ou outra pasta; Importar e Importar Tudo, com progresso',
                'Marca verde no que já foi importado; o que já veio não é copiado de novo',
                '“Apagar após importar” começa desligado e sempre pede confirmação',
                'Scanner: prévia, seleção da área, Cor / Preto e Branco / Texto, resolução e Detectar Itens Separados',
                'Digitaliza em JPEG, PNG, TIFF ou PDF (várias páginas num documento só)',
                'Motores do Ubuntu: GVFS (MTP, PTP, iPhone), gphoto2, libimobiledevice e SANE'],
         itens_en=['Cameras, iPhone, Android phones and memory cards show up in the sidebar when connected',
                   'Photos and videos as icons (with a size slider) or as a list: name, date, size and dimensions',
                   '“Import To:” Pictures, Photos, Desktop or another folder; Import and Import All, with progress',
                   'A green check on what was already imported; nothing is copied twice',
                   '“Delete after import” starts off and always asks for confirmation',
                   'Scanner: overview, area selection, Color / Black & White / Text, resolution and Detect Separate Items',
                   'Scans to JPEG, PNG, TIFF or PDF (several pages in one document)',
                   'Ubuntu engines: GVFS (MTP, PTP, iPhone), gphoto2, libimobiledevice and SANE'],
         atalhos=[('⌘1 / ⌘2', 'ícones / lista', 'icons / list'),
                  ('⌘+ / ⌘−', 'miniaturas maiores / menores', 'bigger / smaller thumbnails'),
                  ('Espaço', 'visualização rápida', 'Quick Look'),
                  ('⌘↩ / ⇧⌘↩', 'importar / importar tudo', 'import / import all'),
                  ('⌘A', 'selecionar tudo', 'select all'), ('⌘R', 'procurar dispositivos', 'look for devices'),
                  ('⌘E', 'ejetar', 'eject'), ('⌃⌘S', 'mostrar / ocultar a barra lateral', 'show / hide the sidebar')]),
```

Créditos para a página (pt/en): libgphoto2/gphoto2 (LGPL-2.1+/GPL-2+), GVFS (LGPL-2+), libimobiledevice e ifuse
(LGPL-2.1+), SANE (GPL-2+ com exceção), sane-airscan (GPL-2+), FFmpeg (LGPL-2.1+).

EQUIVALENCIAS (macOS → Pomar):

| pt | en |
|---|---|
| Captura de Imagem → Captura de Imagem (`macbook-captura-imagem`) | Image Capture → Captura de Imagem (`macbook-captura-imagem`) |
| Captura de Imagem ▸ Importar para: Fotos → Importar para: Fotos (copia para Imagens/Fotos/AAAA/MM e abre o Fotos) | Image Capture ▸ Import To: Photos → Importar para: Fotos (copies to Pictures/Fotos/YYYY/MM and opens Fotos) |
| Captura de Imagem ▸ Apagar após importar → o mesmo (começa desligado, sempre pede confirmação) | Image Capture ▸ Delete after import → the same (starts off, always asks for confirmation) |
| Captura de Imagem ▸ Scanner ▸ Mostrar Detalhes → o painel do scanner já mostra tudo (Tipo, Resolução, Tamanho, Formato) | Image Capture ▸ Scanner ▸ Show Details → the scanner pane always shows them (Kind, Resolution, Size, Format) |
| Captura de Imagem ▸ Detectar Itens Separados → o mesmo (um arquivo por item, ou um PDF de várias páginas) | Image Capture ▸ Detect Separate Items → the same (one file per item, or a multi-page PDF) |
| Captura de Imagem ▸ girar / apagar no dispositivo → não há (de propósito: nada é apagado do dispositivo sem importar) | Image Capture ▸ rotate / delete on the device → none (on purpose: nothing is deleted from the device without importing) |
| Captura de Imagem ▸ “Ao conectar este dispositivo, abrir:” → não há | Image Capture ▸ “Connecting this device opens:” → none |
| iPhone pelo cabo (Confiar neste computador) → o mesmo, pelo GVFS (AFC) ou ifuse | iPhone over USB (Trust This Computer) → the same, through GVFS (AFC) or ifuse |

## 7. Caminhos de captura (para o publicar)

Capturas de referência feitas na VM (a janela renderizada com o estilo real, Kvantum, numa sessão X11; DCIM falso e
o backend `test` do SANE), em `/tmp/claude-1000/s/123531634340/scratchpad/ci-capturas/`:
`ci-1-icones-claro.png`, `ci-2-lista-escuro.png`, `ci-3-scanner-claro.png`, `ci-4-scanner-selecao-escuro.png`,
`ci-5-vazio-claro.png`, `ci-6-conectado-escuro.png` (cartão conectado com o app aberto) e `ci-7-sessao-real-claro.png`
(tela inteira da sessão). Nomes sugeridos para a página: `docs/imagens/captura-de-imagem.png` (← ci-1) e
`docs/imagens/captura-de-imagem-scanner.png` (← ci-4); em `capturas/`: `51-captura-imagem.png`,
`51b-captura-imagem-scanner.png` (das linhas `app` da seção 4).

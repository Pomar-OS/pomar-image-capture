🇧🇷 Português · [🇺🇸 English](README.en.md)

# Pomar Captura de Imagem

Importe fotos e vídeos de câmeras, iPhone, celulares e cartões, e digitalize no scanner.

Faz parte do **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, que dá o jeito do Mac a qualquer computador com Ubuntu 24.04, principalmente aos Macs antigos. O desenvolvimento acontece no `pomar-os`; este repositório é uma cópia sincronizada a cada versão, para quem quer estudar ou reaproveitar só este programa.

![Captura de Imagem](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/captura-de-imagem.webp)

## O que faz

- Câmeras, iPhone, celulares Android e cartões aparecem sozinhos na barra lateral ao conectar
- Fotos e vídeos em ícones (com o controle de tamanho) ou em lista: nome, data, tamanho e dimensões
- “Importar para:” Imagens, Fotos, Mesa ou outra pasta; Importar e Importar Tudo, com progresso
- Marca verde no que já foi importado; o que já veio não é copiado de novo
- “Apagar após importar” começa desligado e sempre pede confirmação
- Scanner: prévia, seleção da área, Cor / Preto e Branco / Texto, resolução e Detectar Itens Separados
- Digitaliza em JPEG, PNG, TIFF ou PDF (várias páginas num documento só)
- Motores do Ubuntu: GVFS (MTP, PTP, iPhone), gphoto2, libimobiledevice e SANE

## Atalhos

| Atalho | O que faz |
|---|---|
| ⌘1 / ⌘2 | ícones / lista |
| ⌘+ / ⌘− | miniaturas maiores / menores |
| Espaço | visualização rápida |
| ⌘↩ / ⇧⌘↩ | importar / importar tudo |
| ⌘A | selecionar tudo |
| ⌘R | procurar dispositivos |
| ⌘E | ejetar |
| ⌃⌘S | mostrar / ocultar a barra lateral |

## Usar

O jeito mais simples é instalar o Pomar OS inteiro: veja o [guia de instalação](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALAR.md).

Para estudar ou rodar só este programa num Ubuntu 24.04 com KDE Plasma 5, o código está em `src/` (com `src/comum/`, a biblioteca comum dos apps). As dependências de cada app estão na etapa `75-macos.sh` do pomar-os.

Os nomes que aparecem na tela vêm do pacote de marca (`src/comum/marca.py`).

## Testes

Os arquivos `teste_*.py` rodam sem tela (`QT_QPA_PLATFORM=offscreen`), com dados e serviços falsos.

## Licença e autores

GPL-3.0. Criado por **Alan Grossi** e **Claude** (Anthropic), 2026.


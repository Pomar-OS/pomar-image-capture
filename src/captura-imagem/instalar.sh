#!/usr/bin/env bash
# Captura de Imagem do Pomar OS (a Image Capture do macOS). Idempotente.
#   /usr/local/bin/macbook-captura-imagem                       o app
#   /usr/local/share/pomar/captura-imagem/captura_dados.py       o motor (dispositivos, importação, scanner)
#   /usr/local/share/applications/macbook-captura-imagem.desktop e o ícone em hicolor
# Motores (só os que faltam): gphoto2 (câmeras PTP), gvfs-backends/gvfs-fuse (MTP, PTP e iPhone pelo GVFS),
# libimobiledevice-utils + ifuse (iPhone sem GVFS), sane-utils (scanimage), sane-airscan (scanners de rede e USB
# sem driver, eSCL/WSD) e ffmpeg (miniatura de vídeo).
# O histórico de importação de cada usuário fica em ~/.local/share/pomar/captura-imagem (não é apagado ao remover).
# Uso (root): instalar.sh [usuário]        instalar.sh --remover
set -euo pipefail
AQUI=$(cd "$(dirname "$0")" && pwd)
[ "$(id -u)" = 0 ] || { echo "ERRO: execute como root" >&2; exit 1; }
APPS=/usr/local/share/applications
ICO=/usr/local/share/icons/hicolor/scalable/apps
LIB=/usr/local/share/pomar/captura-imagem
if [ "${1:-}" = --remover ]; then
  rm -rf /usr/local/bin/macbook-captura-imagem "$LIB" "$APPS/macbook-captura-imagem.desktop" \
         "$ICO/macbook-captura-imagem.svg"
  update-desktop-database "$APPS" 2>/dev/null || true
  echo "captura-imagem: removido (os pacotes e o histórico dos usuários ficam)"; exit 0
fi
faltam=""
for p in gphoto2 gvfs-backends gvfs-fuse libimobiledevice-utils ifuse sane-utils sane-airscan ffmpeg python3-pyqt5; do
  dpkg -s "$p" >/dev/null 2>&1 || faltam="$faltam $p"
done
if [ -n "$faltam" ]; then
  DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends $faltam >/dev/null \
    || echo "AVISO: captura-imagem: não instalou$faltam (o app usa os motores que houver)" >&2
fi
install -Dm755 "$AQUI/captura_imagem.py" /usr/local/bin/macbook-captura-imagem
install -Dm644 "$AQUI/captura_dados.py" "$LIB/captura_dados.py"
install -Dm644 "$AQUI/macbook-captura-imagem.desktop" "$APPS/macbook-captura-imagem.desktop"
install -Dm644 "$AQUI/macbook-captura-imagem.svg" "$ICO/macbook-captura-imagem.svg"
python3 -m py_compile /usr/local/bin/macbook-captura-imagem "$LIB/captura_dados.py"
rm -rf /usr/local/bin/__pycache__
gtk-update-icon-cache -q /usr/local/share/icons/hicolor 2>/dev/null || true
update-desktop-database "$APPS" 2>/dev/null || true
echo "captura-imagem: instalado"

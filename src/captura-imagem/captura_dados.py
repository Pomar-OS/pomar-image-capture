"""Captura de Imagem: o motor, sem janelas.

- Dispositivos: pastas DCIM montadas (cartões, câmeras em modo disco, /media e /run/media), montagens do GVFS em
  /run/user/<uid>/gvfs (celulares MTP, câmeras PTP pelo gphoto2 do GVFS, iPhone pelo AFC), volumes do GVFS ainda
  não montados (`gio mount -li`, montados ao escolher), câmeras pelo gphoto2 de linha de comando (quando o GVFS não as
  pegou) e iPhone pelo libimobiledevice/ifuse (quando não há GVFS).
- Scanners pelo SANE (`scanimage -L`, opções por `scanimage -A`, digitalização em PNM pela saída padrão).
- Importação com histórico (nome + tamanho + data): o que já veio ganha a marca verde e não é copiado de novo.
  Apagar do dispositivo só com `apagar=True` E `confirmado=True`, e só o que foi copiado e conferido nesta vez.

Ambiente (testes): POMAR_CAPTURA_MIDIA (bases de volumes, separadas por ':'), POMAR_CAPTURA_GVFS (pasta do GVFS),
POMAR_CAPTURA_DADOS, POMAR_CAPTURA_IMAGENS / _MESA / _DOCUMENTOS, MACBOOK_FOTOS_DESTINO (a pasta de importação do Fotos).
"""
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import time
from datetime import datetime
from urllib.parse import unquote

EXT_FOTO = {'jpg', 'jpeg', 'png', 'heic', 'heif', 'webp', 'tif', 'tiff', 'bmp', 'gif', 'avif', 'jxl',
            'dng', 'cr2', 'cr3', 'nef', 'arw', 'orf', 'rw2', 'raf', 'srw', 'pef'}
EXT_VIDEO = {'mp4', 'mov', 'm4v', 'avi', 'mts', 'm2ts', '3gp', 'mkv'}
EXT_MIDIA = EXT_FOTO | EXT_VIDEO
TIPOS = {'jpg': 'Imagem JPEG', 'jpeg': 'Imagem JPEG', 'png': 'Imagem PNG', 'heic': 'Imagem HEIF', 'heif': 'Imagem HEIF',
         'tif': 'Imagem TIFF', 'tiff': 'Imagem TIFF', 'gif': 'Imagem GIF', 'webp': 'Imagem WebP', 'dng': 'RAW (DNG)',
         'mov': 'Filme QuickTime', 'mp4': 'Filme MPEG-4', 'm4v': 'Filme MPEG-4', 'avi': 'Filme AVI'}
RESOLUCOES = (75, 100, 150, 200, 300, 400, 600, 1200)
TAMANHOS_PAPEL = (('A4', 210.0, 297.0), ('Carta (EUA)', 215.9, 279.4), ('Ofício (EUA)', 215.9, 355.6),
                  ('A5', 148.0, 210.0), ('Foto 10 × 15 cm', 101.6, 152.4))
FORMATOS = (('jpeg', 'JPEG', 'jpg'), ('png', 'PNG', 'png'), ('pdf', 'PDF', 'pdf'), ('tiff', 'TIFF', 'tiff'))
MODOS = {'cor': ('color', '24bit color', 'rgb', 'colour'),
         'pb': ('gray', 'grayscale', 'grey', '8bit gray', 'true gray'),
         'texto': ('lineart', 'binary', 'black & white', 'black and white', 'halftone', 'monochrome')}


# ---------------------------------------------------------------- pastas
def _xdg(var):
    """Pasta do usuário pelo ~/.config/user-dirs.dirs (XDG_PICTURES_DIR...)."""
    casa = os.path.expanduser('~')
    try:
        with open(os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.join(casa, '.config'),
                               'user-dirs.dirs'), encoding='utf-8') as f:
            for linha in f:
                if linha.startswith(f'XDG_{var}_DIR='):
                    v = linha.split('=', 1)[1].strip().strip('"').replace('$HOME', casa)
                    if v and v.rstrip('/') != casa:
                        return v
    except OSError:
        pass
    return None


def pasta_imagens():
    return os.environ.get('POMAR_CAPTURA_IMAGENS') or _xdg('PICTURES') or os.path.expanduser('~/Imagens')


def pasta_mesa():
    return os.environ.get('POMAR_CAPTURA_MESA') or _xdg('DESKTOP') or os.path.expanduser('~/Mesa')


def pasta_documentos():
    return os.environ.get('POMAR_CAPTURA_DOCUMENTOS') or _xdg('DOCUMENTS') or os.path.expanduser('~/Documentos')


def destino_fotos():
    """A pasta de importação do app Fotos (fotos.py: destino_importacao), onde ele espera AAAA/MM."""
    return os.environ.get('MACBOOK_FOTOS_DESTINO') or os.path.join(pasta_imagens(), 'Fotos')


def dir_dados():
    d = os.environ.get('POMAR_CAPTURA_DADOS') or os.path.join(
        os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'), 'pomar', 'captura-imagem')
    os.makedirs(d, exist_ok=True)
    return d


def dir_cache(*sub):
    d = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'pomar', 'captura-imagem',
                     *sub)
    os.makedirs(d, exist_ok=True)
    return d


def usuario():
    return os.environ.get('USER') or os.path.basename(os.path.expanduser('~'))


def dir_gvfs():
    return os.environ.get('POMAR_CAPTURA_GVFS') or f'/run/user/{os.getuid()}/gvfs'


def bases_midia():
    env = os.environ.get('POMAR_CAPTURA_MIDIA')
    if env is not None:
        return [b for b in env.split(':') if b]
    u = usuario()
    return [f'/media/{u}', f'/run/media/{u}', '/media']


def pastas_vigiadas():
    """Pastas que mudam quando algo é conectado: as montagens e o /dev/bus/usb (um diretório por barramento)."""
    out = [dir_gvfs(), os.path.dirname(dir_gvfs())] + bases_midia()
    if not os.environ.get('POMAR_CAPTURA_MIDIA'):
        usb = '/dev/bus/usb'
        out.append(usb)
        try:
            out += [os.path.join(usb, e) for e in sorted(os.listdir(usb))]
        except OSError:
            pass
    return [p for p in dict.fromkeys(out) if os.path.isdir(p)]


def ext_de(nome):
    return os.path.splitext(nome)[1][1:].lower()


def tamanho_legivel(n):
    if n is None:
        return '—'
    for u in ('bytes', 'KB', 'MB', 'GB'):
        if n < 1000 or u == 'GB':
            return f'{n:.0f} {u}' if u == 'bytes' else f'{n:.1f} {u}'.replace('.', ',')
        n /= 1000


MESES_CURTO = ['jan.', 'fev.', 'mar.', 'abr.', 'maio', 'jun.', 'jul.', 'ago.', 'set.', 'out.', 'nov.', 'dez.']


def data_texto(d):
    """'3 de mar. de 2026 14:05' (como a coluna Data do Mac)."""
    return f'{d.day} de {MESES_CURTO[d.month - 1]} de {d.year} {d.hour:02d}:{d.minute:02d}' if d else '—'


def nome_livre(pasta, nome):
    base, ext = os.path.splitext(nome)
    alvo, n = os.path.join(pasta, nome), 1
    while os.path.exists(alvo):
        n += 1
        alvo = os.path.join(pasta, f'{base} ({n}){ext}')
    return alvo


def rodar(cmd, timeout=20, entrada=None):
    """(código, saída, erro). Programa ausente: 127. Sempre em inglês (LANG=C) para ler a saída."""
    if not shutil.which(cmd[0]):
        return 127, '', f'{cmd[0]} não encontrado'
    env = dict(os.environ, LANG='C', LC_ALL='C')
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, input=entrada,
                           errors='replace')
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return 124, '', 'tempo esgotado'
    except OSError as e:
        return 126, '', str(e)


# ---------------------------------------------------------------- EXIF (data e orientação), sem bibliotecas
def ler_exif(caminho, max_bytes=128 * 1024):
    """{'data': datetime, 'orientacao': int, 'modelo': str} de JPEG e TIFF (e RAWs baseados em TIFF)."""
    try:
        with open(caminho, 'rb') as f:
            d = f.read(max_bytes)
    except OSError:
        return {}
    t = None
    if d[:2] == b'\xff\xd8':
        i = 2
        while i + 4 <= len(d):
            if d[i] != 0xFF:
                return {}
            m = d[i + 1]
            if m == 0xFF:
                i += 1
                continue
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            if m in (0xDA, 0xD9):
                return {}
            tam = struct.unpack('>H', d[i + 2:i + 4])[0]
            if m == 0xE1 and d[i + 4:i + 10] == b'Exif\x00\x00':
                t = d[i + 10:i + 2 + tam]
                break
            i += 2 + tam
    elif d[:4] in (b'II*\x00', b'MM\x00*'):
        t = d
    return _tiff(t) if t else {}


def _tiff(t):
    if len(t) < 8 or t[:2] not in (b'II', b'MM'):
        return {}
    e = '<' if t[:2] == b'II' else '>'
    tags = {0x0110: 'modelo', 0x0112: 'orientacao', 0x0132: 'data_mod', 0x9003: 'data', 0x9004: 'data_dig'}
    val, vistos = {}, set()

    def ifd(pos, prof):
        if prof > 2 or pos in vistos or pos + 2 > len(t):
            return
        vistos.add(pos)
        n = struct.unpack(e + 'H', t[pos:pos + 2])[0]
        for k in range(min(n, 400)):
            p = pos + 2 + 12 * k
            if p + 12 > len(t):
                return
            tag, tipo, cont = struct.unpack(e + 'HHI', t[p:p + 8])
            v = t[p + 8:p + 12]
            if tag == 0x8769:
                ifd(struct.unpack(e + 'I', v)[0], prof + 1)
            elif tag in tags and tipo == 2:
                off = struct.unpack(e + 'I', v)[0]
                raw = v[:cont] if cont <= 4 else t[off:off + cont]
                val.setdefault(tags[tag], raw.split(b'\x00')[0].decode('utf-8', 'replace').strip())
            elif tag in tags and tipo == 3:
                val.setdefault(tags[tag], struct.unpack(e + 'H', v[:2])[0])
    try:
        ifd(struct.unpack(e + 'I', t[4:8])[0], 0)
    except struct.error:
        pass
    out = {}
    for k in ('data', 'data_dig', 'data_mod'):
        s = val.get(k)
        if isinstance(s, str) and 'data' not in out:
            try:
                out['data'] = datetime.strptime(s[:19], '%Y:%m:%d %H:%M:%S')
            except ValueError:
                pass
    if isinstance(val.get('orientacao'), int):
        out['orientacao'] = val['orientacao']
    if isinstance(val.get('modelo'), str):
        out['modelo'] = val['modelo']
    return out


# ---------------------------------------------------------------- itens
class Item:
    """Uma foto ou vídeo do dispositivo. `caminho` (arquivo local ou do GVFS) ou `pasta`+`numero` (gphoto2)."""
    __slots__ = ('nome', 'tamanho', 'mtime', 'caminho', 'pasta', 'numero', 'largura', 'altura', 'data_exif',
                 'duracao', 'miniatura', 'lido')

    def __init__(self, nome, tamanho, mtime, caminho=None, pasta=None, numero=None, largura=0, altura=0):
        self.nome, self.tamanho, self.mtime = nome, int(tamanho or 0), float(mtime or 0)
        self.caminho, self.pasta, self.numero = caminho, pasta, numero
        self.largura, self.altura = largura, altura
        self.data_exif = None
        self.duracao = None
        self.miniatura = None          # caminho da miniatura no cache, quando pronta
        self.lido = False              # data do EXIF e dimensões já lidas

    @property
    def chave(self):
        """Identidade para o histórico: nome + tamanho + data (do arquivo no dispositivo)."""
        return f'{self.nome}|{self.tamanho}|{int(self.mtime)}'

    @property
    def video(self):
        return ext_de(self.nome) in EXT_VIDEO

    @property
    def data(self):
        if self.data_exif:
            return self.data_exif
        return datetime.fromtimestamp(self.mtime) if self.mtime else None

    @property
    def tipo(self):
        return TIPOS.get(ext_de(self.nome), ('Filme ' if self.video else 'Imagem ') + ext_de(self.nome).upper())

    @property
    def dimensoes(self):
        return f'{self.largura} × {self.altura}' if self.largura and self.altura else '—'

    def __repr__(self):
        return f'<Item {self.nome}>'


def arquivo_miniatura(item, ident=''):
    h = hashlib.sha1(f'{ident}|{item.chave}'.encode()).hexdigest()
    return os.path.join(dir_cache('miniaturas'), h[:2], h + '.jpg')


# ---------------------------------------------------------------- dispositivos
class Dispositivo:
    tipo = 'camera'            # camera | iphone | telefone | cartao | scanner
    origem = 'pasta'
    compartilhado = False
    pode_ejetar = False

    def __init__(self, ident, nome):
        self.ident, self.nome = ident, nome
        self.detalhe = ''

    def preparar(self):
        """Monta o que precisar. Devolve None (pronto) ou a mensagem para o usuário."""
        return None

    def listar(self, cancelado=None):
        return []

    def copiar(self, item, destino):
        raise NotImplementedError

    def apagar(self, itens):
        """Apaga itens do dispositivo (só chamado depois da confirmação). Devolve os apagados."""
        raise NotImplementedError

    def miniatura(self, item, saida):
        """Para quem não tem arquivo local (gphoto2): grava a miniatura em `saida`. True se conseguiu."""
        return False

    def ejetar(self):
        return False

    def __repr__(self):
        return f'<{type(self).__name__} {self.nome}>'


class DispPasta(Dispositivo):
    """Câmera, cartão ou celular acessível como pasta (montagem comum, GVFS/FUSE ou ifuse)."""
    pode_ejetar = True

    def __init__(self, ident, nome, raiz, tipo='camera', dcims=None):
        super().__init__(ident, nome)
        self.raiz, self.tipo = raiz, tipo
        self.dcims = dcims if dcims is not None else achar_dcims(raiz)

    def listar(self, cancelado=None):
        out = []
        for d in self.dcims:
            for dirpath, dirs, files in os.walk(d):
                if cancelado and cancelado():
                    return out
                dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
                for f in sorted(files):
                    if f.startswith('.') or ext_de(f) not in EXT_MIDIA:
                        continue
                    c = os.path.join(dirpath, f)
                    try:
                        st = os.stat(c)
                    except OSError:
                        continue
                    out.append(Item(f, st.st_size, st.st_mtime, caminho=c))
        return out

    def copiar(self, item, destino):
        with open(item.caminho, 'rb') as a, open(destino, 'wb') as b:
            shutil.copyfileobj(a, b, 1 << 20)
        try:
            os.utime(destino, (item.mtime, item.mtime))
        except OSError:
            pass

    def apagar(self, itens):
        feitos = []
        for it in itens:
            try:
                os.remove(it.caminho)
                feitos.append(it)
            except OSError:
                pass
        return feitos

    def ejetar(self):
        # desmonta (nunca apaga nada): gio para GVFS e /media; o udisks cuida do resto
        r = rodar(['gio', 'mount', '-u', self.raiz], timeout=20)[0]
        if r != 0:
            r = rodar(['umount', self.raiz], timeout=20)[0]
        return r == 0


class DispGio(DispPasta):
    """Volume do GVFS ainda não montado (celular MTP, câmera PTP, iPhone AFC): monta com `gio mount` ao escolher."""

    def __init__(self, ident, nome, uri, tipo):
        Dispositivo.__init__(self, ident, nome)
        self.uri, self.tipo, self.raiz, self.dcims = uri, tipo, None, []
        self.origem = 'gio'

    def preparar(self):
        if self.raiz and self.dcims:
            return None
        r, _o, err = rodar(['gio', 'mount', self.uri], timeout=60)
        alvo = pasta_gvfs_de(self.uri)
        if alvo and os.path.isdir(alvo):
            self.raiz = alvo
            self.dcims = achar_dcims(alvo)
            if not self.dcims:
                return sem_dcim(self.tipo)
            return None
        if self.tipo == 'iphone':
            return 'Desbloqueie o iPhone e toque em “Confiar” para que este computador veja as fotos.'
        if self.tipo == 'telefone':
            return ('Desbloqueie o celular e escolha “Transferência de arquivos” (ou “PTP”) no aviso de USB.')
        return f'Não foi possível abrir o dispositivo. {err.strip()[:160]}'.strip()


class DispIfuse(DispPasta):
    """iPhone pelo libimobiledevice: monta com ifuse numa pasta do cache."""

    def __init__(self, udid, nome):
        Dispositivo.__init__(self, 'iphone:' + udid, nome)
        self.udid, self.tipo, self.origem = udid, 'iphone', 'ifuse'
        self.raiz = os.path.join(dir_cache('iphone'), udid)
        self.dcims = []

    def preparar(self):
        os.makedirs(self.raiz, exist_ok=True)
        if not os.path.isdir(os.path.join(self.raiz, 'DCIM')):
            r, _o, err = rodar(['ifuse', '-u', self.udid, self.raiz], timeout=30)
            if r != 0:
                rv = rodar(['idevicepair', '-u', self.udid, 'validate'], timeout=10)[0]
                if rv != 0:
                    rodar(['idevicepair', '-u', self.udid, 'pair'], timeout=10)
                return 'Desbloqueie o iPhone e toque em “Confiar” para que este computador veja as fotos.'
        self.dcims = achar_dcims(self.raiz)
        return None if self.dcims else sem_dcim('iphone')

    def ejetar(self):
        return rodar(['fusermount', '-u', self.raiz], timeout=10)[0] == 0


RE_ARQ_GP = re.compile(r'^#(\d+)\s+(.+?)\s+([r-][d-])\s+(\d+)\s*KB(?:\s+(\d+)x(\d+))?(?:\s+(\S+/\S+))?(?:\s+(\d+))?\s*$')
RE_PASTA_GP = re.compile(r"^There (?:is|are) (?:no|\d+) files? in folder '(.*)'")


def ler_lista_gphoto2(saida):
    """Lê `gphoto2 --list-files` → [Item] (numero = posição dentro da pasta, pasta = a pasta da câmera)."""
    out, pasta = [], None
    for linha in saida.splitlines():
        m = RE_PASTA_GP.match(linha.strip())
        if m:
            pasta = m.group(1)
            continue
        m = RE_ARQ_GP.match(linha.strip())
        if m and pasta is not None:
            nome = m.group(2).strip()
            if ext_de(nome) not in EXT_MIDIA:
                continue
            it = Item(nome, int(m.group(4)) * 1024, int(m.group(8) or 0), pasta=pasta, numero=int(m.group(1)),
                      largura=int(m.group(5) or 0), altura=int(m.group(6) or 0))
            out.append(it)
    return out


def ler_autodetect(saida):
    """`gphoto2 --auto-detect` → [(modelo, porta)]."""
    out, corpo = [], False
    for linha in saida.splitlines():
        if linha.startswith('---'):
            corpo = True
            continue
        if corpo and linha.strip():
            partes = re.split(r'\s{2,}', linha.strip())
            if len(partes) >= 2 and ':' in partes[-1]:
                out.append((' '.join(partes[:-1]), partes[-1]))
    return out


class DispGphoto2(Dispositivo):
    """Câmera PTP pelo gphoto2 de linha de comando (quando o GVFS não a montou)."""
    origem = 'gphoto2'

    def __init__(self, modelo, porta):
        super().__init__('gphoto2:' + porta, modelo)
        self.porta = porta
        self.tipo = 'telefone' if 'mtp' in modelo.lower() or 'android' in modelo.lower() else 'camera'
        self.detalhe = porta

    def _gp(self, *args, timeout=60):
        return rodar(['gphoto2', '--quiet', '--port', self.porta] + list(args), timeout=timeout)

    def preparar(self):
        return None

    def listar(self, cancelado=None):
        r, out, err = rodar(['gphoto2', '--port', self.porta, '--list-files'], timeout=120)
        if r != 0 and not out:
            raise OSError(('A câmera está ocupada por outro programa. ' if 'busy' in err.lower() or
                           'claim' in err.lower() else '') + (err.strip().splitlines() or ['erro do gphoto2'])[-1])
        return ler_lista_gphoto2(out)

    def copiar(self, item, destino):
        r, _o, err = self._gp('--no-recurse', '--folder', item.pasta, '--get-file', str(item.numero),
                              '--filename', destino, '--force-overwrite', timeout=600)
        if r != 0 or not os.path.isfile(destino):
            raise OSError(err.strip() or 'gphoto2 não copiou o arquivo')
        if item.mtime:
            try:
                os.utime(destino, (item.mtime, item.mtime))
            except OSError:
                pass

    def apagar(self, itens):
        feitos = []
        # de trás para frente em cada pasta: apagar muda a numeração dos seguintes
        for it in sorted(itens, key=lambda i: (i.pasta, -i.numero)):
            r = self._gp('--no-recurse', '--folder', it.pasta, '--delete-file', str(it.numero), timeout=60)[0]
            if r == 0:
                feitos.append(it)
        return feitos

    def miniatura(self, item, saida):
        os.makedirs(os.path.dirname(saida), exist_ok=True)
        r = self._gp('--no-recurse', '--folder', item.pasta, '--get-thumbnail', str(item.numero),
                     '--filename', saida, '--force-overwrite', timeout=60)[0]
        return r == 0 and os.path.isfile(saida) and os.path.getsize(saida) > 0


def achar_dcims(raiz, prof=2):
    """Pastas DCIM até `prof` níveis abaixo da raiz (celular: armazenamento interno e cartão)."""
    if not raiz:
        return []
    out = []
    try:
        filhos = sorted(os.scandir(raiz), key=lambda e: e.name)
    except OSError:
        return out
    for e in filhos:
        try:
            if not e.is_dir() or e.name.startswith('.'):
                continue
        except OSError:
            continue
        if e.name.upper() == 'DCIM':
            out.append(e.path)
        elif prof > 1:
            out += achar_dcims(e.path, prof - 1)
    return out


def sem_dcim(tipo):
    if tipo == 'telefone':
        return ('Nenhuma foto encontrada. Desbloqueie o celular e escolha “Transferência de arquivos” ou “PTP” '
                'no aviso de USB.')
    if tipo == 'iphone':
        return 'Nenhuma foto encontrada. Desbloqueie o iPhone e toque em “Confiar”.'
    return 'Nenhuma foto ou vídeo neste dispositivo.'


# ---------------------------------------------------------------- GVFS
def _host(nome_pasta):
    """'mtp:host=Google_Pixel_7_2A1B3C' → ('mtp', 'Google_Pixel_7_2A1B3C')."""
    esquema, _, resto = nome_pasta.partition(':')
    params = dict(p.split('=', 1) for p in resto.split(',') if '=' in p)
    return esquema, unquote(params.get('host', ''))


def nome_de_host(host, esquema):
    """'SAMSUNG_SAMSUNG_Android_R58N123ABC' → 'SAMSUNG Android'; '[usb:001,007]' → 'Câmera'."""
    if esquema == 'afc':
        return 'iPhone'
    if not host or host.startswith('['):
        return 'Câmera' if esquema == 'gphoto2' else 'Celular'
    partes = [p for p in host.replace('-', ' ').split('_') if p]
    if len(partes) > 1 and re.fullmatch(r'(?=.*\d)[0-9A-Za-z]{6,}', partes[-1]):
        partes = partes[:-1]                      # número de série no fim
    limpo = []
    for p in partes:
        if not limpo or p.lower() != limpo[-1].lower():
            limpo.append(p)
    return ' '.join(limpo).replace('Inc.', '').replace('  ', ' ').strip() or 'Dispositivo'


def tipo_de_esquema(esquema, nome=''):
    if esquema == 'afc' or 'iphone' in nome.lower() or 'ipad' in nome.lower():
        return 'iphone'
    if esquema == 'mtp':
        return 'telefone'
    return 'camera'


def pasta_gvfs_de(uri):
    """mtp://Host/ → /run/user/<uid>/gvfs/mtp:host=Host (se existir)."""
    m = re.match(r'^(\w+)://([^/]*)', uri or '')
    if not m:
        return None
    esquema, host = m.group(1), unquote(m.group(2))
    try:
        for e in os.scandir(dir_gvfs()):
            if _host(e.name) == (esquema, host):
                return e.path
    except OSError:
        pass
    return None


def ler_gio(saida):
    """`gio mount -li` → (volumes, montados): volumes [(nome, uri)] de mtp/gphoto2/afc; montados {uri: nome}."""
    vols, montados, atual = [], {}, None
    for linha in saida.splitlines():
        s = linha.strip()
        m = re.match(r'^Volume\(\d+\):\s*(.*)$', s)
        if m:
            atual = [m.group(1).strip(), None]
            vols.append(atual)
            continue
        m = re.match(r'^Mount\(\d+\):\s*(.*?)\s*->\s*(\S+)$', s)
        if m:
            montados[m.group(2).rstrip('/') + '/'] = m.group(1)
            atual = None
            continue
        if s.startswith('Drive('):
            atual = None
        m = re.match(r'^activation_root=(\S+)$', s)
        if m and atual is not None:
            atual[1] = m.group(1).rstrip('/') + '/'
    vols = [(n, u) for n, u in vols if u and u.split(':', 1)[0] in ('mtp', 'gphoto2', 'afc')]
    return vols, montados


def tipo_de_volume(nome):
    n = nome.upper()
    for marca_cam in ('EOS', 'CANON', 'NIKON', 'SONY', 'FUJI', 'OLYMPUS', 'OM SYSTEM', 'LUMIX', 'PANASONIC',
                      'GOPRO', 'PENTAX', 'RICOH', 'LEICA', 'HERO', 'DJI'):
        if marca_cam in n:
            return 'camera'
    return 'cartao'


def descobrir_dispositivos():
    """Câmeras, celulares e cartões conectados agora (sem os scanners)."""
    achados, vistos = [], set()
    # 1) volumes montados com DCIM (cartões, câmeras em modo disco)
    for b in bases_midia():
        try:
            filhos = sorted(os.scandir(b), key=lambda e: e.name)
        except OSError:
            continue
        for e in filhos:
            try:
                if not e.is_dir() or os.path.realpath(e.path) in vistos:
                    continue
            except OSError:
                continue
            dcims = [os.path.join(e.path, x) for x in ('DCIM', 'dcim') if os.path.isdir(os.path.join(e.path, x))]
            if dcims:
                vistos.add(os.path.realpath(e.path))
                achados.append(DispPasta('pasta:' + e.path, e.name.replace('_', ' '), e.path,
                                         tipo_de_volume(e.name), dcims[:1]))
    # 2) GVFS: o que já está montado (FUSE) e os volumes que ainda não foram montados
    gio_vols, gio_mont = [], {}
    if shutil.which('gio'):
        r, out, _e = rodar(['gio', 'mount', '-li'], timeout=10)
        if r == 0:
            gio_vols, gio_mont = ler_gio(out)
    nomes_uri = dict(gio_mont)
    nomes_uri.update({u: n for n, u in gio_vols})
    hosts = set()
    try:
        filhos = sorted(os.scandir(dir_gvfs()), key=lambda e: e.name)
    except OSError:
        filhos = []
    for e in filhos:
        esquema, host = _host(e.name)
        if esquema not in ('mtp', 'gphoto2', 'afc'):
            continue
        hosts.add((esquema, host))
        uri = f'{esquema}://{host}/'
        nome = nomes_uri.get(uri) or nome_de_host(host, esquema)
        if esquema == 'afc':
            nome = nomes_uri.get(uri) or nome_iphone(host) or 'iPhone'
        d = DispPasta('gvfs:' + e.name, nome, e.path, tipo_de_esquema(esquema, nome))
        d.origem = 'gvfs'
        achados.append(d)
    for nome, uri in gio_vols:
        esquema, host = uri.split('://', 1)[0], unquote(uri.split('://', 1)[1].strip('/'))
        if (esquema, host) in hosts:
            continue
        hosts.add((esquema, host))
        achados.append(DispGio('gio:' + uri, nome, uri, tipo_de_esquema(esquema, nome)))
    # 3) gphoto2 (câmeras que o GVFS não pegou)
    if shutil.which('gphoto2'):
        r, out, _e = rodar(['gphoto2', '--auto-detect'], timeout=15)
        ja = {n.lower() for n, _u in gio_vols} | {d.nome.lower() for d in achados}
        tem_mtp = any(e == 'mtp' for e, _h in hosts)
        for modelo, porta in (ler_autodetect(out) if r == 0 else []):
            if modelo.lower() in ja or (tem_mtp and 'mtp' in modelo.lower()):
                continue
            if any(e == 'gphoto2' and (h == f'[{porta}]' or h.replace('_', ' ').lower() in modelo.lower())
                   for e, h in hosts):
                continue
            achados.append(DispGphoto2(modelo, porta))
    # 4) iPhone pelo libimobiledevice (quando o GVFS não tem o AFC)
    if shutil.which('idevice_id') and shutil.which('ifuse'):
        r, out, _e = rodar(['idevice_id', '-l'], timeout=10)
        for udid in (out.split() if r == 0 else []):
            if any(e == 'afc' and h.split(':')[0] == udid for e, h in hosts):
                continue
            achados.append(DispIfuse(udid, nome_iphone(udid) or 'iPhone'))
    return achados


def nome_iphone(udid):
    if not shutil.which('ideviceinfo'):
        return None
    r, out, _e = rodar(['ideviceinfo', '-u', udid.split(':')[0], '-k', 'DeviceName'], timeout=8)
    return out.strip() or None if r == 0 else None


# ---------------------------------------------------------------- histórico e importação
class Historico:
    """O que já foi importado: chave (nome|tamanho|data) → [destino, quando]."""

    def __init__(self, arq=None):
        self.arq = arq or os.path.join(dir_dados(), 'importados.json')
        try:
            with open(self.arq, encoding='utf-8') as f:
                self.dados = json.load(f)
        except (OSError, ValueError):
            self.dados = {}

    def contem(self, item):
        return item.chave in self.dados

    def marcar(self, item, destino):
        self.dados[item.chave] = [destino, int(time.time())]

    def gravar(self):
        tmp = self.arq + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.dados, f, ensure_ascii=False)
        os.replace(tmp, self.arq)


class Resultado:
    def __init__(self):
        self.copiados, self.pulados, self.apagados, self.erros = [], [], [], []
        self.parado = False

    def __repr__(self):
        return (f'<Resultado copiados={len(self.copiados)} pulados={len(self.pulados)} '
                f'apagados={len(self.apagados)} erros={len(self.erros)}>')


class ConfirmacaoNecessaria(PermissionError):
    pass


def pasta_destino(escolha):
    """'imagens' | 'fotos' | 'mesa' | 'documentos' | caminho → pasta."""
    return {'imagens': pasta_imagens, 'fotos': destino_fotos, 'mesa': pasta_mesa,
            'documentos': pasta_documentos}.get(escolha, lambda: os.path.expanduser(escolha))()


def _data_para_fotos(arq, item):
    d = None
    if ext_de(arq) not in EXT_VIDEO:
        d = ler_exif(arq).get('data')
    return d or item.data_exif or item.data or datetime.now()


def importar(disp, itens, escolha, historico, apagar=False, confirmado=False, progresso=None, cancelado=None):
    """Copia `itens` de `disp` para o destino. Pula os que já estão no histórico ou já existem lá (mesmo nome e
    tamanho). Apagar do dispositivo exige apagar=True E confirmado=True, e só apaga o que foi copiado e conferido.
    `progresso(feito, total, nome)`; `cancelado()` → True para parar entre arquivos."""
    if apagar and not confirmado:
        raise ConfirmacaoNecessaria('apagar após importar precisa de confirmação')
    res = Resultado()
    raiz = pasta_destino(escolha)
    os.makedirs(raiz, exist_ok=True)
    para_fotos = escolha == 'fotos'
    conferidos = []
    total = len(itens)
    for k, it in enumerate(itens):
        if cancelado and cancelado():
            res.parado = True
            break
        if progresso:
            progresso(k, total, it.nome)
        if historico.contem(it):
            res.pulados.append(it)
            continue
        if not para_fotos:
            ja = os.path.join(raiz, it.nome)
            if it.caminho and os.path.isfile(ja) and os.path.getsize(ja) == it.tamanho:
                historico.marcar(it, ja)
                res.pulados.append(it)
                continue
        tmp = os.path.join(raiz, f'.{it.nome}.captura-parcial')
        try:
            disp.copiar(it, tmp)
            tam = os.path.getsize(tmp)
            if tam <= 0 or (it.caminho and tam != it.tamanho):
                raise OSError(f'cópia incompleta ({tam} de {it.tamanho} bytes)')
            pasta = raiz
            if para_fotos:
                d = _data_para_fotos(tmp, it)
                pasta = os.path.join(raiz, f'{d.year:04d}', f'{d.month:02d}')
                os.makedirs(pasta, exist_ok=True)
                ja = os.path.join(pasta, it.nome)
                if os.path.isfile(ja) and os.path.getsize(ja) == tam:
                    os.remove(tmp)
                    historico.marcar(it, ja)
                    res.pulados.append(it)
                    continue
            alvo = nome_livre(pasta, it.nome)
            os.replace(tmp, alvo)
        except Exception as e:      # noqa: BLE001 — um arquivo com erro não para os outros
            try:
                os.remove(tmp)
            except OSError:
                pass
            res.erros.append((it, str(e)))
            continue
        historico.marcar(it, alvo)
        res.copiados.append(alvo)
        conferidos.append(it)
    historico.gravar()
    if progresso:
        progresso(total if not res.parado else len(res.copiados) + len(res.pulados), total, '')
    if apagar and confirmado and conferidos and not res.parado:
        res.apagados = disp.apagar(conferidos)
    if para_fotos and res.copiados:
        registrar_no_fotos(raiz)
    return res


def registrar_no_fotos(destino):
    """Como o Fotos faz ao importar: se a biblioteca tem pastas escolhidas e o destino não está nelas, acrescenta."""
    cfg_dir = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'macbook-fotos')
    arq = os.path.join(cfg_dir, 'config.json')
    try:
        with open(arq, encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return False                 # sem configuração: o Fotos lê a pasta Imagens, onde o destino já está
    pastas = [os.path.realpath(os.path.expanduser(p)) for p in cfg.get('pastas') or []]
    if not pastas:
        return False
    d = os.path.realpath(destino)
    if any(d == p or d.startswith(p + os.sep) for p in pastas):
        return False
    cfg['pastas'] = list(cfg.get('pastas')) + [destino]
    tmp = arq + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=1, ensure_ascii=False)
    os.replace(tmp, arq)
    return True


# ---------------------------------------------------------------- scanners (SANE)
class Scanner(Dispositivo):
    tipo = 'scanner'
    origem = 'sane'

    def __init__(self, dispositivo, descricao):
        nome = descricao
        super().__init__('sane:' + dispositivo, nome)
        self.dispositivo = dispositivo
        self.compartilhado = scanner_de_rede(dispositivo)
        self.opcoes = None
        self.detalhe = dispositivo


def scanner_de_rede(dev):
    return dev.split(':', 1)[0] in ('net', 'airscan', 'escl', 'saned') or bool(re.search(r'\d+\.\d+\.\d+\.\d+', dev))


RE_SCANNER = re.compile(r"^device [`'](.+?)' is an? (.*)$")


def ler_scanners(saida):
    """`scanimage -L` → [(dispositivo, descrição)]."""
    out = []
    for linha in saida.splitlines():
        m = RE_SCANNER.match(linha.strip())
        if m:
            desc = re.sub(r'\s+(flatbed scanner|virtual device|scanner|multi-function peripheral|'
                          r'all-in-one|sheetfed scanner)$', '', m.group(2).strip(), flags=re.I)
            desc = re.sub(r'^Noname\s+', '', desc).strip()
            out.append((m.group(1), desc or m.group(1)))
    return out


def descobrir_scanners():
    if not shutil.which('scanimage'):
        return []
    r, out, _e = rodar(['scanimage', '-L'], timeout=25)
    if r != 0:
        return []
    vistos, lst = {}, []
    for dev, desc in ler_scanners(out):
        n = vistos.get(desc, 0) + 1
        vistos[desc] = n
        lst.append(Scanner(dev, desc if n == 1 else f'{desc} ({n})'))
    return lst


def ler_opcoes(saida):
    """`scanimage -d X -A` → {'modos': [...], 'resolucoes': [...], 'largura': mm, 'altura': mm,
    'opcao_res': '--resolution', 'tem_area': bool}."""
    op = {'modos': [], 'resolucoes': [], 'largura': 215.9, 'altura': 297.0, 'opcao_res': '--resolution',
          'tem_area': False, 'res_padrao': None}
    for linha in saida.splitlines():
        s = linha.strip()
        m = re.match(r'^--mode\s+(\S.*?)\s*(?:\[(.*?)\])?$', s)
        if m:
            op['modos'] = [x.strip() for x in m.group(1).split('|') if x.strip()]
            continue
        m = re.match(r'^(--resolution|--x-resolution)\s+(\S+?)(dpi)?\s.*?(?:\[(\d+)\])?\s*$', s + ' ')
        if m and (m.group(1) == '--resolution' or not op['resolucoes']):
            op['opcao_res'] = m.group(1)
            spec = m.group(2)
            if '..' in spec:
                a, b = spec.split('..', 1)
                try:
                    lo, hi = float(a), float(re.sub(r'[^\d.]', '', b))
                    op['resolucoes'] = [r for r in RESOLUCOES if lo <= r <= hi] or [int(lo)]
                except ValueError:
                    pass
            else:
                vals = []
                for x in spec.split('|'):
                    try:
                        vals.append(int(float(re.sub(r'[^\d.]', '', x))))
                    except ValueError:
                        pass
                op['resolucoes'] = sorted(set(vals))
            if m.group(4):
                op['res_padrao'] = int(m.group(4))
            continue
        m = re.match(r'^-(x|y)\s+([\d.]+)\.\.([\d.]+)(mm|pel)?', s)
        if m:
            op['tem_area'] = True
            op['largura' if m.group(1) == 'x' else 'altura'] = float(m.group(3))
    if not op['resolucoes']:
        op['resolucoes'] = [75, 150, 300, 600]
    return op


def escolher_modo(modos, tipo):
    """Nome do modo do SANE para 'cor' | 'pb' | 'texto' e se falta limiarizar depois (texto sem Lineart)."""
    baixos = [(m, m.lower()) for m in modos]
    for chave in MODOS[tipo]:
        for m, b in baixos:
            if b == chave or b.startswith(chave):
                return m, False
    if tipo == 'texto':
        m, _ = escolher_modo(modos, 'pb')
        return m, True
    if tipo == 'pb':
        for m, b in baixos:
            if 'gray' in b or 'grey' in b:
                return m, False
    return (modos[0] if modos else None), False


def resolucao_valida(opcoes, dpi):
    rs = opcoes.get('resolucoes') or [dpi]
    return min(rs, key=lambda r: (abs(r - dpi), r))


def comando_scan(dispositivo, opcoes, tipo='cor', dpi=150, area=None, previa=False, progresso=True):
    """Lista do scanimage (sempre PNM pela saída padrão: o app converte para o formato escolhido).
    area = (esquerda, topo, largura, altura) em mm; None = a área inteira."""
    cmd = ['scanimage', '-d', dispositivo, '--format=pnm']
    modo, _ = escolher_modo(opcoes.get('modos') or [], 'cor' if previa else tipo)
    if modo:
        cmd += ['--mode', modo]
    if previa:
        dpi = min(opcoes.get('resolucoes') or [75], key=lambda r: (abs(r - 75), r))
    else:
        dpi = resolucao_valida(opcoes, dpi)
    cmd += [opcoes.get('opcao_res') or '--resolution', str(dpi)]
    if opcoes.get('tem_area'):
        L, A = opcoes.get('largura') or 215.9, opcoes.get('altura') or 297.0
        x, y, w, h = area if (area and not previa) else (0, 0, L, A)
        x, y = max(0.0, min(x, L)), max(0.0, min(y, A))
        w, h = max(1.0, min(w, L - x)), max(1.0, min(h, A - y))
        cmd += ['-l', _mm(x), '-t', _mm(y), '-x', _mm(w), '-y', _mm(h)]
    if progresso:
        cmd.append('--progress')
    return cmd


def _mm(v):
    return f'{v:.1f}'.rstrip('0').rstrip('.') if v % 1 else str(int(v))


RE_PROGRESSO = re.compile(r'Progress:\s*([\d.]+)%')


def ler_progresso(texto):
    achados = RE_PROGRESSO.findall(texto)
    return float(achados[-1]) if achados else None


def nome_scan(pasta, base, ext):
    """'Digitalização.jpg', depois 'Digitalização 1.jpg', 'Digitalização 2.jpg'… (como o Mac)."""
    alvo, n = os.path.join(pasta, f'{base}.{ext}'), 0
    while os.path.exists(alvo):
        n += 1
        alvo = os.path.join(pasta, f'{base} {n}.{ext}')
    return alvo


def ext_formato(formato):
    return next((e for f, _n, e in FORMATOS if f == formato), formato)


# ---------------------------------------------------------------- imagem digitalizada (QtGui, sem janelas)
def detectar_itens(img, min_frac=0.012, max_itens=12):
    """Itens separados sobre o vidro (fotos lado a lado): retângulos (x, y, w, h) em pixels de `img` (QImage).
    Fundo = mediana da borda; marca o que difere dele, junta vizinhos e acha componentes conectados numa grade
    reduzida (rápido em Python puro)."""
    from PyQt5.QtCore import Qt
    if img.isNull():
        return []
    G = 160
    peq = img.scaled(G, G, Qt.KeepAspectRatio, Qt.SmoothTransformation).convertToFormat(img.Format_Grayscale8)
    w, h = peq.width(), peq.height()
    if w < 4 or h < 4:
        return []
    bpl = peq.bytesPerLine()
    ptr = peq.constBits()
    ptr.setsize(bpl * h)
    px = bytes(ptr)
    lum = [[px[y * bpl + x] for x in range(w)] for y in range(h)]
    borda = sorted([lum[0][x] for x in range(w)] + [lum[h - 1][x] for x in range(w)] +
                   [lum[y][0] for y in range(h)] + [lum[y][w - 1] for y in range(h)])
    fundo = borda[len(borda) // 2]
    lim = 28
    marca = [[abs(lum[y][x] - fundo) > lim for x in range(w)] for y in range(h)]
    # dilatar 1 pixel (fecha buracos de fotos com áreas claras)
    dil = [[any(marca[yy][xx] for yy in range(max(0, y - 1), min(h, y + 2))
                for xx in range(max(0, x - 1), min(w, x + 2))) for x in range(w)] for y in range(h)]
    vistos = [[False] * w for _ in range(h)]
    caixas = []
    for y0 in range(h):
        for x0 in range(w):
            if not dil[y0][x0] or vistos[y0][x0]:
                continue
            pilha, n = [(x0, y0)], 0
            vistos[y0][x0] = True
            x1, y1, x2, y2 = x0, y0, x0, y0
            while pilha:
                x, y = pilha.pop()
                n += 1
                x1, y1, x2, y2 = min(x1, x), min(y1, y), max(x2, x), max(y2, y)
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and dil[ny][nx] and not vistos[ny][nx]:
                        vistos[ny][nx] = True
                        pilha.append((nx, ny))
            if (x2 - x1 + 1) * (y2 - y1 + 1) >= min_frac * w * h and n >= 6:
                caixas.append((x1, y1, x2 - x1 + 1, y2 - y1 + 1))
    caixas.sort(key=lambda c: -(c[2] * c[3]))
    caixas = sorted(caixas[:max_itens], key=lambda c: (c[1] // max(1, h // 6), c[0]))
    sx, sy = img.width() / w, img.height() / h
    out = []
    for x, y, cw, ch in caixas:
        X, Y = int(x * sx), int(y * sy)
        out.append((X, Y, min(img.width() - X, int(round(cw * sx))), min(img.height() - Y, int(round(ch * sy)))))
    return out


def limiarizar(img):
    """'Texto' quando o scanner não tem Lineart: preto e branco de 1 bit."""
    from PyQt5.QtCore import Qt
    from PyQt5.QtGui import QImage
    return img.convertToFormat(QImage.Format_Grayscale8).convertToFormat(
        QImage.Format_Mono, Qt.ThresholdDither | Qt.MonoOnly)


def gravar_pdf(imagens, dpi, arq):
    """PDF com uma página por imagem, no tamanho real (pela resolução da digitalização)."""
    from PyQt5.QtCore import QMarginsF, QRectF, QSizeF
    from PyQt5.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
    pdf = QPdfWriter(arq)
    pdf.setResolution(int(dpi))
    pdf.setCreator('Captura de Imagem')
    p = None
    for k, img in enumerate(imagens):
        tam = QPageSize(QSizeF(img.width() * 25.4 / dpi, img.height() * 25.4 / dpi), QPageSize.Millimeter,
                        'Digitalização', QPageSize.ExactMatch)
        lay = QPageLayout(tam, QPageLayout.Portrait, QMarginsF(0, 0, 0, 0))
        if k == 0:
            pdf.setPageLayout(lay)
            p = QPainter(pdf)
        else:
            pdf.setPageLayout(lay)
            pdf.newPage()
        alvo = QRectF(0, 0, pdf.width(), pdf.height())
        p.drawImage(alvo, img)
    if p:
        p.end()
    return os.path.isfile(arq) and os.path.getsize(arq) > 0


def salvar_scan(img, formato, pasta, base='Digitalização', dpi=300, itens=None, combinar=True, texto_pos=False):
    """Grava a digitalização. `itens` = retângulos (Detectar Itens Separados): um arquivo por item, ou um PDF de
    várias páginas se `combinar`. Devolve a lista de arquivos gravados."""
    from PyQt5.QtCore import QRect
    os.makedirs(pasta, exist_ok=True)
    if texto_pos:
        img = limiarizar(img)
    partes = [img.copy(QRect(*r)) for r in itens] if itens else [img]
    ext = ext_formato(formato)
    if formato == 'pdf':
        if combinar or len(partes) == 1:
            arq = nome_scan(pasta, base, ext)
            return [arq] if gravar_pdf(partes, dpi, arq) else []
        out = []
        for parte in partes:
            arq = nome_scan(pasta, base, ext)
            if gravar_pdf([parte], dpi, arq):
                out.append(arq)
        return out
    out = []
    qfmt = {'jpeg': 'JPG', 'png': 'PNG', 'tiff': 'TIFF'}[formato]
    for parte in partes:
        arq = nome_scan(pasta, base, ext)
        if formato == 'jpeg' and parte.format() == parte.Format_Mono:
            parte = parte.convertToFormat(parte.Format_Grayscale8)
        parte.setDotsPerMeterX(int(dpi / 0.0254))
        parte.setDotsPerMeterY(int(dpi / 0.0254))
        if parte.save(arq, qfmt, 92 if formato == 'jpeg' else -1):
            out.append(arq)
    return out

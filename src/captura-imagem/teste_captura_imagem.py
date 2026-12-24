#!/usr/bin/env python3
"""Testes da Captura de Imagem, sem tela (offscreen), com HOME falso e dispositivos FALSOS: um cartão com DCIM, um
celular "montado" pelo GVFS (pasta), um iPhone que só aparece no `gio`, e gphoto2/scanimage/gio/ifuse/ffmpeg falsos
que só registram a chamada. Nunca toca em câmera, scanner, celular ou webcam de verdade.
Uso: python3 teste_captura_imagem.py [caminho/do/captura_imagem.py]     SO=trecho filtra os casos."""
import json
import os
import shutil
import stat
import struct
import sys
import tempfile
import time
import traceback
from datetime import datetime
from importlib.machinery import SourceFileLoader
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['MACBOOK_APARENCIA'] = 'claro'
os.environ['POMAR_CAPTURA_SEM_DIALOGO'] = '1'
BASE = Path(tempfile.mkdtemp(prefix='teste-captura-'))
os.environ['HOME'] = str(BASE / 'casa')
os.environ['USER'] = 'teste'
os.environ['XDG_CONFIG_HOME'] = str(BASE / 'casa' / '.config')
os.environ['XDG_DATA_HOME'] = str(BASE / 'casa' / '.local' / 'share')
os.environ['XDG_CACHE_HOME'] = str(BASE / 'casa' / '.cache')
os.environ['POMAR_CAPTURA_MIDIA'] = str(BASE / 'media')
os.environ['POMAR_CAPTURA_GVFS'] = str(BASE / 'gvfs')
os.environ['POMAR_CAPTURA_IMAGENS'] = str(BASE / 'casa' / 'Imagens')
os.environ['POMAR_CAPTURA_MESA'] = str(BASE / 'casa' / 'Mesa')
os.environ['POMAR_CAPTURA_DOCUMENTOS'] = str(BASE / 'casa' / 'Documentos')
os.environ.pop('MACBOOK_FOTOS_DESTINO', None)
os.environ['MARCA'] = 'pomar'
for d in ('casa/.config', 'media', 'gvfs'):
    (BASE / d).mkdir(parents=True, exist_ok=True)
LOG = BASE / 'chamadas.log'
FALSOS = BASE / 'bin'
FALSOS.mkdir()
AQUI = Path(__file__).resolve().parent
APP = Path(sys.argv[1] if len(sys.argv) > 1 else AQUI / 'captura_imagem.py')
for p in (str(AQUI), '/usr/local/share/pomar/captura-imagem'):
    if os.path.isfile(os.path.join(p, 'captura_dados.py')):
        sys.path.insert(0, p)
        break

PY = sys.executable
CABECALHO = f'#!{PY}\nimport os, sys\nLOG = {str(LOG)!r}\nopen(LOG, "a").write(os.path.basename(sys.argv[0]) + " " + " ".join(sys.argv[1:]) + "\\n")\n'

GPHOTO2 = CABECALHO + r'''
a = sys.argv[1:]
if '--auto-detect' in a:
    print('Model                          Port')
    print('----------------------------------------------------------')
    print('Canon EOS 600D                 usb:001,007')
    print('Samsung Galaxy (MTP)           usb:001,008')
elif '--list-files' in a:
    print("There is no file in folder '/'.")
    print("There are 3 files in folder '/store_00010001/DCIM/100CANON':")
    print('#1     IMG_0101.JPG               rd  2345 KB 5184x3456 image/jpeg 1752489000')
    print('#2     IMG_0102.CR2               rd 24000 KB 5184x3456 image/x-canon-cr2 1752489060')
    print('#3     MVI_0103.MOV               rd 45000 KB video/quicktime 1752489120')
elif '--get-file' in a or '--get-thumbnail' in a:
    n = int(a[a.index('--get-file' if '--get-file' in a else '--get-thumbnail') + 1])
    dest = a[a.index('--filename') + 1]
    if '--get-thumbnail' in a:
        import shutil
        shutil.copy(os.environ['TESTE_MINIATURA'], dest)
    else:
        tam = {1: 2345, 2: 24000, 3: 45000}[n] * 1024
        open(dest, 'wb').write(b'\xff\xd8' + b'x' * (tam - 2))
elif '--delete-file' in a:
    pass
else:
    sys.exit(1)
'''

GIO = CABECALHO + r'''
a = sys.argv[1:]
gvfs = os.environ['POMAR_CAPTURA_GVFS']
if a[:2] == ['mount', '-li']:
    print('Volume(0): iPhone de Teste')
    print('  Type: GProxyVolume (GProxyVolumeMonitorAfc)')
    print('  activation_root=afc://00008030-000A1B2C3D4E5F60/')
    print('Volume(1): Pixel 7')
    print('  Type: GProxyVolume (GProxyVolumeMonitorMTP)')
    print('  activation_root=mtp://Google_Pixel_7_2A1B3C4D5E/')
    print('Mount(0): Pixel 7 -> mtp://Google_Pixel_7_2A1B3C4D5E/')
elif len(a) == 2 and a[0] == 'mount' and a[1].startswith('afc://'):
    d = os.path.join(gvfs, 'afc:host=00008030-000A1B2C3D4E5F60', 'DCIM', '100APPLE')
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'IMG_0001.JPG'), 'wb').write(open(os.environ['TESTE_MINIATURA'], 'rb').read())
elif a[:2] == ['mount', '-u']:
    pass
else:
    sys.exit(2)
'''

SCANIMAGE = CABECALHO + r'''
a = sys.argv[1:]
if '-L' in a:
    print("device `test:0' is a Noname frontend-tester virtual device")
    print("device `net:scanner.local:pixma:MG3600' is a CANON Canon PIXMA MG3600 multi-function peripheral")
    sys.exit(0)
if '-A' in a:
    print("""All options specific to device `test:0':
  Scan Mode:
    --mode Gray|Color [Gray]
        Selects the scan mode (e.g., lineart, monochrome, or color).
    --depth 1|8|16 [8]
    --resolution 1..1200dpi (in steps of 1) [50]
        Sets the resolution of the scanned image.
  Geometry:
    -l 0..200mm (in steps of 1) [0]
    -t 0..200mm (in steps of 1) [0]
    -x 0..200mm (in steps of 1) [80]
    -y 0..200mm (in steps of 1) [100]""")
    sys.exit(0)
def v(op, pad):
    return float(a[a.index(op) + 1]) if op in a else pad
dpi = v('--resolution', 50)
w = max(8, int(v('-x', 80) / 25.4 * dpi)); h = max(8, int(v('-y', 100) / 25.4 * dpi))
cor = a[a.index('--mode') + 1] == 'Color' if '--mode' in a else False
px = bytearray()
for y in range(h):
    for x in range(w):
        dentro = (0.1 * w < x < 0.4 * w and 0.1 * h < y < 0.4 * h) or (0.55 * w < x < 0.9 * w and 0.55 * h < y < 0.9 * h)
        g = 40 if dentro else 245
        px += bytes((g, g // 2, g)) if cor else bytes((g,))
sys.stderr.write('Progress: 50.0%\rProgress: 100.0%\r')
sys.stdout.buffer.write((b'P6' if cor else b'P5') + b'\n%d %d\n255\n' % (w, h) + bytes(px))
'''

def stub(nome, codigo):
    f = FALSOS / nome
    f.write_text(codigo)
    f.chmod(f.stat().st_mode | stat.S_IEXEC)


stub('gphoto2', GPHOTO2)
stub('gio', GIO)
stub('scanimage', SCANIMAGE)
for nome in ('ifuse', 'idevicepair', 'ideviceinfo', 'fusermount', 'umount', 'udisksctl', 'macbook-fotos',
             'macbook-previa', 'arquivos', 'xdg-open', 'kioclient5', 'ffmpeg', 'ffprobe', 'v4l2-ctl'):
    stub(nome, CABECALHO + 'sys.exit(1)\n')
stub('idevice_id', CABECALHO + 'sys.exit(0)\n')       # nenhum iPhone pelo libimobiledevice
os.environ['PATH'] = f'{FALSOS}:/usr/bin:/bin'

from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt  # noqa: E402
from PyQt5.QtGui import QColor, QImage, QPainter  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

APP_QT = QApplication(['teste'])
import captura_dados as D  # noqa: E402
C = SourceFileLoader('captura_imagem_app', str(APP)).load_module()

casos = []


def caso(f):
    casos.append(f)
    return f


def igual(a, b, msg=''):
    assert a == b, f'{msg} esperado {b!r}, veio {a!r}'


def esperar(cond, seg=8.0):
    fim = time.time() + seg
    while time.time() < fim:
        APP_QT.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    APP_QT.processEvents()
    return cond()


# ---------------------------------------------------------------- fotos falsas
def jpeg(larg=64, alt=48, cor='#3478f6', data=None):
    img = QImage(larg, alt, QImage.Format_RGB32)
    img.fill(QColor(cor))
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, 'JPG', 90)
    b = bytes(ba)
    if data:
        s = data.strftime('%Y:%m:%d %H:%M:%S').encode() + b'\x00'
        # TIFF: IFD0 com o ponteiro do EXIF; sub-IFD com DateTimeOriginal
        ifd0 = struct.pack('<H', 1) + struct.pack('<HHII', 0x8769, 4, 1, 26) + struct.pack('<I', 0)
        exif = struct.pack('<H', 1) + struct.pack('<HHII', 0x9003, 2, len(s), 44) + struct.pack('<I', 0)
        tiff = b'II*\x00' + struct.pack('<I', 8) + ifd0 + exif + s
        app1 = b'Exif\x00\x00' + tiff
        b = b[:2] + b'\xff\xe1' + struct.pack('>H', len(app1) + 2) + app1 + b[2:]
    return b


MINI = BASE / 'mini.jpg'
MINI.write_bytes(jpeg(160, 120, '#ff9500'))
os.environ['TESTE_MINIATURA'] = str(MINI)
CARTAO = BASE / 'media' / 'EOS_DIGITAL'
PIXEL = BASE / 'gvfs' / 'mtp:host=Google_Pixel_7_2A1B3C4D5E'


def montar_falsos():
    for d in (BASE / 'media', BASE / 'gvfs'):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir()
    dc = CARTAO / 'DCIM' / '100CANON'
    dc.mkdir(parents=True)
    (dc / 'IMG_0001.JPG').write_bytes(jpeg(64, 48, '#ff3b30', datetime(2025, 7, 14, 10, 30)))
    (dc / 'IMG_0002.JPG').write_bytes(jpeg(48, 64, '#34c759', datetime(2025, 8, 2, 9, 0)))
    (dc / 'MVI_0003.MOV').write_bytes(b'\x00\x00\x00\x18ftypqt  ' + b'\x00' * 200)
    (dc / 'LEIAME.TXT').write_text('não é foto')
    (dc / '.oculta.jpg').write_bytes(jpeg())
    for k, (f, t) in enumerate((('IMG_0001.JPG', 1752489000), ('IMG_0002.JPG', 1752489060),
                                ('MVI_0003.MOV', 1752489120))):
        os.utime(dc / f, (t, t))
    (BASE / 'media' / 'PENDRIVE').mkdir()          # sem DCIM: não é câmera
    cam = PIXEL / 'Armazenamento interno compartilhado' / 'DCIM' / 'Camera'
    cam.mkdir(parents=True)
    (cam / 'PXL_20250901_101010.jpg').write_bytes(jpeg(80, 60, '#5856d6'))
    open(LOG, 'w').close()
    shutil.rmtree(D.dir_dados(), ignore_errors=True)
    shutil.rmtree(BASE / 'casa' / 'Imagens', ignore_errors=True)


def log():
    return LOG.read_text() if LOG.exists() else ''


# ---------------------------------------------------------------- descoberta
@caso
def descobre_cartao_celular_iphone_e_camera():
    montar_falsos()
    ds = D.descobrir_dispositivos()
    nomes = {d.nome: d for d in ds}
    assert 'EOS DIGITAL' in nomes, nomes
    igual(nomes['EOS DIGITAL'].tipo, 'camera', 'volume EOS')
    assert 'PENDRIVE' not in nomes, 'pendrive sem DCIM não é dispositivo de fotos'
    igual(nomes['Pixel 7'].tipo, 'telefone')
    igual(nomes['Pixel 7'].origem, 'gvfs')
    igual(nomes['iPhone de Teste'].tipo, 'iphone')
    igual(nomes['iPhone de Teste'].origem, 'gio')
    assert 'Canon EOS 600D' in nomes and nomes['Canon EOS 600D'].origem == 'gphoto2'
    assert not any('MTP' in n for n in nomes), 'celular MTP já montado pelo GVFS não pode repetir pelo gphoto2'


@caso
def nomes_e_tipos_dos_hosts():
    igual(D.nome_de_host('SAMSUNG_SAMSUNG_Android_R58N123ABC', 'mtp'), 'SAMSUNG Android')
    igual(D.nome_de_host('Google_Pixel_7_2A1B3C4D5E', 'mtp'), 'Google Pixel 7')
    igual(D.nome_de_host('[usb:001,007]', 'gphoto2'), 'Câmera')
    igual(D.tipo_de_esquema('afc'), 'iphone')
    igual(D.tipo_de_volume('NIKON D3500'), 'camera')
    igual(D.tipo_de_volume('SEM_NOME'), 'cartao')
    igual(D._host('mtp:host=Google_Pixel_7_2A1B3C4D5E'), ('mtp', 'Google_Pixel_7_2A1B3C4D5E'))
    igual(D.ler_autodetect('Model  Port\n-----\nNikon DSC D3500                usb:002,004\n'),
          [('Nikon DSC D3500', 'usb:002,004')])


@caso
def iphone_do_gio_e_montado_ao_escolher():
    montar_falsos()
    d = next(x for x in D.descobrir_dispositivos() if x.tipo == 'iphone')
    igual(d.preparar(), None, 'gio mount')
    assert 'gio mount afc://00008030-000A1B2C3D4E5F60/' in log()
    itens = d.listar()
    igual([i.nome for i in itens], ['IMG_0001.JPG'])


# ---------------------------------------------------------------- lista e metadados
@caso
def lista_so_fotos_e_videos_com_metadados():
    montar_falsos()
    d = next(x for x in D.descobrir_dispositivos() if x.nome == 'EOS DIGITAL')
    itens = d.listar()
    igual([i.nome for i in itens], ['IMG_0001.JPG', 'IMG_0002.JPG', 'MVI_0003.MOV'])
    a = itens[0]
    igual(a.chave, f'IMG_0001.JPG|{a.tamanho}|1752489000')
    assert itens[2].video and not a.video
    igual(D.ler_exif(a.caminho).get('data'), datetime(2025, 7, 14, 10, 30), 'EXIF')
    # a tarefa de miniatura lê EXIF e dimensões
    s = C._SinaisMini()
    prontas = []
    s.pronta.connect(lambda k, img: prontas.append((k, img)))
    C.TarefaMini(d, a, s).run()
    APP_QT.processEvents()
    igual((a.largura, a.altura), (64, 48))
    igual(a.data, datetime(2025, 7, 14, 10, 30))
    igual(a.dimensoes, '64 × 48')
    assert prontas and not prontas[0][1].isNull()
    assert os.path.isfile(D.arquivo_miniatura(a, d.ident)), 'miniatura no cache'
    b = D.Item(a.nome, a.tamanho, a.mtime, caminho=a.caminho)
    C.TarefaMini(d, b, s).run()                         # segunda vez: do cache, com os metadados
    igual(b.data, datetime(2025, 7, 14, 10, 30))
    assert D.data_texto(datetime(2025, 3, 3, 14, 5)) == '3 de mar. de 2025 14:05'
    igual(D.tamanho_legivel(2_500_000), '2,5 MB')


@caso
def gphoto2_lista_copia_miniatura_e_apaga_de_tras_para_frente():
    montar_falsos()
    d = D.DispGphoto2('Canon EOS 600D', 'usb:001,007')
    itens = d.listar()
    igual([i.nome for i in itens], ['IMG_0101.JPG', 'IMG_0102.CR2', 'MVI_0103.MOV'])
    igual((itens[0].largura, itens[0].pasta, itens[0].numero), (5184, '/store_00010001/DCIM/100CANON', 1))
    igual(itens[0].tamanho, 2345 * 1024)
    dest = BASE / 'g.jpg'
    d.copiar(itens[0], str(dest))
    igual(dest.stat().st_size, 2345 * 1024)
    assert d.miniatura(itens[1], str(BASE / 'mini-cam.jpg'))
    d.apagar([itens[0], itens[2]])
    linhas = [ln for ln in log().splitlines() if '--delete-file' in ln]
    assert '--delete-file 3' in linhas[0] and '--delete-file 1' in linhas[1], linhas


# ---------------------------------------------------------------- importação
def cartao():
    return next(x for x in D.descobrir_dispositivos() if x.nome == 'EOS DIGITAL')


@caso
def importa_com_historico_e_sem_duplicar():
    montar_falsos()
    d = cartao()
    itens = d.listar()
    h = D.Historico()
    r = D.importar(d, itens[:2], 'imagens', h)
    igual(len(r.copiados), 2, str(r))
    destino = BASE / 'casa' / 'Imagens'
    igual(sorted(os.listdir(destino)), ['IMG_0001.JPG', 'IMG_0002.JPG'])
    igual((destino / 'IMG_0001.JPG').read_bytes(), Path(itens[0].caminho).read_bytes())
    assert not any(n.endswith('.captura-parcial') for n in os.listdir(destino))
    h2 = D.Historico()                                 # gravado em disco
    assert h2.contem(itens[0]) and not h2.contem(itens[2])
    r = D.importar(d, itens, 'imagens', h2)
    igual((len(r.copiados), len(r.pulados)), (1, 2), 'segunda vez: só o vídeo novo')
    # mesmo nome mas outro conteúdo/tamanho não é duplicata: ganha "(2)"
    outro = D.Item('IMG_0001.JPG', 10, 1, caminho=str(BASE / 'x.jpg'))
    (BASE / 'x.jpg').write_bytes(b'0123456789')
    r = D.importar(d, [outro], 'imagens', h2)
    assert os.path.basename(r.copiados[0]) == 'IMG_0001 (2).JPG', r.copiados
    # já existe no destino (mesmo nome e tamanho) e não está no histórico: pula e marca
    h3 = D.Historico(str(BASE / 'h3.json'))
    r = D.importar(d, itens[:1], 'imagens', h3)
    igual(len(r.pulados), 1)
    assert h3.contem(itens[0])


@caso
def importa_para_o_fotos_por_ano_e_mes():
    montar_falsos()
    d = cartao()
    cfg = BASE / 'casa' / '.config' / 'macbook-fotos'
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / 'config.json').write_text(json.dumps({'pastas': [str(BASE / 'outra-biblioteca')]}))
    r = D.importar(d, d.listar()[:2], 'fotos', D.Historico())
    fotos = BASE / 'casa' / 'Imagens' / 'Fotos'
    assert (fotos / '2025' / '07' / 'IMG_0001.JPG').is_file(), r.copiados
    assert (fotos / '2025' / '08' / 'IMG_0002.JPG').is_file(), r.copiados
    pastas = json.loads((cfg / 'config.json').read_text())['pastas']
    assert str(fotos) in pastas, 'o destino entra na biblioteca do Fotos (como o próprio Fotos faz)'
    shutil.rmtree(cfg)


@caso
def apagar_depois_de_importar_exige_confirmacao():
    montar_falsos()
    d = cartao()
    itens = d.listar()
    try:
        D.importar(d, itens, 'imagens', D.Historico(), apagar=True, confirmado=False)
        raise AssertionError('deveria recusar')
    except D.ConfirmacaoNecessaria:
        pass
    assert all(os.path.isfile(i.caminho) for i in itens), 'nada apagado sem confirmação'
    assert not (BASE / 'casa' / 'Imagens').exists() or not os.listdir(BASE / 'casa' / 'Imagens')
    h = D.Historico()
    D.importar(d, itens[:1], 'imagens', h)             # já importado antes
    r = D.importar(d, itens, 'imagens', h, apagar=True, confirmado=True)
    igual(len(r.apagados), 2, 'só os copiados e conferidos nesta vez')
    assert os.path.isfile(itens[0].caminho), 'o que foi pulado fica no dispositivo'
    assert not os.path.isfile(itens[1].caminho) and not os.path.isfile(itens[2].caminho)


@caso
def sem_apagar_nada_fica_no_dispositivo():
    montar_falsos()
    d = cartao()
    itens = d.listar()
    D.importar(d, itens, 'mesa', D.Historico())
    assert all(os.path.isfile(i.caminho) for i in itens)
    igual(len(os.listdir(BASE / 'casa' / 'Mesa')), 3)


# ---------------------------------------------------------------- scanner
OPCOES_TESTE = None


@caso
def scanner_lista_e_opcoes():
    global OPCOES_TESTE
    sc = D.descobrir_scanners()
    igual([s.nome for s in sc], ['frontend-tester', 'CANON Canon PIXMA MG3600'])
    igual([s.compartilhado for s in sc], [False, True])
    out = D.rodar(['scanimage', '-d', 'test:0', '-A'])[1]
    op = D.ler_opcoes(out)
    OPCOES_TESTE = op
    igual(op['modos'], ['Gray', 'Color'])
    igual(op['resolucoes'], [75, 100, 150, 200, 300, 400, 600, 1200])
    igual((op['largura'], op['altura'], op['tem_area'], op['res_padrao']), (200.0, 200.0, True, 50))
    op2 = D.ler_opcoes('    --mode Lineart|Gray|Color [Color]\n    --resolution 75|150|300|600dpi [75]\n'
                       '    -x 0..215.9mm [215.9]\n    -y 0..297.18mm [297.18]\n')
    igual(op2['resolucoes'], [75, 150, 300, 600])
    igual((op2['largura'], op2['altura']), (215.9, 297.18))


@caso
def comandos_do_scanimage():
    op = D.ler_opcoes(D.rodar(['scanimage', '-d', 'test:0', '-A'])[1])
    cmd = D.comando_scan('test:0', op, 'cor', 300, (10, 20, 50.5, 60))
    igual(cmd, ['scanimage', '-d', 'test:0', '--format=pnm', '--mode', 'Color', '--resolution', '300',
                '-l', '10', '-t', '20', '-x', '50.5', '-y', '60', '--progress'])
    prev = D.comando_scan('test:0', op, 'texto', 600, (10, 20, 50, 60), previa=True)
    assert prev[prev.index('--resolution') + 1] == '75' and prev[prev.index('-x') + 1] == '200', prev
    igual(prev[prev.index('--mode') + 1], 'Color', 'prévia sempre em cor')
    # Texto sem Lineart: cinza e limiarizado depois
    igual(D.escolher_modo(['Gray', 'Color'], 'texto'), ('Gray', True))
    igual(D.escolher_modo(['Lineart', 'Gray', 'Color'], 'texto'), ('Lineart', False))
    igual(D.escolher_modo(['24bit Color', 'Black & White', 'True Gray'], 'pb'), ('True Gray', False))
    # área fora do vidro é cortada; resolução vai para a mais próxima que o scanner aceita
    op2 = D.ler_opcoes('    --resolution 75|150|300dpi [75]\n    -x 0..100mm [100]\n    -y 0..100mm [100]\n')
    cmd = D.comando_scan('x:1', op2, 'cor', 600, (90, 90, 50, 50))
    igual(cmd[cmd.index('--resolution') + 1], '300')
    igual(cmd[cmd.index('-x') + 1], '10')
    igual(D.ler_progresso('Progress: 12.5%\rProgress: 47.0%\r'), 47.0)
    p = BASE / 'nomes'
    p.mkdir(exist_ok=True)
    (p / 'Digitalização.jpg').write_bytes(b'1')
    igual(os.path.basename(D.nome_scan(str(p), 'Digitalização', 'jpg')), 'Digitalização 1.jpg')


def imagem_com_dois_itens():
    img = QImage(400, 500, QImage.Format_RGB32)
    img.fill(QColor('#f5f5f5'))
    p = QPainter(img)
    p.fillRect(40, 50, 150, 120, QColor('#203040'))
    p.fillRect(220, 300, 140, 160, QColor('#804020'))
    p.end()
    return img


@caso
def detecta_itens_separados():
    caixas = D.detectar_itens(imagem_com_dois_itens())
    igual(len(caixas), 2, str(caixas))
    x, y, w, h = caixas[0]
    assert abs(x - 40) < 12 and abs(y - 50) < 12 and abs(w - 150) < 20 and abs(h - 120) < 20, caixas
    vazio = QImage(300, 300, QImage.Format_RGB32)
    vazio.fill(QColor('white'))
    igual(D.detectar_itens(vazio), [])


@caso
def grava_pdf_jpeg_png_e_tiff():
    img = imagem_com_dois_itens()
    pasta = str(BASE / 'scans')
    a = D.salvar_scan(img, 'pdf', pasta, 'Digitalização', 100)
    igual([os.path.basename(x) for x in a], ['Digitalização.pdf'])
    dados = Path(a[0]).read_bytes()
    assert dados.startswith(b'%PDF'), dados[:10]
    caixas = D.detectar_itens(img)
    b = D.salvar_scan(img, 'pdf', pasta, 'Itens', 100, caixas, combinar=True)
    pdf = Path(b[0]).read_bytes()
    paginas = pdf.count(b'/Type /Page\n') + pdf.count(b'/Type /Page ') + pdf.count(b'/Type /Page>') + \
        pdf.count(b'/Type/Page\n') + pdf.count(b'/Type/Page/')
    igual((len(b), paginas), (1, 2), 'combinado: um PDF de duas páginas')
    c = D.salvar_scan(img, 'pdf', pasta, 'Itens', 100, caixas, combinar=False)
    igual(len(c), 2)
    j = D.salvar_scan(img, 'jpeg', pasta, 'Foto', 300, caixas)
    igual([os.path.basename(x) for x in j], ['Foto.jpg', 'Foto 1.jpg'])
    lida = QImage(j[0])
    assert abs(lida.width() - 150) < 25, lida.width()
    assert round(lida.dotsPerMeterX() * 0.0254) == 300
    png = D.salvar_scan(img, 'png', pasta, 'Texto', 300, texto_pos=True)
    assert QImage(png[0]).allGray()
    t = D.salvar_scan(img, 'tiff', pasta, 'Tiff', 300)
    if t:
        assert Path(t[0]).read_bytes()[:2] in (b'II', b'MM')


# ---------------------------------------------------------------- janela
def janela(descobrir=True):
    j = C.Janela(descobrir=descobrir)
    j.resize(1080, 680)
    j.show()
    if descobrir:
        assert esperar(lambda: j.disps and j.scanners and not j.trabalhos), 'descoberta'
    return j


@caso
def janela_monta_lateral_e_grade():
    montar_falsos()
    j = janela()
    igual(j.windowTitle(), 'Captura de Imagem')
    textos = [j.lateral.item(k).text() for k in range(j.lateral.count())]
    assert textos[0] == 'Dispositivos' and 'Compartilhados' in textos, textos
    assert textos.index('CANON Canon PIXMA MG3600') > textos.index('Compartilhados')
    for n in ('EOS DIGITAL', 'Pixel 7', 'iPhone de Teste', 'Canon EOS 600D', 'frontend-tester'):
        assert n in textos, (n, textos)
    assert esperar(lambda: j.paginas.currentWidget() is j.p_midia), 'escolhe o primeiro e lista'
    igual(j.atual.nome, 'EOS DIGITAL')
    igual(len(j.grade.itens), 3)
    assert esperar(lambda: len(j.pixmaps) >= 2), 'miniaturas'
    j.grade.grab()
    igual([j.lista.headerItem().text(k) for k in range(6)], ['', 'Nome', 'Data', 'Tamanho', 'Dimensões', 'Tipo'])
    j.mudar_vista(1)
    j.lista.grab()
    igual(j.vistas.currentWidget(), j.lista)
    assert not j.w_tam.isVisible(), 'o controle de tamanho é só dos ícones'
    j.mudar_vista(0)
    j.mudar_tam(200)
    igual(j.grade.tam, 200)
    igual(json.load(open(C.ARQ_CFG))['tam'], 200)
    igual([j.c_destino.itemText(k) for k in range(j.c_destino.count()) if j.c_destino.itemText(k)],
          ['Imagens', 'Fotos', 'Mesa', 'Outra…'])
    assert not j.ch_apagar.isChecked(), 'Apagar após importar começa desligado'
    assert not j.b_importar.isEnabled() and j.b_tudo.isEnabled()
    j.close()


@caso
def janela_importa_e_marca_em_verde():
    montar_falsos()
    j = janela()
    assert esperar(lambda: j.paginas.currentWidget() is j.p_midia)
    j.selecionar([0, 1])
    igual(j.b_importar.text(), 'Importar 2')
    j.importar(False)
    assert esperar(lambda: j.importando is None and j.ultimo_resultado is not None), 'importação'
    igual(len(j.ultimo_resultado.copiados), 2)
    assert j.importado(j.itens[0]) and not j.importado(j.itens[2])
    assert j.l_sub.text().startswith('2 importados'), j.l_sub.text()
    j._atualizar_sub()
    assert '2 já importados' in j.l_sub.text(), j.l_sub.text()
    j.grade.grab()
    # Importar Tudo pula os dois já importados
    j.importar(True)
    assert esperar(lambda: j.importando is None and len(j.ultimo_resultado.pulados) == 2)
    igual(len(j.ultimo_resultado.copiados), 1)
    j.close()


@caso
def janela_apagar_pede_confirmacao():
    montar_falsos()
    j = janela()
    assert esperar(lambda: j.paginas.currentWidget() is j.p_midia)
    perguntas = []
    j.perguntar = lambda t, x, b: (perguntas.append(t), False)[1]
    j.ch_apagar.setChecked(True)
    igual(j.importar(True), None, 'cancelado')
    igual(len(perguntas), 1)
    assert 'Apagar 3 itens de “EOS DIGITAL”' in perguntas[0], perguntas
    assert all(os.path.isfile(i.caminho) for i in j.itens), 'cancelou: nada apagado'
    assert not (BASE / 'casa' / 'Imagens').exists(), 'cancelou: nada importado'
    j.perguntar = lambda t, x, b: True
    j.importar(True)
    assert esperar(lambda: j.importando is None and j.ultimo_resultado is not None)
    igual(len(j.ultimo_resultado.apagados), 3)
    assert esperar(lambda: j.paginas.currentWidget() is j.vazio), 'dispositivo ficou vazio'
    igual(j.vazio.titulo, 'Nenhuma foto ou vídeo')
    j.close()


@caso
def janela_importa_para_fotos_e_abre_o_fotos():
    montar_falsos()
    j = janela()
    assert esperar(lambda: j.paginas.currentWidget() is j.p_midia)
    j.c_destino.setCurrentIndex(j.c_destino.findData('fotos'))
    j.importar(True)
    assert esperar(lambda: j.importando is None and j.ultimo_resultado is not None)
    assert ['macbook-fotos'] in j.comandos, j.comandos
    j.close()


@caso
def janela_estado_vazio_e_conectar_depois():
    montar_falsos()
    shutil.rmtree(BASE / 'media')
    (BASE / 'media').mkdir()
    shutil.rmtree(BASE / 'gvfs')
    (BASE / 'gvfs').mkdir()
    # gio, gphoto2 e scanimage falsos que não acham nada (nunca os de verdade do sistema)
    escondidos = []
    for n in ('gio', 'gphoto2', 'scanimage'):
        (FALSOS / n).rename(FALSOS / (n + '.off'))
        stub(n, CABECALHO + 'sys.exit(0)\n')
        escondidos.append(n)
    try:
        j = janela(descobrir=False)
        j.atualizar_dispositivos(scanners=True)
        assert esperar(lambda: not j.trabalhos)
        igual(j.vazio.titulo, 'Nenhum dispositivo conectado')
        igual(j.paginas.currentWidget(), j.vazio)
        textos = [j.lateral.item(k).text() for k in range(j.lateral.count())]
        igual(textos, ['Dispositivos', 'Nenhum dispositivo'])
        j.grab()
        assert str(BASE / 'media') in j.vigia.directories(), j.vigia.directories()
        # conectar um cartão: o vigia percebe sozinho (sem varrer sem parar)
        dc = BASE / 'media' / 'SD_CARD' / 'DCIM' / '100MEDIA'
        dc.mkdir(parents=True)
        (dc / 'DSC_0001.JPG').write_bytes(jpeg())
        assert esperar(lambda: j.atual is not None and j.atual.nome == 'SD CARD', 6), 'hot-plug'
        assert esperar(lambda: j.paginas.currentWidget() is j.p_midia)
        igual(j.atual.tipo, 'cartao')
        shutil.rmtree(BASE / 'media' / 'SD_CARD')
        assert esperar(lambda: j.atual is None, 6), 'desconectar'
        igual(j.vazio.titulo, 'Nenhum dispositivo conectado')
        j.close()
    finally:
        for n in escondidos:
            (FALSOS / (n + '.off')).replace(FALSOS / n)


@caso
def janela_scanner_visualiza_e_digitaliza_pdf():
    montar_falsos()
    j = janela()
    sc = next(d for d in j.scanners if d.dispositivo == 'test:0')
    j.escolher(sc)
    assert esperar(lambda: j.paginas.currentWidget() is j.scanner), 'opções do scanner'
    p = j.scanner
    igual([p.c_tipo.itemText(k) for k in range(p.c_tipo.count())], ['Cor', 'Preto e Branco', 'Texto'])
    igual([p.c_fmt.itemText(k) for k in range(p.c_fmt.count())], ['JPEG', 'PNG', 'PDF', 'TIFF'])
    igual(p.c_res.currentData(), 300)
    p.visualizar()
    assert esperar(lambda: p.proc is None and not p.area.previa.isNull(), 15), p.l_status.text()
    assert '-d test:0' in log() and '--resolution 75' in log()
    p.ch_detectar.setChecked(True)
    igual(len(p.area.itens), 2, 'dois itens no vidro')
    p.area.grab()
    p.c_fmt.setCurrentIndex(p.c_fmt.findData('pdf'))
    p.c_res.setCurrentIndex(p.c_res.findData(100))
    p.digitalizar()
    assert esperar(lambda: p.proc is None and p.ultimos, 30), p.l_status.text()
    igual(len(p.ultimos), 1)
    assert p.ultimos[0].endswith('Digitalização.pdf') and os.path.dirname(p.ultimos[0]) == D.pasta_imagens()
    assert Path(p.ultimos[0]).read_bytes().startswith(b'%PDF')
    # seleção de área (sem detectar): o comando leva a área em mm
    p.ch_detectar.setChecked(False)
    p.area.sel = C.QRectF(10, 20, 50, 60)
    cmd = p.comando()
    igual(cmd[cmd.index('-l') + 1:cmd.index('-l') + 8], ['10', '-t', '20', '-x', '50', '-y', '60'])
    p.c_fmt.setCurrentIndex(p.c_fmt.findData('jpeg'))
    p.c_dest.setCurrentIndex(p.c_dest.findData('previa'))
    p.digitalizar()
    assert esperar(lambda: p.proc is None and p.ultimos and p.ultimos[0].endswith('.jpg'), 30)
    assert ['macbook-previa'] + p.ultimos in j.comandos
    j.close()


@caso
def janela_escura_e_nome_da_marca():
    os.environ['MACBOOK_APARENCIA'] = 'escuro'
    try:
        montar_falsos()
        j = janela()
        assert j.cores.escuro
        assert esperar(lambda: j.paginas.currentWidget() is j.p_midia)
        j.grab()
        j.close()
    finally:
        os.environ['MACBOOK_APARENCIA'] = 'claro'
    pasta = BASE / 'marca-apple'
    pasta.mkdir(exist_ok=True)
    (pasta / 'nomes').write_text('capturaimagem=Captura de Imagem\nfinder=Finder\n')
    os.environ['POMAR_MARCA_DIR'] = str(pasta)
    try:
        if C.marca:
            C.marca.limpar_cache()
        igual(C.nome_app(), 'Captura de Imagem')
        assert C.texto_mostrar().endswith('Finder'), C.texto_mostrar()
    finally:
        os.environ.pop('POMAR_MARCA_DIR')
        if C.marca:
            C.marca.limpar_cache()


@caso
def nada_de_hardware_de_verdade():
    for prog in ('gphoto2', 'gio', 'scanimage', 'idevice_id', 'ifuse', 'ffmpeg', 'ffprobe', 'fusermount', 'umount'):
        assert shutil.which(prog) == str(FALSOS / prog), f'{prog} não é o falso: {shutil.which(prog)}'
    txt = log()
    for proibido in ('v4l2', '/dev/video', 'ffmpeg -f v4l2', 'ifuse', '--capture-image', '--set-config'):
        assert proibido not in txt, f'chamou {proibido}: {txt}'
    # só os falsos foram chamados: todo programa externo está no PATH falso
    for ln in txt.splitlines():
        assert (FALSOS / ln.split()[0]).exists(), ln


def main():
    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    captura de imagem: {c.__name__.replace("_", " ")}')
        except Exception as e:      # noqa: BLE001
            print(f'FALHA captura de imagem: {c.__name__.replace("_", " ")}\n        → {e}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Captura de Imagem: {ok}/{len(sel)} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == len(sel) else 1


if __name__ == '__main__':
    sys.exit(main())

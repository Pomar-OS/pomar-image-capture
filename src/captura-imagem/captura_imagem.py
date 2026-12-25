#!/usr/bin/env python3
"""Captura de Imagem: o app Captura de Imagem do macOS (Sequoia/Tahoe) para o Pomar OS.

- Barra lateral: Dispositivos (câmeras, iPhone, celulares, cartões com DCIM, scanners USB) e Compartilhados
  (scanners de rede). Detecta o que é conectado sem varrer sem parar: QFileSystemWatcher nas montagens
  (/run/user/<uid>/gvfs, /media) e no /dev/bus/usb.
- Fotos e vídeos do dispositivo em ícones (com o controle de tamanho) ou em lista (nome, data, tamanho, dimensões);
  "Importar para:" (Imagens, Fotos, Mesa, Outra…), Importar / Importar Tudo, progresso, e a marca verde no que já
  foi importado (nome + tamanho + data). "Apagar após importar" começa desligado e pede confirmação; fora isso
  nada é apagado do dispositivo.
- Scanner: Visualizar (prévia), seleção da área, Tipo (Cor / Preto e Branco / Texto), resolução, formato (JPEG, PNG,
  PDF, TIFF), destino e Detectar Itens Separados, pelo scanimage (SANE).
O motor fica em captura_dados.py. Claro/escuro seguem ~/.config/macbook-aparencia (ou MACBOOK_APARENCIA).
"""
import json
import os
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(AQUI, '..', 'comum'), '/usr/local/share/pomar/captura-imagem', AQUI):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import captura_dados as D            # noqa: E402

try:
    import marca                     # comum/marca.py: nomes da marca ativa
except ImportError:
    marca = None

from PyQt5.QtCore import (QEvent, QFileSystemWatcher, QObject, QPointF, QProcess, QProcessEnvironment,  # noqa
                          QRect, QRectF, QRunnable, QSize, QThread, QThreadPool, QTimer, Qt, pyqtSignal)
from PyQt5.QtGui import (QColor, QFont, QFontMetricsF, QIcon, QImage, QImageReader, QKeySequence,  # noqa
                         QPainter, QPainterPath, QPalette, QPen, QPixmap)
from PyQt5.QtWidgets import (QAbstractItemView, QAbstractScrollArea, QAction, QApplication, QCheckBox,  # noqa
                             QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QProgressBar, QPushButton,
                             QSlider, QSplitter, QStackedWidget, QStyle, QStyledItemDelegate, QToolButton,
                             QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

__version__ = '1.0.0'
CFG_DIR = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
APARENCIA = os.path.join(CFG_DIR, 'macbook-aparencia')
ARQ_CFG = os.path.join(CFG_DIR, 'macbook-captura-imagem.json')
AZUL = QColor('#0a84ff')
VERDE = QColor('#34c759')
PAPEL = Qt.UserRole
TAM_MIN, TAM_MAX = 64, 260
DESTINOS = (('imagens', 'Imagens', 'pasta'), ('fotos', 'Fotos', 'fotos'), ('mesa', 'Mesa', 'mesa'))
DESTINOS_SCAN = (('imagens', 'Imagens', 'pasta'), ('documentos', 'Documentos', 'pasta'), ('mesa', 'Mesa', 'mesa'),
                 ('previa', 'Pré-Visualização', 'previa'))
TIPOS_SCAN = (('cor', 'Cor'), ('pb', 'Preto e Branco'), ('texto', 'Texto'))


def nome_app():
    return marca.nome('capturaimagem', 'Captura de Imagem') if marca else 'Captura de Imagem'


def texto_mostrar():
    """'Mostrar nos Arquivos' / 'Mostrar no Finder' (a contração vem do pacote de marca)."""
    if marca:
        try:
            return marca.texto('Mostrar {no:finder}')
        except Exception:      # noqa: BLE001
            pass
    return 'Mostrar nos Arquivos'


# ---------------------------------------------------------------- aparência
def tema_escuro():
    v = os.environ.get('MACBOOK_APARENCIA', '').strip()
    if v in ('claro', 'escuro'):
        return v == 'escuro'
    try:
        with open(APARENCIA) as f:
            return f.read().strip() == 'escuro'
    except OSError:
        app = QApplication.instance()
        return bool(app) and app.palette().color(QPalette.Window).lightness() < 128


class Cores:
    def __init__(self, escuro):
        self.escuro = escuro
        h = QColor
        if escuro:
            self.fundo, self.lateral, self.barra = h('#1e1e1e'), h('#2b2a2d'), h('#262528')
            self.texto, self.sub, self.fraco = h('#f2f2f4'), h('#98989d'), h('#5c5c60')
            self.linha, self.sel, self.campo = h(255, 255, 255, 24), h(255, 255, 255, 34), h('#3a393c')
            self.hover, self.vazio = h(255, 255, 255, 22), h('#323134')
            self.alt, self.cartao, self.trilho = h(255, 255, 255, 8), h('#2a2a2c'), h('#48484a')
        else:
            self.fundo, self.lateral, self.barra = h('#ffffff'), h('#e9e7ea'), h('#f6f5f7')
            self.texto, self.sub, self.fraco = h('#1c1c1e'), h('#86868b'), h('#c7c7cc')
            self.linha, self.sel, self.campo = h(0, 0, 0, 22), h(0, 0, 0, 26), h('#ffffff')
            self.hover, self.vazio = h(0, 0, 0, 14), h('#ececee')
            self.alt, self.cartao, self.trilho = h('#f4f4f6'), h('#f2f2f4'), h('#d1d1d6')


def css(c):
    return f'rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})'


def paleta(escuro):
    c = Cores(escuro)
    p = QPalette()
    for papel, cor in ((QPalette.Window, c.fundo), (QPalette.WindowText, c.texto), (QPalette.Text, c.texto),
                       (QPalette.Base, QColor('#2a2a2c') if escuro else QColor('#ffffff')),
                       (QPalette.AlternateBase, c.alt), (QPalette.Button, c.campo), (QPalette.ButtonText, c.texto),
                       (QPalette.Highlight, AZUL), (QPalette.HighlightedText, QColor('#ffffff')),
                       (QPalette.ToolTipBase, c.cartao), (QPalette.ToolTipText, c.texto),
                       (QPalette.PlaceholderText, c.sub)):
        p.setColor(papel, cor)
    p.setColor(QPalette.Disabled, QPalette.Text, c.sub)
    p.setColor(QPalette.Disabled, QPalette.WindowText, c.sub)
    p.setColor(QPalette.Disabled, QPalette.ButtonText, c.fraco)
    return p


def fonte(px, peso=QFont.Normal):
    f = QFont()
    f.setPixelSize(max(1, int(px)))
    f.setWeight(peso)
    return f


def css_formularios(escuro):
    fundo, campo, borda = ('#2c2c2e', '#3a3a3c', 'rgba(255,255,255,0.10)') if escuro else \
        ('#f5f5f7', '#ffffff', 'rgba(0,0,0,0.14)')
    texto, sub, botao = ('#f5f5f7', '#98989d', '#4a4a4d') if escuro else ('#1c1c1e', '#86868b', '#ffffff')
    return f"""
        QDialog, QMessageBox {{ background: {fundo}; }}
        QMessageBox QLabel {{ color: {texto}; font-size: 13px; }}
        QDialog QLineEdit {{ background: {campo}; color: {texto}; border: 1px solid {borda}; border-radius: 6px;
            padding: 4px 8px; }}
        QDialog QPushButton, QMessageBox QPushButton {{ background: {botao}; color: {texto}; border: 1px solid {borda};
            border-radius: 6px; padding: 4px 14px; min-height: 18px; min-width: 64px; }}
        QDialog QPushButton:default, QMessageBox QPushButton:default {{ background: #0a84ff; color: white;
            border: none; }}
        QDialog QLabel {{ color: {sub}; }}
    """


def chevron(cor, arq):
    """As setinhas ⌃⌄ do botão de menu do Mac, gravadas num PNG para a folha de estilo."""
    pm = QPixmap(20, 28)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(cor, 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(QPointF(6, 11), QPointF(10, 7), QPointF(14, 11))
    p.drawPolyline(QPointF(6, 17), QPointF(10, 21), QPointF(14, 17))
    p.end()
    pm.save(arq, 'PNG')
    return arq


# ---------------------------------------------------------------- símbolos desenhados (estilo SF Symbols)
def simbolo(p, nome, r, cor, larg=1.6):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(cor, larg, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    c, s = r.center(), min(r.width(), r.height())
    x0, y0 = c.x() - s / 2, c.y() - s / 2

    def P(a, b):
        return QPointF(x0 + a * s, y0 + b * s)

    def R(a, b, cc, d):
        return QRectF(P(a, b), P(cc, d))
    if nome == 'lateral':
        p.drawRoundedRect(R(0.08, 0.18, 0.92, 0.82), s * 0.1, s * 0.1)
        p.drawLine(P(0.36, 0.18), P(0.36, 0.82))
    elif nome == 'grade':
        for a, b in ((0.12, 0.12), (0.56, 0.12), (0.12, 0.56), (0.56, 0.56)):
            p.drawRoundedRect(QRectF(P(a, b), P(a + 0.32, b + 0.32)), s * 0.05, s * 0.05)
    elif nome == 'lista':
        for y in (0.24, 0.5, 0.76):
            p.drawLine(P(0.34, y), P(0.9, y))
            p.setBrush(cor)
            p.drawEllipse(P(0.14, y), s * 0.045, s * 0.045)
            p.setBrush(Qt.NoBrush)
    elif nome == 'iphone':
        p.drawRoundedRect(R(0.28, 0.06, 0.72, 0.94), s * 0.1, s * 0.1)
        p.setPen(QPen(cor, larg * 1.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(P(0.44, 0.15), P(0.56, 0.15))
    elif nome == 'telefone':
        p.drawRoundedRect(R(0.28, 0.06, 0.72, 0.94), s * 0.07, s * 0.07)
        p.setBrush(cor)
        p.drawEllipse(P(0.5, 0.13), s * 0.025, s * 0.025)
    elif nome == 'camera':
        path = QPainterPath(P(0.08, 0.32))
        path.lineTo(P(0.08, 0.82))
        path.lineTo(P(0.92, 0.82))
        path.lineTo(P(0.92, 0.32))
        path.lineTo(P(0.7, 0.32))
        path.lineTo(P(0.62, 0.2))
        path.lineTo(P(0.38, 0.2))
        path.lineTo(P(0.3, 0.32))
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(P(0.5, 0.56), s * 0.16, s * 0.16)
    elif nome == 'cartao':
        path = QPainterPath(P(0.24, 0.08))
        path.lineTo(P(0.62, 0.08))
        path.lineTo(P(0.78, 0.24))
        path.lineTo(P(0.78, 0.92))
        path.lineTo(P(0.24, 0.92))
        path.closeSubpath()
        p.drawPath(path)
        for x in (0.38, 0.5, 0.62):
            p.drawLine(P(x, 0.16 if x < 0.6 else 0.22), P(x, 0.3))
    elif nome in ('scanner', 'scanner_rede'):
        p.drawRoundedRect(R(0.06, 0.42, 0.94, 0.8), s * 0.06, s * 0.06)
        p.drawLine(P(0.12, 0.42), P(0.3, 0.22))
        p.drawLine(P(0.3, 0.22), P(0.88, 0.22))
        p.drawLine(P(0.18, 0.62), P(0.6, 0.62))
        if nome == 'scanner_rede':
            p.setBrush(cor)
            p.drawEllipse(P(0.78, 0.62), s * 0.04, s * 0.04)
    elif nome == 'ejetar':
        p.setBrush(cor)
        path = QPainterPath(P(0.5, 0.16))
        path.lineTo(P(0.84, 0.56))
        path.lineTo(P(0.16, 0.56))
        path.closeSubpath()
        p.drawPath(path)
        p.drawRoundedRect(R(0.16, 0.7, 0.84, 0.82), s * 0.02, s * 0.02)
    elif nome == 'pasta':
        path = QPainterPath(P(0.1, 0.3))
        path.lineTo(P(0.1, 0.8))
        path.lineTo(P(0.9, 0.8))
        path.lineTo(P(0.9, 0.34))
        path.lineTo(P(0.5, 0.34))
        path.lineTo(P(0.42, 0.22))
        path.lineTo(P(0.12, 0.22))
        path.closeSubpath()
        p.drawPath(path)
    elif nome == 'mesa':
        p.drawRoundedRect(R(0.08, 0.18, 0.92, 0.7), s * 0.06, s * 0.06)
        p.drawLine(P(0.36, 0.86), P(0.64, 0.86))
        p.drawLine(P(0.5, 0.7), P(0.5, 0.86))
    elif nome == 'previa':
        p.drawRoundedRect(R(0.14, 0.1, 0.86, 0.9), s * 0.08, s * 0.08)
        p.drawEllipse(P(0.36, 0.34), s * 0.07, s * 0.07)
        path = QPainterPath(P(0.14, 0.78))
        path.lineTo(P(0.42, 0.52))
        path.lineTo(P(0.58, 0.66))
        path.lineTo(P(0.68, 0.56))
        path.lineTo(P(0.86, 0.74))
        p.drawPath(path)
    elif nome == 'fotos':
        # a flor do Fotos, em pétalas coloridas
        import math
        p.setPen(Qt.NoPen)
        for k, hx in enumerate(('#ff9f0a', '#ffd60a', '#30d158', '#64d2ff', '#0a84ff', '#bf5af2', '#ff375f',
                                '#ff453a')):
            a = math.radians(k * 45)
            cor_p = QColor(hx)
            cor_p.setAlpha(215)
            p.setBrush(cor_p)
            ctr = QPointF(c.x() + 0.2 * s * math.cos(a), c.y() + 0.2 * s * math.sin(a))
            p.save()
            p.translate(ctr)
            p.rotate(k * 45)
            p.drawRoundedRect(QRectF(-0.2 * s, -0.11 * s, 0.4 * s, 0.22 * s), 0.11 * s, 0.11 * s)
            p.restore()
    elif nome == 'foto':
        p.drawRoundedRect(R(0.1, 0.18, 0.9, 0.82), s * 0.08, s * 0.08)
        p.drawEllipse(P(0.34, 0.38), s * 0.06, s * 0.06)
        path = QPainterPath(P(0.1, 0.72))
        path.lineTo(P(0.38, 0.5))
        path.lineTo(P(0.56, 0.64))
        path.lineTo(P(0.68, 0.54))
        path.lineTo(P(0.9, 0.7))
        p.drawPath(path)
    elif nome == 'video':
        p.setBrush(cor)
        p.drawRoundedRect(R(0.06, 0.28, 0.64, 0.72), s * 0.08, s * 0.08)
        path = QPainterPath(P(0.68, 0.44))
        path.lineTo(P(0.94, 0.3))
        path.lineTo(P(0.94, 0.7))
        path.lineTo(P(0.68, 0.56))
        path.closeSubpath()
        p.drawPath(path)
    elif nome == 'check':
        p.drawPolyline(P(0.24, 0.52), P(0.42, 0.7), P(0.76, 0.32))
    elif nome == 'conectar':
        # câmera e celular ligados por um cabo (estado vazio)
        p.drawRoundedRect(R(0.06, 0.34, 0.6, 0.8), s * 0.06, s * 0.06)
        p.drawEllipse(P(0.33, 0.57), s * 0.12, s * 0.12)
        p.drawLine(P(0.16, 0.34), P(0.22, 0.26))
        p.drawLine(P(0.22, 0.26), P(0.4, 0.26))
        p.drawLine(P(0.4, 0.26), P(0.46, 0.34))
        p.drawRoundedRect(R(0.72, 0.2, 0.94, 0.66), s * 0.05, s * 0.05)
        path = QPainterPath(P(0.83, 0.66))
        path.cubicTo(P(0.83, 0.94), P(0.33, 0.96), P(0.33, 0.8))
        p.drawPath(path)
    p.restore()


def icone(nome, cor, tam=16, larg=1.4):
    pm = QPixmap(tam * 2, tam * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    simbolo(p, nome, QRectF(1, 1, tam - 2, tam - 2), cor, larg)
    p.end()
    return QIcon(pm)


def selo_verde(p, centro, d):
    """A marca verde de 'já importado'."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(255, 255, 255), max(1.2, d * 0.08)))
    p.setBrush(VERDE)
    p.drawEllipse(centro, d / 2, d / 2)
    simbolo(p, 'check', QRectF(centro.x() - d / 2, centro.y() - d / 2, d, d), QColor('white'), max(1.4, d * 0.12))
    p.restore()


def simbolo_disp(d):
    if d.tipo == 'scanner':
        return 'scanner_rede' if d.compartilhado else 'scanner'
    return {'iphone': 'iphone', 'telefone': 'telefone', 'cartao': 'cartao'}.get(d.tipo, 'camera')


# ---------------------------------------------------------------- controles
class Botao(QToolButton):
    """Botão da barra do Mac: só o símbolo, fundo arredondado ao passar o mouse."""

    def __init__(self, nome, dica, acao=None, tam=30, sim=17, pai=None):
        super().__init__(pai)
        self.nome, self.sim = nome, sim
        self.cores = Cores(False)
        self.setToolTip(dica)
        self.setFixedSize(tam, tam)
        self.setAutoRaise(True)
        if acao:
            self.clicked.connect(acao)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.cores
        if self.isEnabled() and (self.underMouse() or self.isDown()):
            p.setPen(Qt.NoPen)
            p.setBrush(c.hover)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7, 7)
        cor = QColor(c.texto if self.isEnabled() else c.fraco)
        cor.setAlpha(205 if self.isEnabled() else 255)
        r = QRectF(0, 0, self.sim, self.sim)
        r.moveCenter(QRectF(self.rect()).center())
        simbolo(p, self.nome, r, cor, 1.5)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


_FUSION = {}


def fusion():
    """O Fusion segue a folha de estilo à risca; o Kvantum apaga o texto das listas dos menus de escolha."""
    if 's' not in _FUSION:
        from PyQt5.QtWidgets import QStyleFactory
        _FUSION['s'] = QStyleFactory.create('Fusion')
    return _FUSION['s']


class Escolha(QComboBox):
    """Botão de menu do Mac (popup) com as setinhas ⌃⌄."""

    def __init__(self, pai=None):
        super().__init__(pai)
        if fusion():
            self.setStyle(fusion())
            self.view().setStyle(fusion())


def _cores_de(w):
    j = w.window()
    return getattr(j, 'cores', None) or Cores(tema_escuro())


class Fundo(QWidget):
    """Fundo pintado à mão (o Kvantum ignora o fundo vindo de folha de estilo); `bordas`: 'cima', 'baixo', 'esq'."""

    def __init__(self, papel='fundo', bordas=(), pai=None):
        super().__init__(pai)
        self.papel, self.bordas = papel, bordas

    def paintEvent(self, _):
        p = QPainter(self)
        c = _cores_de(self)
        p.fillRect(self.rect(), getattr(c, self.papel))
        p.setPen(QPen(c.linha, 1))
        r = self.rect()
        if 'cima' in self.bordas:
            p.drawLine(r.topLeft(), r.topRight())
        if 'baixo' in self.bordas:
            p.drawLine(r.bottomLeft(), r.bottomRight())
        if 'esq' in self.bordas:
            p.drawLine(r.topLeft(), r.bottomLeft())


class Rotulo(QLabel):
    """Texto pintado à mão com a cor do tema (o Kvantum apaga a cor dos QLabel sobre fundos pintados)."""

    def __init__(self, texto='', papel='texto', px=13, peso=QFont.Normal, pai=None):
        super().__init__(texto, pai)
        self.papel = papel
        self.setFont(fonte(px, peso))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(self.font())
        p.setPen(getattr(_cores_de(self), self.papel))
        r = self.contentsRect()
        if self.wordWrap():
            p.drawText(r, int(self.alignment()) | Qt.TextWordWrap, self.text())
        else:
            p.drawText(r, int(self.alignment()) | Qt.AlignVCenter,
                       QFontMetricsF(self.font()).elidedText(self.text(), Qt.ElideRight, r.width()))


class Caixa(QCheckBox):
    """Caixa de seleção do Mac, pintada à mão (o Kvantum apaga a caixa e o texto no tema claro)."""

    def __init__(self, texto, pai=None):
        super().__init__(texto, pai)
        self.setFont(fonte(13))
        self.setCursor(Qt.ArrowCursor)

    def sizeHint(self):
        return QSize(int(QFontMetricsF(self.font()).horizontalAdvance(self.text())) + 28, 22)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = _cores_de(self)
        ativo = self.isEnabled()
        caixa = QRectF(1.5, (self.height() - 16) / 2 + 0.5, 15, 15)
        if self.isChecked():
            cor = QColor(AZUL)
            if not ativo:
                cor.setAlpha(110)
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawRoundedRect(caixa, 4, 4)
            simbolo(p, 'check', caixa.adjusted(1, 1, -1, -1), QColor('white'), 1.9)
        else:
            p.setPen(QPen(QColor(255, 255, 255, 60) if c.escuro else QColor(0, 0, 0, 70), 1))
            p.setBrush(QColor('#3a3a3c') if c.escuro else QColor('#ffffff'))
            p.drawRoundedRect(caixa, 4, 4)
        p.setFont(self.font())
        p.setPen(c.texto if ativo else c.sub)
        p.drawText(QRectF(24, 0, self.width() - 24, self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text())


class Divisor(QSplitter):
    """Divisor com a linha fina do Mac (o Kvantum ignora a cor da alça na folha de estilo)."""

    def createHandle(self):
        from PyQt5.QtWidgets import QSplitterHandle

        class Alca(QSplitterHandle):
            def paintEvent(self, _):
                p = QPainter(self)
                c = _cores_de(self)
                p.fillRect(self.rect(), c.fundo)
                p.fillRect(self.rect(), c.linha)
        return Alca(self.orientation(), self)


class Segmentos(QWidget):
    """Controle segmentado do Mac (ícones | lista)."""
    mudou = pyqtSignal(int)

    def __init__(self, nomes, dicas, pai=None):
        super().__init__(pai)
        self.nomes, self.dicas, self.atual = nomes, dicas, 0
        self.cores = Cores(False)
        self.setFixedSize(36 * len(nomes) + 4, 28)
        self.setToolTip(' | '.join(dicas))

    def definir(self, i):
        if i != self.atual:
            self.atual = i
            self.update()

    def mousePressEvent(self, e):
        i = min(len(self.nomes) - 1, max(0, int((e.x() - 2) // 36)))
        if i != self.atual:
            self.atual = i
            self.update()
            self.mudou.emit(i)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.cores
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 20) if c.escuro else QColor(0, 0, 0, 14))
        p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        for k, n in enumerate(self.nomes):
            r = QRectF(2 + 36 * k, 2, 36, 24)
            if k == self.atual:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor('#636366') if c.escuro else QColor('#ffffff'))
                p.drawRoundedRect(r, 6, 6)
            sr = QRectF(0, 0, 16, 16)
            sr.moveCenter(r.center())
            cor = QColor(c.texto)
            cor.setAlpha(230 if k == self.atual else 170)
            simbolo(p, n, sr, cor, 1.4)


class Spinner(QWidget):
    def __init__(self, pai=None, tam=28):
        super().__init__(pai)
        self.setFixedSize(tam, tam)
        self.k = 0
        self.cor = QColor('#86868b')
        self.t = QTimer(self, interval=80)
        self.t.timeout.connect(self._passo)

    def _passo(self):
        self.k = (self.k + 1) % 12
        self.update()

    def showEvent(self, e):
        self.t.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.t.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        s = self.width() / 2
        for i in range(12):
            cor = QColor(self.cor)
            cor.setAlphaF(0.15 + 0.85 * (((i - self.k) % 12) / 11.0))
            p.setPen(QPen(cor, max(2.0, s * 0.16), Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(0, -s * 0.5), QPointF(0, -s * 0.92))
            p.rotate(30)


class PaginaVazia(QWidget):
    """Estado vazio do Mac: símbolo grande e claro, título e explicação; botão opcional."""
    acionado = pyqtSignal()

    def __init__(self, pai=None):
        super().__init__(pai)
        self.cores = Cores(False)
        self.sim, self.titulo, self.texto = 'conectar', '', ''
        self.girando = False
        v = QVBoxLayout(self)
        v.addStretch(1)
        self.espaco = QWidget()
        self.espaco.setFixedHeight(150)
        v.addWidget(self.espaco)
        self.spinner = Spinner(self, 26)
        v.addWidget(self.spinner, 0, Qt.AlignHCenter)
        self.b = QPushButton('Tentar de Novo')
        self.b.setObjectName('texto')
        self.b.clicked.connect(self.acionado)
        v.addSpacing(10)
        v.addWidget(self.b, 0, Qt.AlignHCenter)
        v.addStretch(1)

    def definir(self, sim, titulo, texto='', botao=None, girando=False):
        self.sim, self.titulo, self.texto, self.girando = sim, titulo, texto, girando
        self.b.setVisible(bool(botao))
        if botao:
            self.b.setText(botao)
        self.spinner.setVisible(girando)
        self.spinner.cor = self.cores.sub
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        c = self.cores
        p.fillRect(self.rect(), c.fundo)
        topo = self.espaco.geometry().top()
        if self.sim and not self.girando:
            cor = QColor(c.sub)
            cor.setAlpha(150)
            simbolo(p, self.sim, QRectF(self.width() / 2 - 34, topo, 68, 68), cor, 2.2)
        y = topo + (84 if not self.girando else 20)
        p.setPen(c.texto)
        p.setFont(fonte(17, QFont.DemiBold))
        p.drawText(QRectF(20, y, self.width() - 40, 26), Qt.AlignCenter, self.titulo)
        if self.texto:
            p.setPen(c.sub)
            p.setFont(fonte(13))
            p.drawText(QRectF(self.width() / 2 - 210, y + 30, 420, 48), Qt.AlignHCenter | Qt.TextWordWrap,
                       self.texto)


# ---------------------------------------------------------------- trabalho em segundo plano
class Trabalho(QThread):
    """Roda fn(progresso, cancelado) fora da tela. Sinais: andou(feito, total, nome), pronto(resultado), falhou(msg)."""
    andou = pyqtSignal(int, int, str)
    pronto = pyqtSignal(object)
    falhou = pyqtSignal(str)

    def __init__(self, fn, pai=None):
        super().__init__(pai)
        self.fn = fn
        self.parar = False

    def run(self):
        try:
            r = self.fn(lambda a, b, n='': self.andou.emit(a, b, n), lambda: self.parar)
        except Exception as e:          # noqa: BLE001
            self.falhou.emit(str(e) or type(e).__name__)
            return
        self.pronto.emit(r)


class _SinaisMini(QObject):
    pronta = pyqtSignal(str, object)       # chave, QImage


class TarefaMini(QRunnable):
    """Miniatura (e data do EXIF, dimensões, duração) de um item; grava no cache para as próximas vezes."""

    def __init__(self, disp, item, sinais):
        super().__init__()
        self.disp, self.item, self.sinais = disp, item, sinais
        self.setAutoDelete(True)

    def run(self):
        it = self.item
        arq = D.arquivo_miniatura(it, self.disp.ident)
        meta_arq = arq[:-4] + '.json'
        img = QImage()
        try:
            if os.path.isfile(arq):
                img = QImage(arq)
                try:
                    with open(meta_arq) as f:
                        self._aplicar_meta(json.load(f))
                except (OSError, ValueError):
                    pass
            if img.isNull():
                os.makedirs(os.path.dirname(arq), exist_ok=True)
                img = self._gerar(arq)
                if not img.isNull():
                    img.save(arq, 'JPG', 86)
                    with open(meta_arq, 'w') as f:
                        json.dump({'data': it.data_exif.timestamp() if it.data_exif else None,
                                   'l': it.largura, 'a': it.altura, 'dur': it.duracao}, f)
        except Exception:               # noqa: BLE001 — miniatura que falha vira o símbolo
            img = QImage()
        it.lido = True
        self.sinais.pronta.emit(it.chave, img)

    def _aplicar_meta(self, m):
        from datetime import datetime
        it = self.item
        if m.get('data'):
            it.data_exif = datetime.fromtimestamp(m['data'])
        it.largura, it.altura = m.get('l') or it.largura, m.get('a') or it.altura
        it.duracao = m.get('dur')

    def _gerar(self, arq):
        it = self.item
        if not it.caminho:                      # gphoto2: a câmera manda a miniatura pronta
            tmp = arq + '.cam'
            if self.disp.miniatura(it, tmp):
                img = QImage(tmp)
                os.remove(tmp)
                return img.scaled(320, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not img.isNull() else img
            return QImage()
        if it.video:
            return self._video(arq)
        ex = D.ler_exif(it.caminho)
        it.data_exif = ex.get('data')
        r = QImageReader(it.caminho)
        r.setAutoTransform(True)
        s = r.size()
        if s.isValid():
            gira = ex.get('orientacao') in (5, 6, 7, 8)
            it.largura, it.altura = (s.height(), s.width()) if gira else (s.width(), s.height())
            r.setScaledSize(s.scaled(360, 360, Qt.KeepAspectRatio))
        return r.read()

    def _video(self, arq):
        it = self.item
        if shutil.which('ffprobe'):
            try:
                out = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                      'stream=width,height:format=duration', '-of', 'json', it.caminho],
                                     capture_output=True, text=True, timeout=15).stdout
                j = json.loads(out or '{}')
                st = (j.get('streams') or [{}])[0]
                it.largura, it.altura = st.get('width') or 0, st.get('height') or 0
                it.duracao = float((j.get('format') or {}).get('duration') or 0) or None
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        if shutil.which('ffmpeg'):
            tmp = arq + '.v.jpg'
            for ss in (['-ss', '1'], []):
                subprocess.run(['ffmpeg', '-v', 'error', '-y'] + ss + ['-i', it.caminho, '-frames:v', '1',
                                '-vf', 'scale=320:-2', tmp], capture_output=True, timeout=30)
                if os.path.isfile(tmp):
                    img = QImage(tmp)
                    os.remove(tmp)
                    return img
        return QImage()


# ---------------------------------------------------------------- barra lateral
class DelegadoLateral(QStyledItemDelegate):
    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela

    def sizeHint(self, op, ix):
        return QSize(100, 28 if ix.data(PAPEL) in ('titulo', 'nenhum') else 30)

    def paint(self, p, op, ix):
        c = self.j.cores
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(op.rect)
        ident = ix.data(PAPEL)
        if ident == 'titulo':
            p.setPen(c.sub)
            p.setFont(fonte(11, QFont.DemiBold))
            p.drawText(r.adjusted(18, 8, -8, 0), Qt.AlignLeft | Qt.AlignVCenter, ix.data(Qt.DisplayRole))
            p.restore()
            return
        if ident == 'nenhum':
            p.setPen(c.sub)
            p.setFont(fonte(13))
            p.drawText(r.adjusted(22, 0, -8, 0), Qt.AlignLeft | Qt.AlignVCenter, ix.data(Qt.DisplayRole))
            p.restore()
            return
        d = self.j.disp_por_id.get(ident)
        if op.state & QStyle.State_Selected:
            p.setPen(Qt.NoPen)
            p.setBrush(c.sel)
            p.drawRoundedRect(r.adjusted(10, 1, -10, -1), 6, 6)
        if d:
            simbolo(p, simbolo_disp(d), QRectF(r.left() + 20, r.center().y() - 8, 16, 16), AZUL, 1.45)
        ejeta = d is not None and d.pode_ejetar and d.origem != 'gio'
        larg_txt = r.width() - 52 - (26 if ejeta else 0)
        p.setPen(c.texto)
        p.setFont(fonte(13))
        p.drawText(r.adjusted(44, 0, -10, 0), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(fonte(13)).elidedText(ix.data(Qt.DisplayRole), Qt.ElideRight, larg_txt))
        if ejeta:
            simbolo(p, 'ejetar', self.j.lateral.rect_ejetar(op.rect), QColor(c.sub), 1.2)
        p.restore()


class Lateral(QListWidget):
    ejetar = pyqtSignal(str)

    def __init__(self, pai=None):
        super().__init__(pai)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

    def rect_ejetar(self, r):
        return QRectF(r.right() - 34, r.center().y() - 6.5, 13, 13)

    def mousePressEvent(self, e):
        it = self.itemAt(e.pos())
        if it and it.data(PAPEL) not in ('titulo', 'nenhum'):
            r = self.visualItemRect(it)
            if self.rect_ejetar(r).adjusted(-5, -5, 5, 5).contains(QPointF(e.pos())):
                d = getattr(self.window(), 'disp_por_id', {}).get(it.data(PAPEL))
                if d and d.pode_ejetar and d.origem != 'gio':
                    self.ejetar.emit(it.data(PAPEL))
                    return
        super().mousePressEvent(e)


# ---------------------------------------------------------------- ícones (grade de miniaturas)
class Grade(QAbstractScrollArea):
    selecao_mudou = pyqtSignal()
    abrir = pyqtSignal()

    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela
        self.itens = []
        self.sel = set()               # índices
        self.ancora = None
        self.tam = 140
        self.banda = None
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.StrongFocus)
        self.verticalScrollBar().valueChanged.connect(self.viewport().update)

    def definir(self, itens):
        self.itens = itens
        self.sel = set()
        self.ancora = None
        self._geometria()
        self.verticalScrollBar().setValue(0)
        self.viewport().update()

    def definir_tam(self, t):
        sb = self.verticalScrollBar()
        topo = sb.value() / max(1, sb.maximum())
        self.tam = max(TAM_MIN, min(TAM_MAX, int(t)))
        self._geometria()
        sb.setValue(int(topo * sb.maximum()))
        self.viewport().update()

    # ---------- geometria
    def _celula(self):
        return self.tam + 28, self.tam + 42

    def _colunas(self):
        cw, _ = self._celula()
        return max(1, (self.viewport().width() - 24) // cw)

    def _geometria(self):
        _, ch = self._celula()
        linhas = (len(self.itens) + self._colunas() - 1) // self._colunas()
        total = linhas * ch + 28
        sb = self.verticalScrollBar()
        sb.setRange(0, max(0, total - self.viewport().height()))
        sb.setPageStep(self.viewport().height())
        sb.setSingleStep(max(10, ch // 3))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._geometria()

    def rect_celula(self, i):
        cw, ch = self._celula()
        col = self._colunas()
        sobra = (self.viewport().width() - 24 - col * cw) / max(1, col)
        x = 12 + (i % col) * (cw + sobra) + sobra / 2
        y = 14 + (i // col) * ch - self.verticalScrollBar().value()
        return QRectF(x, y, cw, ch)

    def rect_imagem(self, i):
        r = self.rect_celula(i)
        return QRectF(r.left() + 14, r.top() + 6, self.tam, self.tam)

    def indice_em(self, pos):
        for i in self._visiveis():
            if self.rect_celula(i).adjusted(6, 0, -6, -4).contains(QPointF(pos)):
                return i
        return None

    def _visiveis(self):
        if not self.itens:
            return range(0)
        _, ch = self._celula()
        col = self._colunas()
        v = self.verticalScrollBar().value()
        a = max(0, (v - 14) // ch * col)
        b = min(len(self.itens), ((v + self.viewport().height()) // ch + 1) * col)
        return range(a, b)

    # ---------- pintura
    def paintEvent(self, _):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        c = self.j.cores
        p.fillRect(self.viewport().rect(), c.fundo)
        fm = QFontMetricsF(fonte(12))
        for i in self._visiveis():
            it = self.itens[i]
            ri = self.rect_imagem(i)
            sel = i in self.sel
            if sel:
                p.setPen(Qt.NoPen)
                p.setBrush(c.sel)
                p.drawRoundedRect(ri.adjusted(-6, -6, 6, 6), 8, 8)
            pm = self.j.pixmap(it)
            if pm is not None and not pm.isNull():
                s = pm.size()
                s.scale(int(ri.width()), int(ri.height()), Qt.KeepAspectRatio)
                alvo = QRectF(0, 0, s.width(), s.height())
                alvo.moveCenter(ri.center())
                alvo.moveBottom(ri.bottom())
                caminho = QPainterPath()
                caminho.addRoundedRect(alvo, 3, 3)
                p.save()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 40 if not c.escuro else 90))
                p.drawRoundedRect(alvo.translated(0, 1), 3, 3)
                p.setClipPath(caminho)
                p.drawPixmap(alvo, pm, QRectF(pm.rect()))
                p.restore()
                p.setPen(QPen(QColor(0, 0, 0, 30) if not c.escuro else QColor(255, 255, 255, 26), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(alvo.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
            else:
                if pm is None:
                    self.j.pedir(it)
                alvo = QRectF(0, 0, ri.width(), ri.height() * 0.75)
                alvo.moveCenter(ri.center())
                alvo.moveBottom(ri.bottom())
                p.setPen(Qt.NoPen)
                p.setBrush(c.vazio)
                p.drawRoundedRect(alvo, 4, 4)
                lado = min(36.0, alvo.height() * 0.4)
                sr = QRectF(0, 0, lado, lado)
                sr.moveCenter(alvo.center())
                simbolo(p, 'video' if it.video else 'foto', sr, c.sub if c.escuro else c.fraco, 1.5)
            if it.video:
                dur = it.duracao
                txt = f'{int(dur) // 60}:{int(dur) % 60:02d}' if dur else ''
                faixa = QRectF(alvo.left(), alvo.bottom() - 20, alvo.width(), 20)
                p.save()
                clip = QPainterPath()
                clip.addRoundedRect(alvo, 3, 3)
                p.setClipPath(clip)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 100))
                p.drawRect(faixa)
                p.restore()
                simbolo(p, 'video', QRectF(faixa.left() + 5, faixa.top() + 3, 14, 14), QColor('white'), 1.2)
                if txt:
                    p.setPen(QColor('white'))
                    p.setFont(fonte(11, QFont.DemiBold))
                    p.drawText(faixa.adjusted(0, 0, -6, 0), Qt.AlignRight | Qt.AlignVCenter, txt)
            if self.j.importado(it):
                d = max(16.0, min(24.0, self.tam * 0.13))
                selo_verde(p, QPointF(alvo.right() - d * 0.2, alvo.bottom() - d * 0.2), d)
            nome = fm.elidedText(it.nome, Qt.ElideMiddle, self.tam + 16)
            w = fm.horizontalAdvance(nome) + 12
            rn = QRectF(ri.center().x() - w / 2, ri.bottom() + 8, w, 19)
            if sel:
                p.setPen(Qt.NoPen)
                p.setBrush(AZUL if self.hasFocus() else c.sel)
                p.drawRoundedRect(rn, 5, 5)
            p.setPen(QColor('white') if sel and self.hasFocus() else c.texto)
            p.setFont(fonte(12))
            p.drawText(rn, Qt.AlignCenter, nome)
        if self.banda:
            p.setPen(QPen(QColor(10, 132, 255, 200), 1))
            p.setBrush(QColor(10, 132, 255, 40))
            p.drawRect(QRectF(self.banda).normalized())

    # ---------- eventos
    def _selecionar(self, novos):
        if novos != self.sel:
            self.sel = novos
            self.viewport().update()
            self.selecao_mudou.emit()

    def mousePressEvent(self, e):
        self.setFocus()
        i = self.indice_em(e.pos())
        mods = e.modifiers()
        if i is None:
            if not (mods & (Qt.ControlModifier | Qt.ShiftModifier)):
                self._selecionar(set())
            self.banda = QRect(e.pos(), e.pos())
            self._banda_base = set(self.sel)
            return
        if mods & Qt.ControlModifier:
            self._selecionar(self.sel ^ {i})
            self.ancora = i
        elif mods & Qt.ShiftModifier and self.ancora is not None:
            a, b = sorted((self.ancora, i))
            self._selecionar(set(range(a, b + 1)))
        else:
            if i not in self.sel:
                self._selecionar({i})
            self.ancora = i

    def mouseMoveEvent(self, e):
        if self.banda is None:
            return
        self.banda.setBottomRight(e.pos())
        r = QRectF(self.banda).normalized()
        dentro = {i for i in self._visiveis() if r.intersects(self.rect_imagem(i))}
        self._selecionar(self._banda_base | dentro)
        self.viewport().update()

    def mouseReleaseEvent(self, e):
        if self.banda is not None:
            self.banda = None
            self.viewport().update()
            return
        i = self.indice_em(e.pos())
        if i is not None and not (e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)) and len(self.sel) > 1:
            self._selecionar({i})

    def mouseDoubleClickEvent(self, e):
        if self.indice_em(e.pos()) is not None:
            self.abrir.emit()

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.j.mudar_tam(self.tam + (16 if e.angleDelta().y() > 0 else -16))
            return
        super().wheelEvent(e)

    def keyPressEvent(self, e):
        k = e.key()
        n = len(self.itens)
        if not n:
            return super().keyPressEvent(e)
        col = self._colunas()
        atual = self.ancora if self.ancora is not None else (min(self.sel) if self.sel else -1)
        passo = {Qt.Key_Right: 1, Qt.Key_Left: -1, Qt.Key_Down: col, Qt.Key_Up: -col}.get(k)
        if passo is not None:
            novo = max(0, min(n - 1, atual + passo if atual >= 0 else 0))
            self.ancora = novo
            self._selecionar({novo})
            self.garantir_visivel(novo)
            return
        if k == Qt.Key_Space:
            self.abrir.emit()
            return
        super().keyPressEvent(e)

    def garantir_visivel(self, i):
        r = self.rect_celula(i)
        sb = self.verticalScrollBar()
        if r.top() < 0:
            sb.setValue(int(sb.value() + r.top() - 8))
        elif r.bottom() > self.viewport().height():
            sb.setValue(int(sb.value() + r.bottom() - self.viewport().height() + 8))

    def focusInEvent(self, e):
        self.viewport().update()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        self.viewport().update()
        super().focusOutEvent(e)


# ---------------------------------------------------------------- lista
COLUNAS = ('', 'Nome', 'Data', 'Tamanho', 'Dimensões', 'Tipo')


class LinhaLista(QTreeWidgetItem):
    def __lt__(self, outro):
        tw = self.treeWidget()
        j = tw.window() if tw else None
        a, b = self.data(0, PAPEL + 1), outro.data(0, PAPEL + 1)
        if j is None or a is None or b is None or not hasattr(j, 'itens'):
            return super().__lt__(outro)
        ia, ib = j.itens[a], j.itens[b]
        chave = {0: lambda i: j.importado(i), 1: lambda i: i.nome.lower(),
                 2: lambda i: i.data.timestamp() if i.data else 0, 3: lambda i: i.tamanho,
                 4: lambda i: (i.largura or 0) * (i.altura or 0), 5: lambda i: i.tipo}[tw.sortColumn()]
        return chave(ia) < chave(ib)


class DelegadoLista(QStyledItemDelegate):
    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela

    def sizeHint(self, op, ix):
        return QSize(super().sizeHint(op, ix).width(), 30)

    def paint(self, p, op, ix):
        c = self.j.cores
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(op.rect)
        sel = bool(op.state & QStyle.State_Selected)
        foco = self.j.lista.hasFocus()
        if sel:
            p.fillRect(r, AZUL if foco else c.sel)
        elif ix.row() % 2:
            p.fillRect(r, c.alt)
        i = ix.sibling(ix.row(), 0).data(PAPEL + 1)
        it = self.j.itens[i] if i is not None and i < len(self.j.itens) else None
        cor_txt = QColor('white') if sel and foco else c.texto
        if it is None:
            p.restore()
            return
        if ix.column() == 0:
            if self.j.importado(it):
                selo_verde(p, r.center(), 15)
        elif ix.column() == 1:
            ri = QRectF(r.left() + 4, r.top() + 3, 24, 24)
            pm = self.j.pixmap(it)
            if pm is not None and not pm.isNull():
                s = pm.size()
                s.scale(24, 24, Qt.KeepAspectRatio)
                alvo = QRectF(0, 0, s.width(), s.height())
                alvo.moveCenter(ri.center())
                p.drawPixmap(alvo, pm, QRectF(pm.rect()))
            else:
                if pm is None:
                    self.j.pedir(it)
                simbolo(p, 'video' if it.video else 'foto', ri.adjusted(3, 3, -3, -3), c.sub, 1.2)
            p.setPen(cor_txt)
            p.setFont(fonte(13))
            p.drawText(r.adjusted(36, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetricsF(fonte(13)).elidedText(it.nome, Qt.ElideMiddle, r.width() - 42))
        else:
            txt = {2: lambda: D.data_texto(it.data), 3: lambda: D.tamanho_legivel(it.tamanho),
                   4: lambda: it.dimensoes, 5: lambda: it.tipo}[ix.column()]()
            p.setPen(cor_txt if ix.column() != 5 or sel else c.sub)
            p.setFont(fonte(13))
            al = Qt.AlignRight if ix.column() == 3 else Qt.AlignLeft
            p.drawText(r.adjusted(8, 0, -10, 0), al | Qt.AlignVCenter,
                       QFontMetricsF(fonte(13)).elidedText(txt, Qt.ElideRight, r.width() - 18))
        p.restore()


class Lista(QTreeWidget):
    abrir = pyqtSignal()

    def __init__(self, janela):
        super().__init__(janela)
        self.setColumnCount(len(COLUNAS))
        self.setHeaderLabels(list(COLUNAS))
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setFrameShape(QFrame.NoFrame)
        self.setAllColumnsShowFocus(True)
        self.setItemDelegate(DelegadoLista(janela))
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        h = self.header()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(0, QHeaderView.Fixed)
        h.resizeSection(0, 30)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for col, w in ((2, 180), (3, 90), (4, 110), (5, 120)):
            h.setSectionResizeMode(col, QHeaderView.Interactive)
            h.resizeSection(col, w)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setHighlightSections(False)
        h.setSortIndicatorShown(True)
        h.setSortIndicator(2, Qt.AscendingOrder)
        self.setSortingEnabled(True)
        self.itemDoubleClicked.connect(lambda *_: self.abrir.emit())

    def definir(self, itens):
        self.setSortingEnabled(False)
        self.clear()
        linhas = []
        for k, it in enumerate(itens):
            ln = LinhaLista()
            ln.setData(0, PAPEL + 1, k)
            ln.setText(1, it.nome)
            linhas.append(ln)
        self.addTopLevelItems(linhas)
        self.setSortingEnabled(True)

    def indices(self):
        return sorted(it.data(0, PAPEL + 1) for it in self.selectedItems())

    def selecionar(self, indices):
        self.clearSelection()
        alvo = set(indices)
        for k in range(self.topLevelItemCount()):
            ln = self.topLevelItem(k)
            if ln.data(0, PAPEL + 1) in alvo:
                ln.setSelected(True)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Space:
            self.abrir.emit()
            return
        super().keyPressEvent(e)


# ---------------------------------------------------------------- Visualização rápida (Espaço)
class Rapida(QDialog):
    def __init__(self, janela, item):
        super().__init__(janela)
        self.setWindowTitle(item.nome)
        self.setObjectName('rapida')
        tela = janela.screen().availableGeometry() if hasattr(janela, 'screen') else QRect(0, 0, 1280, 800)
        img = QImage()
        if item.caminho and not item.video:
            r = QImageReader(item.caminho)
            r.setAutoTransform(True)
            s = r.size()
            if s.isValid():
                r.setScaledSize(s.scaled(int(tela.width() * 0.7), int(tela.height() * 0.7), Qt.KeepAspectRatio))
            img = r.read()
        if img.isNull():
            pm = janela.pixmap(item)
            img = pm.toImage() if pm is not None and not pm.isNull() else QImage()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 8)
        lb = QLabel()
        lb.setAlignment(Qt.AlignCenter)
        if not img.isNull():
            lb.setPixmap(QPixmap.fromImage(img))
        else:
            lb.setText('Sem pré-visualização')
            lb.setMinimumSize(420, 300)
        v.addWidget(lb, 1)
        info = Rotulo(f'{item.nome}  ·  {D.data_texto(item.data)}  ·  {D.tamanho_legivel(item.tamanho)}'
                      + (f'  ·  {item.dimensoes}' if item.largura else ''))
        info.papel = 'sub'
        info.setFont(fonte(12))
        info.setAlignment(Qt.AlignCenter)
        info.setObjectName('info')
        info.setMinimumHeight(22)
        v.addWidget(info)
        self.cores = janela.cores
        for k in ('Space', 'Esc'):
            a = QAction(self)
            a.setShortcut(QKeySequence(k))
            a.triggered.connect(self.close)
            self.addAction(a)


    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), self.cores.fundo)


# ---------------------------------------------------------------- scanner
class AreaScanner(QWidget):
    """O vidro do scanner: a prévia, a seleção (arrastar para criar, alças para ajustar) e os itens detectados."""
    selecao_mudou = pyqtSignal()

    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela
        self.previa = QImage()
        self.largura_mm, self.altura_mm = 215.9, 297.0
        self.sel = None                # QRectF em mm
        self.itens = []                # retângulos em pixels da prévia
        self.mostrar_itens = False
        self._arrasto = None
        self.setMinimumSize(320, 320)

    def definir_area(self, l_mm, a_mm):
        self.largura_mm, self.altura_mm = l_mm, a_mm
        self.update()

    def definir_previa(self, img):
        self.previa = img
        self.update()

    def vidro(self):
        m = 30
        r = QRectF(self.rect()).adjusted(m, m, -m, -m)
        prop = self.largura_mm / self.altura_mm
        if r.width() / max(1, r.height()) > prop:
            w = r.height() * prop
            return QRectF(r.center().x() - w / 2, r.top(), w, r.height())
        h = r.width() / prop
        return QRectF(r.left(), r.center().y() - h / 2, r.width(), h)

    def mm_para_px(self, rm):
        v = self.vidro()
        k = v.width() / self.largura_mm
        return QRectF(v.left() + rm.left() * k, v.top() + rm.top() * k, rm.width() * k, rm.height() * k)

    def px_para_mm(self, pt):
        v = self.vidro()
        k = self.largura_mm / v.width()
        return QPointF(max(0, min(self.largura_mm, (pt.x() - v.left()) * k)),
                       max(0, min(self.altura_mm, (pt.y() - v.top()) * k)))

    def item_para_mm(self, r):
        kx, ky = self.largura_mm / self.previa.width(), self.altura_mm / self.previa.height()
        return QRectF(r[0] * kx, r[1] * ky, r[2] * kx, r[3] * ky)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        c = self.j.cores
        p.fillRect(self.rect(), QColor('#1b1b1d') if c.escuro else QColor('#ececef'))
        v = self.vidro()
        for k in range(8, 0, -1):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 6 if not c.escuro else 12))
            p.drawRoundedRect(v.adjusted(-k, -k + 3, k, k + 3), 2 + k, 2 + k)
        p.setBrush(QColor('#fbfbfd'))
        p.drawRect(v)
        if not self.previa.isNull():
            p.drawImage(v, self.previa)
        else:
            simbolo(p, 'scanner', QRectF(v.center().x() - 26, v.center().y() - 62, 52, 52), QColor('#b8b8be'), 1.8)
            p.setPen(QColor('#8e8e93'))
            p.setFont(fonte(13))
            p.drawText(QRectF(v.left() + 30, v.center().y() - 4, v.width() - 60, 60),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                       'Coloque o documento no vidro e clique em Visualizar.')
        if self.mostrar_itens and self.itens and not self.previa.isNull():
            for r in self.itens:
                rr = self.mm_para_px(self.item_para_mm(r))
                p.setPen(QPen(AZUL, 1.5, Qt.DashLine))
                p.setBrush(QColor(10, 132, 255, 28))
                p.drawRect(rr)
        elif self.sel:
            rr = self.mm_para_px(self.sel)
            fora = QPainterPath()
            fora.addRect(v)
            dentro = QPainterPath()
            dentro.addRect(rr)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 70))
            p.drawPath(fora.subtracted(dentro))
            p.setPen(QPen(QColor('white'), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rr)
            p.setPen(QPen(AZUL, 1, Qt.DashLine))
            p.drawRect(rr)
            p.setPen(QPen(QColor(0, 0, 0, 90), 0.8))
            p.setBrush(QColor('white'))
            for pt in self._alcas(rr):
                p.drawEllipse(pt, 4.5, 4.5)
            txt = f'{self.sel.width() / 10:.1f} × {self.sel.height() / 10:.1f} cm'.replace('.', ',')
            p.setFont(fonte(11, QFont.DemiBold))
            w = QFontMetricsF(p.font()).horizontalAdvance(txt) + 14
            et = QRectF(rr.center().x() - w / 2, rr.top() + 8 if rr.height() > 40 else rr.bottom() + 6, w, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(et, 10, 10)
            p.setPen(QColor('white'))
            p.drawText(et, Qt.AlignCenter, txt)

    def _alcas(self, rr):
        return [rr.topLeft(), rr.topRight(), rr.bottomLeft(), rr.bottomRight()]

    def mousePressEvent(self, e):
        if self.mostrar_itens:
            return
        pos = QPointF(e.pos())
        if self.sel:
            rr = self.mm_para_px(self.sel)
            alcas = self._alcas(rr)
            for k, pt in enumerate(alcas):
                if (pt - pos).manhattanLength() < 12:
                    self._arrasto = ('novo', self.px_para_mm(alcas[3 - k]))
                    return
            if rr.contains(pos):
                self._arrasto = ('mover', self.px_para_mm(pos), QRectF(self.sel))
                return
        if self.vidro().contains(pos):
            self._arrasto = ('novo', self.px_para_mm(pos))
            self.sel = None
            self.update()

    def mouseMoveEvent(self, e):
        if not self._arrasto:
            return
        pt = self.px_para_mm(QPointF(e.pos()))
        if self._arrasto[0] == 'novo':
            r = QRectF(self._arrasto[1], pt).normalized()
            if r.width() > 2 and r.height() > 2:
                self.sel = r
        else:
            _, ini, base = self._arrasto
            r = base.translated(pt - ini)
            r.moveLeft(max(0, min(self.largura_mm - r.width(), r.left())))
            r.moveTop(max(0, min(self.altura_mm - r.height(), r.top())))
            self.sel = r
        self.update()

    def mouseReleaseEvent(self, e):
        if self._arrasto:
            self._arrasto = None
            if self.sel and (self.sel.width() < 5 or self.sel.height() < 5):
                self.sel = None
            self.update()
            self.selecao_mudou.emit()


class PainelScanner(QWidget):
    def __init__(self, janela):
        super().__init__(janela)
        self.j = janela
        self.scanner = None
        self.proc = None
        self.modo_proc = None
        self.saida = None
        self.dpi_atual = 75
        self.ultimos = []
        self._err = ''
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.area = AreaScanner(janela)
        h.addWidget(self.area, 1)
        ins = Fundo('barra', ('esq',))
        ins.setObjectName('inspetor')
        ins.setFixedWidth(392)
        v = QVBoxLayout(ins)
        v.setContentsMargins(18, 18, 18, 16)
        v.setSpacing(10)
        self.l_nome = Rotulo('', 'texto', 15, QFont.DemiBold)
        self.l_nome.setObjectName('scanNome')
        self.l_desc = Rotulo('', 'sub', 12)
        self.l_desc.setObjectName('scanDesc')
        v.addWidget(self.l_nome)
        v.addWidget(self.l_desc)
        v.addSpacing(6)

        def linha(rotulo, w):
            hh = QHBoxLayout()
            hh.setSpacing(8)
            lb = Rotulo(rotulo)
            lb.setObjectName('rotulo')
            lb.setFixedWidth(100)
            lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            hh.addWidget(lb)
            hh.addWidget(w, 1)
            v.addLayout(hh)
            return w

        def sozinho(w):
            hh = QHBoxLayout()
            hh.addSpacing(108)
            hh.addWidget(w, 1)
            v.addLayout(hh)
            return w
        self.c_tipo = linha('Tipo:', Escolha())
        for k, n in TIPOS_SCAN:
            self.c_tipo.addItem(n, k)
        self.c_res = linha('Resolução:', Escolha())
        self.c_tam = linha('Tamanho:', Escolha())
        self.c_tam.currentIndexChanged.connect(self._tam_escolhido)
        self.ch_detectar = sozinho(Caixa('Detectar Itens Separados'))
        self.ch_detectar.toggled.connect(self._detectar_mudou)
        sep = Fundo('linha')
        sep.setObjectName('sep')
        sep.setFixedHeight(1)
        v.addSpacing(4)
        v.addWidget(sep)
        v.addSpacing(4)
        self.c_dest = linha('Digitalizar para:', Escolha())
        self.c_dest.activated.connect(self._dest_mudou)
        self.e_nome = linha('Nome:', QLineEdit('Digitalização'))
        self.c_fmt = linha('Formato:', Escolha())
        for f, n, _e in D.FORMATOS:
            self.c_fmt.addItem(n, f)
        self.c_fmt.currentIndexChanged.connect(self._fmt_mudou)
        self.ch_combinar = sozinho(Caixa('Combinar em um único documento'))
        self.ch_combinar.setChecked(True)
        v.addStretch(1)
        self.l_status = Rotulo('', 'sub', 12)
        self.l_status.setObjectName('status')
        self.l_status.setWordWrap(True)
        self.l_status.setMinimumHeight(34)
        v.addWidget(self.l_status)
        self.b_mostrar = QPushButton(texto_mostrar())
        self.b_mostrar.setObjectName('link')
        self.b_mostrar.clicked.connect(self._mostrar)
        self.b_mostrar.hide()
        v.addWidget(self.b_mostrar, 0, Qt.AlignLeft)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.setFixedHeight(6)
        self.barra.hide()
        v.addWidget(self.barra)
        hb = QHBoxLayout()
        self.b_previa = QPushButton('Visualizar')
        self.b_previa.setObjectName('texto')
        self.b_previa.clicked.connect(self.visualizar)
        self.b_scan = QPushButton('Digitalizar')
        self.b_scan.setObjectName('principal')
        self.b_scan.clicked.connect(self.digitalizar)
        hb.addWidget(self.b_previa)
        hb.addStretch(1)
        hb.addWidget(self.b_scan)
        v.addLayout(hb)
        h.addWidget(ins)
        self.area.selecao_mudou.connect(self._sel_mudou)
        self._fmt_mudou()

    def definir(self, scanner):
        self.scanner = scanner
        op = self.opcoes()
        self.l_nome.setText(scanner.nome)
        self.l_desc.setText(('Scanner de rede' if scanner.compartilhado else 'Scanner de mesa') +
                            f'  ·  {scanner.dispositivo}')
        self.c_res.clear()
        for r in op['resolucoes']:
            self.c_res.addItem(f'{r} ppp', r)
        pad = D.resolucao_valida(op, 300 if 300 in op['resolucoes'] else (op.get('res_padrao') or 150))
        self.c_res.setCurrentIndex(max(0, self.c_res.findData(pad)))
        self.area.definir_area(op['largura'], op['altura'])
        self.area.previa = QImage()
        self.area.sel = None
        self.area.itens = []
        self.c_tam.blockSignals(True)
        self.c_tam.clear()
        self.c_tam.addItem('Área Inteira', None)
        self.c_tam.addItem('Usar a Seleção', 'sel')
        for n, w, a in D.TAMANHOS_PAPEL:
            if w <= op['largura'] + 0.5 and a <= op['altura'] + 0.5:
                self.c_tam.addItem(n, (w, a))
        self.c_tam.blockSignals(False)
        self.encher_destinos()
        self.l_status.setText('')
        self.b_mostrar.hide()
        self.area.update()

    def encher_destinos(self):
        atual = self.c_dest.currentData()
        self.c_dest.clear()
        for k, n, s in DESTINOS_SCAN:
            cor = QColor('white') if s == 'fotos' else (self.j.cores.sub if s == 'previa' else AZUL)
            self.c_dest.addItem(icone(s, cor), n, k)
        self.c_dest.insertSeparator(self.c_dest.count())
        self.c_dest.addItem('Outra…', 'outra')
        i = self.c_dest.findData(atual) if atual else -1
        self.c_dest.setCurrentIndex(i if i >= 0 else 0)

    def _fmt_mudou(self, *_):
        self.ch_combinar.setEnabled(self.c_fmt.currentData() == 'pdf')

    def _dest_mudou(self, *_):
        if self.c_dest.currentData() != 'outra':
            return
        d = self.j.escolher_pasta()
        if d:
            i = self.c_dest.findData(d)
            if i < 0:
                self.c_dest.insertItem(self.c_dest.count() - 2, icone('pasta', AZUL), os.path.basename(d) or d, d)
                i = self.c_dest.findData(d)
            self.c_dest.setCurrentIndex(i)
        else:
            self.c_dest.setCurrentIndex(0)

    def _tam_escolhido(self, *_):
        dado = self.c_tam.currentData()
        if isinstance(dado, tuple):
            self.area.sel = QRectF(0, 0, dado[0], dado[1])
        elif dado is None:
            self.area.sel = None
        self.area.update()

    def _sel_mudou(self):
        self.c_tam.blockSignals(True)
        self.c_tam.setCurrentIndex(1 if self.area.sel else 0)
        self.c_tam.blockSignals(False)

    def _detectar_mudou(self, ligado):
        self.area.mostrar_itens = ligado
        if ligado and not self.area.previa.isNull():
            self.area.itens = D.detectar_itens(self.area.previa)
        self.area.update()

    # ---------- comandos
    def opcoes(self):
        return self.scanner.opcoes if self.scanner and self.scanner.opcoes else D.ler_opcoes('')

    def area_mm(self):
        if self.ch_detectar.isChecked() or not self.area.sel:
            return None
        s = self.area.sel
        return (s.left(), s.top(), s.width(), s.height())

    def comando(self, previa=False):
        return D.comando_scan(self.scanner.dispositivo, self.opcoes(), self.c_tipo.currentData(),
                              self.c_res.currentData() or 150, self.area_mm(), previa=previa)

    def _rodar(self, cmd, modo):
        if self.proc:
            return
        self.saida = os.path.join(D.dir_cache('scan'), f'scan-{os.getpid()}.pnm')
        try:
            os.remove(self.saida)
        except OSError:
            pass
        self.modo_proc = modo
        self.dpi_atual = int(cmd[cmd.index(self.opcoes().get('opcao_res') or '--resolution') + 1])
        self.proc = QProcess(self)
        self.proc.setStandardOutputFile(self.saida)
        env = QProcessEnvironment.systemEnvironment()
        env.insert('LANG', 'C')
        env.insert('LC_ALL', 'C')
        self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardError.connect(self._stderr)
        self.proc.finished.connect(self._terminou)
        self._err = ''
        self.barra.setRange(0, 100)
        self.barra.setValue(0)
        self.barra.show()
        self.b_mostrar.hide()
        self.l_status.setText('Visualizando…' if modo == 'previa' else 'Digitalizando…')
        self.b_previa.setEnabled(False)
        self.b_scan.setText('Parar')
        self.j.registrar_comando(cmd)
        self.proc.start(cmd[0], cmd[1:])

    def _stderr(self):
        t = bytes(self.proc.readAllStandardError()).decode('utf-8', 'replace')
        self._err += t
        v = D.ler_progresso(t)
        if v is not None:
            self.barra.setValue(int(v))

    def _terminou(self, codigo, _status):
        self.proc = None
        self.b_previa.setEnabled(True)
        self.b_scan.setText('Digitalizar')
        self.barra.hide()
        img = QImage(self.saida) if os.path.isfile(self.saida) and os.path.getsize(self.saida) else QImage()
        if codigo != 0 or img.isNull():
            ult = [ln for ln in self._err.replace('\r', '\n').splitlines() if ln.strip() and 'Progress' not in ln]
            self.l_status.setText('A digitalização não terminou.' + (f' ({ult[-1][:120]})' if ult else ''))
            return
        if self.modo_proc == 'previa':
            self.area.definir_previa(img)
            if self.ch_detectar.isChecked():
                self.area.itens = D.detectar_itens(img)
                n = len(self.area.itens)
                self.l_status.setText(f'{n} ite{"m" if n == 1 else "ns"} detectado{"" if n == 1 else "s"}.')
            else:
                self.l_status.setText('')
            return
        self.salvar(img)

    def salvar(self, img):
        dest = self.c_dest.currentData()
        pasta = D.pasta_imagens() if dest == 'previa' else D.pasta_destino(dest)
        _modo, texto_pos = D.escolher_modo(self.opcoes().get('modos') or [], self.c_tipo.currentData())
        itens = None
        if self.ch_detectar.isChecked() and not self.area.previa.isNull():
            prev = self.area.itens or D.detectar_itens(self.area.previa)
            kx, ky = img.width() / self.area.previa.width(), img.height() / self.area.previa.height()
            itens = [(int(x * kx), int(y * ky), int(w * kx), int(h * ky)) for x, y, w, h in prev] or None
        base = self.e_nome.text().strip().replace('/', '-') or 'Digitalização'
        arqs = D.salvar_scan(img, self.c_fmt.currentData(), pasta, base, self.dpi_atual, itens,
                             self.ch_combinar.isChecked(), texto_pos)
        self.ultimos = arqs
        if not arqs:
            self.l_status.setText('Não foi possível gravar a digitalização.')
            return arqs
        nome_dest = self.c_dest.currentText() if dest != 'previa' else 'Imagens'
        self.l_status.setText(f'{len(arqs)} arquivo{"s" if len(arqs) > 1 else ""} em {nome_dest}: '
                              + ', '.join(os.path.basename(a) for a in arqs[:3]) + ('…' if len(arqs) > 3 else ''))
        self.b_mostrar.show()
        if dest == 'previa':
            self.j.abrir_programa(['macbook-previa'] + arqs)
        return arqs

    def _mostrar(self):
        if self.ultimos:
            self.j.abrir_programa(['arquivos', os.path.dirname(self.ultimos[0])])

    def visualizar(self):
        if self.scanner:
            self._rodar(self.comando(previa=True), 'previa')

    def digitalizar(self):
        if self.proc:
            self.proc.kill()
            return
        if self.scanner:
            self._rodar(self.comando(), 'scan')


# ---------------------------------------------------------------- janela
class Janela(QMainWindow):
    def __init__(self, descobrir=True):
        super().__init__()
        self.setWindowTitle(nome_app())
        self.cfg = self._ler_cfg()
        self.escuro = None
        self.cores = Cores(tema_escuro())
        self.disps, self.disp_por_id, self.scanners = [], {}, []
        self.atual = None
        self._escolha_usuario = False
        self.itens = []
        self.cache_itens = {}              # ident → itens já lidos
        self.pixmaps = {}                  # chave → QPixmap
        self.pedidos = set()
        self.historico = D.Historico()
        self.trabalhos = []
        self.importando = None
        self.ultimo_resultado = None
        self.comandos = []                 # programas externos abertos (os testes leem)
        self.avisos = []
        self.sinais = _SinaisMini()
        self.sinais.pronta.connect(self._mini_pronta)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self.pool_lento = QThreadPool(self)       # câmera (gphoto2) e celulares: um pedido por vez
        self.pool_lento.setMaxThreadCount(1)
        self._montar()
        self._menus()
        self.resize(1080, 680)
        self.setMinimumSize(780, 480)
        self._aparencia()
        self.vigia_aparencia = QFileSystemWatcher(self)
        for p in (APARENCIA, os.path.dirname(APARENCIA)):
            if os.path.exists(p):
                self.vigia_aparencia.addPath(p)
        self.vigia_aparencia.fileChanged.connect(lambda *_: QTimer.singleShot(150, self._aparencia))
        self.vigia_aparencia.directoryChanged.connect(lambda *_: QTimer.singleShot(150, self._aparencia))
        # conectar e desconectar: vigia as montagens e o /dev/bus/usb, sem varrer sem parar
        self.vigia = QFileSystemWatcher(self)
        self.adiar = QTimer(self, singleShot=True, interval=900)
        self.adiar.timeout.connect(lambda: self.atualizar_dispositivos(scanners=self._usb_mudou))
        self._usb_mudou = False
        self.vigia.directoryChanged.connect(self._algo_mudou)
        self._vigiar()
        self.encher_lateral()
        self.mostrar_vazio()
        if descobrir:
            QTimer.singleShot(0, lambda: self.atualizar_dispositivos(scanners=True))

    # ---------- configuração
    def _ler_cfg(self):
        try:
            with open(ARQ_CFG) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        d.setdefault('tam', 140)
        d.setdefault('vista', 0)
        d.setdefault('destino', 'imagens')
        d.setdefault('outras', [])
        d.setdefault('lateral', True)
        return d

    def _gravar_cfg(self):
        try:
            os.makedirs(CFG_DIR, exist_ok=True)
            with open(ARQ_CFG + '.tmp', 'w') as f:
                json.dump(self.cfg, f)
            os.replace(ARQ_CFG + '.tmp', ARQ_CFG)
        except OSError:
            pass

    # ---------- montagem
    def _cabecalho(self, nome, papel='fundo', bordas=()):
        w = Fundo(papel, bordas)
        w.setObjectName(nome)
        w.setFixedHeight(52)
        h = QHBoxLayout(w)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(6)
        return w, h

    def _montar(self):
        self.sp = Divisor(Qt.Horizontal)
        self.sp.setHandleWidth(1)
        self.sp.setChildrenCollapsible(False)
        self.setCentralWidget(self.sp)
        lat = Fundo('lateral')
        lat.setObjectName('lateral')
        vl = QVBoxLayout(lat)
        vl.setContentsMargins(0, 0, 0, 8)
        vl.setSpacing(0)
        cab, h = self._cabecalho('cabLateral', 'lateral')
        h.addStretch(1)
        self.b_lateral = Botao('lateral', 'Ocultar a Barra Lateral (⌃⌘S)', self.alternar_lateral)
        h.addWidget(self.b_lateral)
        vl.addWidget(cab)
        self.lateral = Lateral()
        self.lateral.setObjectName('lugares')
        self.lateral.setItemDelegate(DelegadoLateral(self))
        self.lateral.currentItemChanged.connect(self._lugar_mudou)
        self.lateral.ejetar.connect(self.ejetar)
        vl.addWidget(self.lateral, 1)
        lat.setMinimumWidth(190)
        self.sp.addWidget(lat)
        self.w_lateral = lat
        col = Fundo('fundo')
        col.setObjectName('conteudo')
        vc = QVBoxLayout(col)
        vc.setContentsMargins(0, 0, 0, 0)
        vc.setSpacing(0)
        cab, h = self._cabecalho('barra', 'fundo', ('baixo',))
        self.b_mostrar_lateral = Botao('lateral', 'Mostrar a Barra Lateral (⌃⌘S)', self.alternar_lateral)
        self.b_mostrar_lateral.hide()
        h.addWidget(self.b_mostrar_lateral)
        tit = QVBoxLayout()
        tit.setSpacing(0)
        self.l_titulo = Rotulo(nome_app(), 'texto', 15, QFont.DemiBold)
        self.l_titulo.setObjectName('titulo')
        self.l_titulo.setMinimumWidth(160)
        self.l_sub = Rotulo('', 'sub', 11)
        self.l_sub.setObjectName('sub')
        self.l_sub.setMinimumWidth(260)
        tit.addWidget(self.l_titulo)
        tit.addWidget(self.l_sub)
        h.addSpacing(6)
        h.addLayout(tit)
        h.addStretch(1)
        self.w_tam = QWidget()
        ht = QHBoxLayout(self.w_tam)
        ht.setContentsMargins(0, 0, 8, 0)
        ht.setSpacing(6)
        self.l_menor = QLabel()
        self.l_maior = QLabel()
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setObjectName('tam')
        self.slider.setRange(TAM_MIN, TAM_MAX)
        self.slider.setValue(int(self.cfg['tam']))
        self.slider.setFixedWidth(110)
        self.slider.setToolTip('Tamanho das miniaturas')
        self.slider.valueChanged.connect(self.mudar_tam)
        ht.addWidget(self.l_menor)
        ht.addWidget(self.slider)
        ht.addWidget(self.l_maior)
        h.addWidget(self.w_tam)
        self.seg = Segmentos(['grade', 'lista'], ['Ícones (⌘1)', 'Lista (⌘2)'])
        self.seg.mudou.connect(self.mudar_vista)
        h.addWidget(self.seg)
        vc.addWidget(cab)
        self.paginas = QStackedWidget()
        self.vazio = PaginaVazia()
        self.vazio.acionado.connect(lambda: self.escolher(self.atual, forcar=True) if self.atual else
                                    self.atualizar_dispositivos(scanners=True))
        self.vistas = QStackedWidget()
        self.grade = Grade(self)
        self.grade.definir_tam(self.cfg['tam'])
        self.grade.selecao_mudou.connect(self._selecao_mudou)
        self.grade.abrir.connect(self.visualizacao_rapida)
        self.lista = Lista(self)
        self.lista.setObjectName('lista')
        self.lista.itemSelectionChanged.connect(self._selecao_mudou)
        self.lista.abrir.connect(self.visualizacao_rapida)
        self.vistas.addWidget(self.grade)
        self.vistas.addWidget(self.lista)
        midia = QWidget()
        vm = QVBoxLayout(midia)
        vm.setContentsMargins(0, 0, 0, 0)
        vm.setSpacing(0)
        vm.addWidget(self.vistas, 1)
        vm.addWidget(self._rodape())
        self.p_midia = midia
        self.scanner = PainelScanner(self)
        self.paginas.addWidget(self.vazio)
        self.paginas.addWidget(midia)
        self.paginas.addWidget(self.scanner)
        vc.addWidget(self.paginas, 1)
        self.sp.addWidget(col)
        self.sp.setStretchFactor(1, 1)
        self.sp.setSizes([220, 860])
        self.mudar_vista(int(self.cfg['vista']), gravar=False)
        if not self.cfg.get('lateral', True):
            self.alternar_lateral()

    def _rodape(self):
        w = Fundo('barra', ('cima',))
        w.setObjectName('rodape')
        w.setFixedHeight(54)
        h = QHBoxLayout(w)
        h.setContentsMargins(16, 8, 16, 8)
        h.setSpacing(10)
        self.ch_apagar = Caixa('Apagar após importar')
        self.ch_apagar.setChecked(False)            # sempre desligado ao abrir; não é guardado
        self.ch_apagar.setToolTip('Apaga do dispositivo o que for importado (pede confirmação)')
        h.addWidget(self.ch_apagar)
        h.addStretch(1)
        self.pilha_rodape = QStackedWidget()
        normal = QWidget()
        hn = QHBoxLayout(normal)
        hn.setContentsMargins(0, 0, 0, 0)
        hn.setSpacing(8)
        lb = Rotulo('Importar para:')
        lb.setObjectName('rotulo')
        hn.addWidget(lb)
        self.c_destino = Escolha()
        self.c_destino.setObjectName('destino')
        self.c_destino.setMinimumWidth(170)
        self.c_destino.activated.connect(self._destino_escolhido)
        hn.addWidget(self.c_destino)
        hn.addSpacing(10)
        self.b_importar = QPushButton('Importar')
        self.b_importar.setObjectName('texto')
        self.b_importar.clicked.connect(lambda: self.importar(False))
        self.b_tudo = QPushButton('Importar Tudo')
        self.b_tudo.setObjectName('principal')
        self.b_tudo.clicked.connect(lambda: self.importar(True))
        hn.addWidget(self.b_importar)
        hn.addWidget(self.b_tudo)
        andamento = QWidget()
        ha = QHBoxLayout(andamento)
        ha.setContentsMargins(0, 0, 0, 0)
        ha.setSpacing(10)
        self.l_andamento = Rotulo('')
        self.l_andamento.setMinimumWidth(160)
        self.l_andamento.setObjectName('rotulo')
        self.barra_imp = QProgressBar()
        self.barra_imp.setTextVisible(False)
        self.barra_imp.setFixedSize(220, 6)
        self.b_parar = QPushButton('Parar')
        self.b_parar.setObjectName('texto')
        self.b_parar.clicked.connect(self.parar_importacao)
        ha.addWidget(self.l_andamento)
        ha.addWidget(self.barra_imp)
        ha.addWidget(self.b_parar)
        self.pilha_rodape.addWidget(normal)
        self.pilha_rodape.addWidget(andamento)
        h.addWidget(self.pilha_rodape)
        return w

    def encher_destinos(self):
        c = self.c_destino
        c.blockSignals(True)
        c.clear()
        for k, n, s in DESTINOS:
            c.addItem(icone(s, AZUL, 16), n, k)
        for o in self.cfg.get('outras', [])[-4:]:
            c.addItem(icone('pasta', AZUL), os.path.basename(o.rstrip('/')) or o, o)
        c.insertSeparator(c.count())
        c.addItem('Outra…', 'outra')
        i = c.findData(self.cfg.get('destino', 'imagens'))
        c.setCurrentIndex(i if i >= 0 else 0)
        c.blockSignals(False)

    def _destino_escolhido(self, i):
        k = self.c_destino.itemData(i)
        if k == 'outra':
            d = self.escolher_pasta()
            if d:
                self.cfg['outras'] = ([o for o in self.cfg.get('outras', []) if o != d] + [d])[-4:]
                self.cfg['destino'] = d
            self.encher_destinos()
        else:
            self.cfg['destino'] = k
        self._gravar_cfg()

    def escolher_pasta(self):
        if os.environ.get('POMAR_CAPTURA_SEM_DIALOGO'):
            return os.environ.get('POMAR_CAPTURA_PASTA_ESCOLHIDA') or None
        return QFileDialog.getExistingDirectory(self, 'Escolha a pasta', D.pasta_imagens()) or None

    def _menus(self):
        mb = self.menuBar()

        def acao(menu, texto, atalho, f):
            a = QAction(texto, self)
            if atalho:
                a.setShortcut(QKeySequence(atalho))
            a.triggered.connect(lambda *_: f())
            menu.addAction(a)
            self.addAction(a)
            return a
        m = mb.addMenu('Arquivo')
        acao(m, 'Importar', 'Ctrl+Return', lambda: self.importar(False))
        acao(m, 'Importar Tudo', 'Ctrl+Shift+Return', lambda: self.importar(True))
        m.addSeparator()
        acao(m, 'Visualizar (Scanner)', None, lambda: self.scanner.visualizar())
        acao(m, 'Digitalizar', None, lambda: self.scanner.digitalizar())
        m.addSeparator()
        acao(m, 'Fechar Janela', 'Ctrl+W', self.close)
        m = mb.addMenu('Editar')
        acao(m, 'Selecionar Tudo', 'Ctrl+A', self.selecionar_tudo)
        acao(m, 'Desmarcar Tudo', 'Ctrl+Alt+A', lambda: self.selecionar([]))
        m = mb.addMenu('Visualizar')
        acao(m, 'como Ícones', 'Ctrl+1', lambda: self.mudar_vista(0))
        acao(m, 'como Lista', 'Ctrl+2', lambda: self.mudar_vista(1))
        m.addSeparator()
        acao(m, 'Aumentar Miniaturas', 'Ctrl++', lambda: self.mudar_tam(self.grade.tam + 20))
        acao(m, 'Aumentar Miniaturas', 'Ctrl+=', lambda: self.mudar_tam(self.grade.tam + 20)).setVisible(False)
        acao(m, 'Diminuir Miniaturas', 'Ctrl+-', lambda: self.mudar_tam(self.grade.tam - 20))
        m.addSeparator()
        acao(m, 'Visualização Rápida', None, self.visualizacao_rapida)
        acao(m, 'Mostrar/Ocultar a Barra Lateral', 'Ctrl+Meta+S', self.alternar_lateral)
        m = mb.addMenu('Dispositivo')
        acao(m, 'Atualizar Dispositivos', 'Ctrl+R', lambda: self.atualizar_dispositivos(scanners=True))
        acao(m, 'Ejetar', 'Ctrl+E', lambda: self.ejetar(self.atual.ident) if self.atual else None)

    # ---------- aparência
    def _aparencia(self):
        escuro = tema_escuro()
        if escuro == self.escuro:
            return
        self.escuro = escuro
        c = self.cores = Cores(escuro)
        QApplication.instance().setPalette(paleta(escuro))
        for w in self.findChildren(Botao) + self.findChildren(Segmentos) + [self.vazio]:
            w.cores = c
            w.update()
        for w in self.findChildren(Fundo) + self.findChildren(Rotulo):
            w.update()
        self.vazio.spinner.cor = c.sub
        self.l_menor.setPixmap(icone('foto', QColor(c.sub), 12, 1.2).pixmap(12, 12))
        self.l_maior.setPixmap(icone('foto', QColor(c.sub), 18, 1.4).pixmap(18, 18))
        chev = chevron(QColor('#ffffff') if escuro else QColor('#3c3c43'),
                       os.path.join(D.dir_cache(), f'chevron-{"escuro" if escuro else "claro"}.png'))
        popup = '#3a3a3c' if escuro else '#ffffff'
        borda = 'rgba(255,255,255,0.10)' if escuro else 'rgba(0,0,0,0.16)'
        botao = '#5a5a5e' if escuro else '#ffffff'
        cab_lista = '#1e1e1e' if escuro else '#ffffff'
        self.setStyleSheet(f"""
            QMainWindow {{ background: {css(c.fundo)}; }}
            QWidget#lateral, QListWidget#lugares, QWidget#cabLateral {{ background: {css(c.lateral)}; }}
            QListWidget#lugares {{ border: none; outline: none; }}
            QWidget#conteudo, QWidget#barra {{ background: {css(c.fundo)}; }}
            QWidget#barra {{ border-bottom: 1px solid {css(c.linha)}; }}
            QWidget#rodape {{ background: {css(c.barra)}; border-top: 1px solid {css(c.linha)}; }}
            QWidget#inspetor {{ background: {css(c.barra)}; border-left: 1px solid {css(c.linha)}; }}
            QSplitter::handle {{ background: {css(c.linha)}; }}
            QLabel#titulo {{ color: {css(c.texto)}; font-size: 15px; font-weight: 600; }}
            QLabel#sub {{ color: {css(c.sub)}; font-size: 11px; }}
            QLabel#rotulo, QCheckBox {{ color: {css(c.texto)}; font-size: 13px; }}
            QCheckBox:disabled {{ color: {css(c.sub)}; }}
            QLabel#scanNome {{ color: {css(c.texto)}; font-size: 15px; font-weight: 600; }}
            QLabel#scanDesc, QLabel#status, QLabel#info {{ color: {css(c.sub)}; font-size: 12px; }}
            QFrame#sep {{ background: {css(c.linha)}; border: none; }}
            QComboBox {{ background: {popup}; color: {css(c.texto)}; border: 1px solid {borda}; border-radius: 6px;
                padding: 3px 26px 3px 8px; font-size: 13px; min-height: 18px; }}
            QComboBox::drop-down {{ border: none; width: 22px; subcontrol-position: center right; }}
            QComboBox::down-arrow {{ image: url({chev}); width: 10px; height: 14px; }}
            QComboBox QAbstractItemView {{ background: {popup}; color: {css(c.texto)}; border: 1px solid {borda};
                selection-background-color: #0a84ff; selection-color: white; outline: none; padding: 4px; }}
            QLineEdit {{ background: {popup}; color: {css(c.texto)}; border: 1px solid {borda}; border-radius: 6px;
                padding: 3px 8px; font-size: 13px; }}
            QLineEdit:focus {{ border: 2px solid rgba(10,132,255,0.6); padding: 2px 7px; }}
            QPushButton#texto {{ color: {css(c.texto)}; background: {botao}; border: 1px solid {borda};
                border-radius: 6px; padding: 4px 14px; font-size: 13px; min-height: 18px; }}
            QPushButton#texto:pressed {{ background: {css(c.hover)}; }}
            QPushButton#principal {{ color: white; background: #0a84ff; border: none; border-radius: 6px;
                padding: 5px 16px; font-size: 13px; font-weight: 600; min-height: 18px; }}
            QPushButton#principal:pressed {{ background: #0060df; }}
            QPushButton#principal:disabled {{ background: {css(c.trilho)}; color: {css(c.sub)}; }}
            QPushButton#texto:disabled {{ color: {css(c.sub)}; background: {'rgba(255,255,255,0.06)' if escuro
                else 'rgba(255,255,255,0.6)'}; border: 1px solid {css(c.linha)}; }}
            QPushButton#link {{ color: #0a84ff; border: none; background: transparent; font-size: 12px;
                padding: 0; text-align: left; }}
            QToolButton {{ border: none; }}
            QProgressBar {{ background: {css(c.trilho)}; border: none; border-radius: 3px; }}
            QProgressBar::chunk {{ background: #0a84ff; border-radius: 3px; }}
            QTreeWidget#lista {{ background: {css(c.fundo)}; border: none; outline: none; color: {css(c.texto)}; }}
            QHeaderView::section {{ background: {cab_lista}; color: {css(c.sub)}; border: none;
                border-bottom: 1px solid {css(c.linha)}; border-right: 1px solid {css(c.linha)};
                padding: 4px 8px; font-size: 12px; font-weight: 500; }}
            QSlider::groove:horizontal {{ height: 4px; background: {css(c.trilho)}; border-radius: 2px; }}
            QSlider::handle:horizontal {{ background: white; border: 1px solid rgba(0,0,0,0.25); width: 16px;
                height: 16px; margin: -7px 0; border-radius: 8px; }}
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {'rgba(255,255,255,70)' if escuro else 'rgba(0,0,0,60)'};
                border-radius: 3px; min-height: 30px; }}
            QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page
                {{ background: none; height: 0; width: 0; }}
            QDialog#rapida {{ background: {css(c.fundo)}; }}
        """ + css_formularios(escuro))
        self.encher_destinos()
        if self.scanner.scanner:
            self.scanner.encher_destinos()
        self.update()

    def changeEvent(self, e):
        if e.type() == QEvent.ApplicationPaletteChange and not getattr(self, '_pintando', False):
            self._pintando = True
            esc, self.escuro = self.escuro, None
            self._aparencia() if tema_escuro() != esc else setattr(self, 'escuro', esc)
            self._pintando = False
        super().changeEvent(e)

    # ---------- dispositivos
    def _vigiar(self):
        atuais = set(self.vigia.directories())
        novos = [p for p in D.pastas_vigiadas() if p not in atuais]
        if novos:
            self.vigia.addPaths(novos)

    def _algo_mudou(self, caminho):
        if caminho.startswith('/dev/bus/usb'):
            self._usb_mudou = True
        self._vigiar()
        self.adiar.start()

    def atualizar_dispositivos(self, scanners=False):
        self._usb_mudou = False
        t = Trabalho(lambda _p, _c: D.descobrir_dispositivos(), self)
        t.pronto.connect(self._disps_achados)
        t.falhou.connect(self.avisos.append)
        self._iniciar(t)
        if scanners:
            ts = Trabalho(lambda _p, _c: D.descobrir_scanners(), self)
            ts.pronto.connect(self._scanners_achados)
            self._iniciar(ts)

    def _iniciar(self, t):
        self.trabalhos.append(t)
        t.finished.connect(lambda: self.trabalhos.remove(t) if t in self.trabalhos else None)
        t.start()

    def _disps_achados(self, lst):
        antigos = {d.ident: d for d in self.disps}
        self.disps = [antigos.get(d.ident, d) for d in lst]       # mantém os já montados
        self._juntar()

    def _scanners_achados(self, lst):
        antigos = {d.ident: d for d in self.scanners}
        self.scanners = [antigos.get(d.ident, d) for d in lst]
        self._juntar()

    def _juntar(self):
        todos = [d for d in self.disps + self.scanners if not d.compartilhado] + \
                [d for d in self.scanners if d.compartilhado]
        self.disp_por_id = {d.ident: d for d in todos}
        for ident in list(self.cache_itens):
            if ident not in self.disp_por_id:
                del self.cache_itens[ident]
        self.encher_lateral()
        cameras = [d for d in todos if d.tipo != 'scanner']
        auto = self.atual is not None and self.atual.tipo == 'scanner' and not self._escolha_usuario and cameras
        if self.atual and self.atual.ident in self.disp_por_id and not auto:
            self._marcar_lateral(self.atual.ident)
        elif todos:
            # como no Mac: abre a câmera/celular primeiro; o scanner só se não houver outro
            self._escolha_usuario = False
            self.escolher((cameras or todos)[0])
        else:
            self.atual = None
            self.mostrar_vazio()

    def encher_lateral(self):
        lat = self.lateral
        lat.blockSignals(True)
        lat.clear()

        def add(texto, papel, dica=None, ativo=True):
            it = QListWidgetItem(texto)
            it.setData(PAPEL, papel)
            if dica:
                it.setToolTip(dica)
            if not ativo:
                it.setFlags(Qt.NoItemFlags)
            lat.addItem(it)
        locais = [d for d in self.disps + self.scanners if not d.compartilhado]
        rede = [d for d in self.scanners if d.compartilhado]
        add('Dispositivos', 'titulo', ativo=False)
        for d in locais:
            add(d.nome, d.ident, d.detalhe or d.nome)
        if not locais:
            add('Nenhum dispositivo', 'nenhum', ativo=False)
        if rede:
            add('Compartilhados', 'titulo', ativo=False)
            for d in rede:
                add(d.nome, d.ident, d.detalhe)
        lat.blockSignals(False)

    def _marcar_lateral(self, ident):
        self.lateral.blockSignals(True)
        for k in range(self.lateral.count()):
            if self.lateral.item(k).data(PAPEL) == ident:
                self.lateral.setCurrentRow(k)
        self.lateral.blockSignals(False)

    def _lugar_mudou(self, it, _ant=None):
        if it is None:
            return
        d = self.disp_por_id.get(it.data(PAPEL))
        if d and d is not self.atual:
            self._escolha_usuario = True
            self.escolher(d)

    def mostrar_vazio(self):
        self.vazio.definir('conectar', 'Nenhum dispositivo conectado',
                           'Conecte uma câmera, um iPhone, um celular, um cartão de memória ou um scanner.')
        self.paginas.setCurrentWidget(self.vazio)
        self.l_titulo.setText(nome_app())
        self.l_sub.setText('')
        self.w_tam.hide()
        self.seg.hide()

    def escolher(self, d, forcar=False):
        if d is None:
            return
        self.atual = d
        self._marcar_lateral(d.ident)
        self.l_titulo.setText(d.nome)
        self.pixmaps.clear()
        self.pedidos.clear()
        if d.tipo == 'scanner':
            self.w_tam.hide()
            self.seg.hide()
            self.l_sub.setText('Scanner de rede' if d.compartilhado else 'Scanner')
            if d.opcoes is None:
                self.vazio.definir(None, f'Abrindo “{d.nome}”…', girando=True)
                self.paginas.setCurrentWidget(self.vazio)
                t = Trabalho(lambda _p, _c, d=d: D.ler_opcoes(
                    D.rodar(['scanimage', '-d', d.dispositivo, '-A'], timeout=30)[1]), self)
                t.pronto.connect(lambda op, d=d: self._opcoes_lidas(d, op))
                self._iniciar(t)
            else:
                self.scanner.definir(d)
                self.paginas.setCurrentWidget(self.scanner)
            return
        self.seg.show()
        if d.ident in self.cache_itens and not forcar:
            self._mostrar_itens(d, self.cache_itens[d.ident])
            return
        self.w_tam.hide()
        self.l_sub.setText('')
        self.vazio.definir(None, f'Lendo “{d.nome}”…', girando=True)
        self.paginas.setCurrentWidget(self.vazio)

        def ler(_p, cancelado, d=d):
            msg = d.preparar()
            if msg:
                return ('erro', msg)
            return ('ok', d.listar(cancelado))
        t = Trabalho(ler, self)
        t.pronto.connect(lambda r, d=d: self._lidos(d, r))
        t.falhou.connect(lambda m, d=d: self._lidos(d, ('erro', m)))
        self._iniciar(t)

    def _opcoes_lidas(self, d, op):
        d.opcoes = op
        if self.atual is d:
            self.scanner.definir(d)
            self.paginas.setCurrentWidget(self.scanner)

    def _lidos(self, d, r):
        if r[0] == 'ok':
            self.cache_itens[d.ident] = r[1]
        if self.atual is not d:
            return
        if r[0] == 'erro':
            self.vazio.definir(simbolo_disp(d), f'“{d.nome}” não está disponível', r[1], 'Tentar de Novo')
            self.paginas.setCurrentWidget(self.vazio)
            return
        self._mostrar_itens(d, r[1])

    def _mostrar_itens(self, d, itens):
        self.itens = sorted(itens, key=lambda i: (i.mtime, i.nome))
        if not self.itens:
            self.vazio.definir(simbolo_disp(d), 'Nenhuma foto ou vídeo', D.sem_dcim(d.tipo))
            self.paginas.setCurrentWidget(self.vazio)
            self.w_tam.hide()
            self.l_sub.setText('0 itens')
            return
        self.grade.definir(self.itens)
        self.lista.definir(self.itens)
        self.paginas.setCurrentWidget(self.p_midia)
        self.w_tam.setVisible(self.vistas.currentIndex() == 0)
        self._selecao_mudou()

    def _atualizar_sub(self):
        if self.paginas.currentWidget() is not self.p_midia:
            return
        n = len(self.itens)
        imp = sum(1 for i in self.itens if self.importado(i))
        sel = len(self.indices_selecionados())
        txt = f'{sel} de {n} selecionados' if sel else f'{n} ite{"m" if n == 1 else "ns"}'
        if imp:
            txt += f' · {imp} já importado{"s" if imp > 1 else ""}'
        self.l_sub.setText(txt)

    def ejetar(self, ident):
        d = self.disp_por_id.get(ident)
        if not d or not d.pode_ejetar:
            return
        self.registrar_comando(['ejetar', d.ident])
        t = Trabalho(lambda _p, _c, d=d: d.ejetar(), self)
        t.pronto.connect(lambda ok, d=d: (self.avisos.append(f'ejetado {d.nome}' if ok else
                                                             f'não ejetou {d.nome}'),
                                          self.atualizar_dispositivos()))
        self._iniciar(t)

    # ---------- miniaturas
    def importado(self, it):
        return self.historico.contem(it)

    def pixmap(self, it):
        return self.pixmaps.get(it.chave)

    def pedir(self, it):
        if it.chave in self.pedidos or it.chave in self.pixmaps or not self.atual:
            return
        self.pedidos.add(it.chave)
        lento = self.atual.origem in ('gphoto2', 'gio', 'ifuse', 'gvfs')
        (self.pool_lento if lento else self.pool).start(TarefaMini(self.atual, it, self.sinais))

    def _mini_pronta(self, chave, img):
        if chave not in self.pedidos:
            return                                  # de um dispositivo anterior
        self.pixmaps[chave] = QPixmap.fromImage(img) if not img.isNull() else QPixmap()
        if len(self.pixmaps) > 3000:
            for k in list(self.pixmaps)[:500]:
                self.pixmaps.pop(k, None)
                self.pedidos.discard(k)
        self.grade.viewport().update()
        self.lista.viewport().update()

    # ---------- vista
    def mudar_vista(self, i, gravar=True):
        sel = self.indices_selecionados() if hasattr(self, 'lista') else []
        self.vistas.setCurrentIndex(i)
        self.seg.definir(i)
        self.w_tam.setVisible(i == 0 and self.paginas.currentWidget() is self.p_midia)
        self.selecionar(sel)
        if gravar:
            self.cfg['vista'] = i
            self._gravar_cfg()

    def mudar_tam(self, t):
        t = max(TAM_MIN, min(TAM_MAX, int(t)))
        if self.slider.value() != t:
            self.slider.setValue(t)
            return
        self.grade.definir_tam(t)
        self.cfg['tam'] = t
        self._gravar_cfg()

    def alternar_lateral(self):
        vis = self.w_lateral.isHidden()
        self.w_lateral.setVisible(vis)
        self.b_mostrar_lateral.setVisible(not vis)
        self.cfg['lateral'] = vis
        self._gravar_cfg()

    def indices_selecionados(self):
        if self.vistas.currentIndex() == 0:
            return sorted(self.grade.sel)
        return self.lista.indices()

    def selecionar(self, indices):
        indices = list(indices)
        self.grade.sel = set(indices)
        self.grade.viewport().update()
        self.lista.blockSignals(True)
        self.lista.selecionar(indices)
        self.lista.blockSignals(False)
        self._selecao_mudou()

    def selecionar_tudo(self):
        if self.paginas.currentWidget() is self.p_midia:
            self.selecionar(range(len(self.itens)))

    def _selecao_mudou(self):
        n = len(self.indices_selecionados())
        ocupado = self.importando is not None
        self.b_importar.setEnabled(n > 0 and not ocupado)
        self.b_tudo.setEnabled(bool(self.itens) and not ocupado)
        self.b_importar.setText(f'Importar {n}' if n > 1 else 'Importar')
        self._atualizar_sub()

    def visualizacao_rapida(self):
        sel = self.indices_selecionados()
        if sel:
            Rapida(self, self.itens[sel[0]]).exec_()

    # ---------- importar
    def perguntar(self, titulo, texto, botao):
        """Confirmação no estilo do Mac. Os testes trocam este método."""
        if os.environ.get('POMAR_CAPTURA_SEM_DIALOGO'):
            return False
        m = QMessageBox(self)
        m.setIcon(QMessageBox.Warning)
        m.setWindowTitle(nome_app())
        m.setText(titulo)
        m.setInformativeText(texto)
        ok = m.addButton(botao, QMessageBox.DestructiveRole)
        cancelar = m.addButton('Cancelar', QMessageBox.RejectRole)
        m.setDefaultButton(cancelar)
        m.exec_()
        return m.clickedButton() is ok

    def importar(self, tudo=False):
        if self.importando or not self.atual or self.atual.tipo == 'scanner':
            return None
        idx = range(len(self.itens)) if tudo else self.indices_selecionados()
        itens = [self.itens[i] for i in idx]
        if not itens:
            return None
        escolha = self.c_destino.currentData() or 'imagens'
        if escolha == 'outra':
            escolha = 'imagens'
        apagar = self.ch_apagar.isChecked()
        confirmado = False
        if apagar:
            n = len(itens)
            confirmado = self.perguntar(
                f'Apagar {n} ite{"m" if n == 1 else "ns"} de “{self.atual.nome}” depois de importar?',
                'Os originais serão apagados do dispositivo assim que as cópias forem conferidas. '
                'Esta ação não pode ser desfeita.', 'Importar e Apagar')
            if not confirmado:
                return None
        disp, hist = self.atual, self.historico
        t = Trabalho(lambda prog, canc: D.importar(disp, itens, escolha, hist, apagar, confirmado, prog, canc), self)
        self.importando = t
        t.andou.connect(self._andou)
        t.pronto.connect(lambda r: self._importou(disp, escolha, r))
        t.falhou.connect(lambda m: self._importou(disp, escolha, None, m))
        self.barra_imp.setRange(0, len(itens))
        self.barra_imp.setValue(0)
        self.l_andamento.setText(f'Importando 1 de {len(itens)}…')
        self.pilha_rodape.setCurrentIndex(1)
        self.ch_apagar.setEnabled(False)
        self._selecao_mudou()
        self._iniciar(t)
        return t

    def _andou(self, feito, total, _nome):
        self.barra_imp.setValue(feito)
        self.l_andamento.setText(f'Importando {min(total, feito + 1)} de {total}…')
        self.grade.viewport().update()

    def parar_importacao(self):
        if self.importando:
            self.importando.parar = True

    def _importou(self, disp, escolha, res, erro=None):
        self.importando = None
        self.pilha_rodape.setCurrentIndex(0)
        self.ch_apagar.setEnabled(True)
        self.ultimo_resultado = res
        if res is None:
            self.avisos.append(f'erro: {erro}')
            self._selecao_mudou()
            self.l_sub.setText(f'A importação falhou: {erro}')
            return
        if res.apagados:
            fora = {i.chave for i in res.apagados}
            itens = [i for i in self.cache_itens.get(disp.ident, []) if i.chave not in fora]
            self.cache_itens[disp.ident] = itens
            if self.atual is disp:
                self._mostrar_itens(disp, itens)
        self.grade.viewport().update()
        self.lista.viewport().update()
        self._selecao_mudou()
        n = len(res.copiados)
        msg = f'{n} importado{"s" if n != 1 else ""}'
        if res.pulados:
            msg += f', {len(res.pulados)} já importado{"s" if len(res.pulados) > 1 else ""} antes'
        if res.apagados:
            msg += f', {len(res.apagados)} apagado{"s" if len(res.apagados) > 1 else ""} do dispositivo'
        if res.erros:
            msg += f', {len(res.erros)} com erro'
        self.avisos.append(msg)
        self.l_sub.setText(msg)
        QTimer.singleShot(7000, self._atualizar_sub)
        if escolha == 'fotos' and res.copiados:
            self.abrir_programa(['macbook-fotos'])

    # ---------- programas externos
    def registrar_comando(self, cmd):
        self.comandos.append(list(cmd))

    def abrir_programa(self, cmd):
        self.registrar_comando(cmd)
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            except OSError:
                pass

    def closeEvent(self, e):
        for t in list(self.trabalhos):
            t.parar = True
        for t in list(self.trabalhos):
            t.wait(3000)
        if self.scanner.proc:
            self.scanner.proc.kill()
            self.scanner.proc.waitForFinished(2000)
        self.pool.clear()
        self.pool_lento.clear()
        self.pool.waitForDone(3000)
        self.pool_lento.waitForDone(3000)
        for d in self.disps:
            if d.origem == 'ifuse':
                d.ejetar()
        super().closeEvent(e)


def main():
    if '--version' in sys.argv:
        print(__version__)
        return 0
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    if hasattr(QImageReader, 'setAllocationLimit'):
        QImageReader.setAllocationLimit(1024)
    app = QApplication(sys.argv)
    app.setApplicationName('macbook-captura-imagem')
    app.setApplicationDisplayName(nome_app())
    app.setDesktopFileName('macbook-captura-imagem')
    ic = QIcon.fromTheme('macbook-captura-imagem')
    if ic.isNull() and os.path.isfile(os.path.join(AQUI, 'macbook-captura-imagem.svg')):
        ic = QIcon(os.path.join(AQUI, 'macbook-captura-imagem.svg'))
    app.setWindowIcon(ic)
    try:
        import macmenu
        macmenu.instalar(app)
    except Exception:          # noqa: BLE001
        pass
    from PyQt5.QtNetwork import QLocalServer, QLocalSocket
    servidor = f'macbook-captura-imagem-{os.getuid()}'
    s = QLocalSocket()
    s.connectToServer(servidor)
    if s.waitForConnected(300):                # já aberto: só traz a janela para a frente
        s.write(b'mostrar')
        s.flush()
        s.waitForBytesWritten(300)
        return 0
    j = Janela()
    QLocalServer.removeServer(servidor)
    srv = QLocalServer()
    srv.listen(servidor)

    def focar():
        j.showNormal() if j.isMinimized() else j.show()
        j.raise_()
        j.activateWindow()

    def nova():
        con = srv.nextPendingConnection()
        con.readyRead.connect(lambda: (con.readAll(), focar()))
    srv.newConnection.connect(nova)
    j.show()
    rc = app.exec_()
    # Um Trabalho que não parou no closeEvent (scanimage, gphoto2 travados): destruir o QThread rodando aborta o
    # processo ("QThread: Destroyed while thread is still running"). Sai direto, sem a faxina do Python.
    if any(t.isRunning() for t in j.trabalhos):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(rc)
    return rc


if __name__ == '__main__':
    sys.exit(main())

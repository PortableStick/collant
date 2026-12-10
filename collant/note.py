"""La fenêtre post-it."""

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QCursor, QDesktopServices, QFont, QIcon, QImage, QImageReader, QKeySequence, QPainter,
    QPainterPath, QPalette, QPen, QPixmap, QShortcut, QTextBlockFormat, QTextCharFormat,
    QTextCursor, QTextDocument, QTextDocumentFragment, QTextFormat, QTextImageFormat,
    QTextListFormat,
)
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMenu, QSizeGrip, QTextEdit, QToolButton, QVBoxLayout,
    QWidget,
)

from .markdown import CHEATSHEET, LOOKS_LIKE_MD, MarkdownEngine, block_kind
from .store import DATA_DIR

COLORS = {
    "jaune": "#fff59d",
    "orange": "#ffcc80",
    "rose": "#f8bbd0",
    "violet": "#d1c4e9",
    "bleu": "#b3e5fc",
    "vert": "#c5e1a5",
    "gris": "#e0e0e0",
    "nuit": "#37474f",
}
EDGE = 6          # largeur de la zone de redimensionnement sur les bords
TITLE_H = 28
RADIUS = 7        # coins arrondis
DISPLAY_MAX = 1000  # largeur max (px) d'une image gardée en mémoire pour l'affichage
FOLD = 16         # coin corné en bas à droite (c'est aussi la poignée de redimensionnement)
PLACEHOLDER = "Écris ici…\n\n# titre   - liste   [ ] tâche\n**gras**   *italique*   `code`"


def paint_icon(kind, color, size=40):
    """Icônes dessinées à la main : pas de dépendance aux polices emoji."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), size / 11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    s = size
    if kind == "new":
        p.drawLine(QPointF(s * .5, s * .22), QPointF(s * .5, s * .78))
        p.drawLine(QPointF(s * .22, s * .5), QPointF(s * .78, s * .5))
    elif kind == "close":
        p.drawLine(QPointF(s * .28, s * .28), QPointF(s * .72, s * .72))
        p.drawLine(QPointF(s * .72, s * .28), QPointF(s * .28, s * .72))
    elif kind == "menu":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for x in (.25, .5, .75):
            p.drawEllipse(QPointF(s * x, s * .5), s * .07, s * .07)
    elif kind in ("pin", "pinned"):
        # punaise vue de biais
        p.save()
        p.translate(s * .5, s * .5)
        p.rotate(35)
        p.translate(-s * .5, -s * .5)
        if kind == "pinned":
            p.setBrush(QColor("#e53935"))
        p.drawRoundedRect(QRectF(s * .36, s * .12, s * .28, s * .3), s * .05, s * .05)
        p.drawLine(QPointF(s * .24, s * .46), QPointF(s * .76, s * .46))
        p.drawLine(QPointF(s * .5, s * .46), QPointF(s * .5, s * .88))
        p.restore()
    elif kind == "calc":
        p.drawRoundedRect(QRectF(s * .24, s * .12, s * .52, s * .76), s * .08, s * .08)
        p.drawRect(QRectF(s * .34, s * .22, s * .32, s * .14))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for row in (.5, .63, .76):
            for col in (.38, .5, .62):
                p.drawEllipse(QPointF(s * col, s * row), s * .035, s * .035)
    elif kind == "shot":
        p.drawRoundedRect(QRectF(s * .14, s * .3, s * .72, s * .5), s * .08, s * .08)
        p.drawLine(QPointF(s * .38, s * .3), QPointF(s * .44, s * .2))
        p.drawLine(QPointF(s * .44, s * .2), QPointF(s * .56, s * .2))
        p.drawLine(QPointF(s * .56, s * .2), QPointF(s * .62, s * .3))
        p.drawEllipse(QPointF(s * .5, s * .55), s * .13, s * .13)
    p.end()
    return QIcon(pm)


def swatch(hexa, size=14):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(hexa).darker(140), 1))
    p.setBrush(QColor(hexa))
    p.drawRoundedRect(QRectF(1, 1, size - 2, size - 2), 3, 3)
    p.end()
    return QIcon(pm)


def text_color(bg):
    return "#eceff1" if QColor(bg).lightness() < 110 else "#212121"


class NoteEdit(QTextEdit):
    """Zone de texte qui accepte les images collées / glissées et les cases à cocher."""

    image_inserted = Signal()

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setAcceptRichText(True)
        self.setFrameStyle(0)
        self.document().setBaseUrl(QUrl.fromLocalFile(str(DATA_DIR) + "/"))
        self.document().setDocumentMargin(8)
        self._natural = {}  # src -> QSize d'origine de l'image
        self.md = MarkdownEngine(self)
        self.setPlaceholderText(PLACEHOLDER)
        self.viewport().setMouseTracking(True)

    # --- images ---------------------------------------------------------
    def canInsertFromMimeData(self, source):
        return source.hasImage() or self._local_images(source) or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if source.hasImage():
            img = QImage(source.imageData())
            if not img.isNull():
                self.insert_image(img)
                return
        files = self._local_images(source)
        if files:
            for f in files:
                img = QImage(f)
                if not img.isNull():
                    self.insert_image(img)
            return
        # texte riche collé depuis un navigateur : on garde la mise en forme simple
        # mais pas les couleurs de fond / polices bizarres
        if source.hasFormat("application/x-qrichtext"):
            # copier/coller d'une note à l'autre : on garde tout
            super().insertFromMimeData(source)
            return
        text = source.text() if source.hasText() else ""
        if text and LOOKS_LIKE_MD.search(text):
            # du Markdown collé (README, notes…) : on le met en forme directement
            self.textCursor().insertFragment(QTextDocumentFragment.fromMarkdown(text))
            self.md.normalize()
            return
        if text:
            # texte riche d'un navigateur : on ne garde que le texte, pas les polices / couleurs
            self.insertPlainText(text)
            return
        super().insertFromMimeData(source)

    def paste_plain(self):
        text = self.window().app.clipboard().text()
        if text:
            self.insertPlainText(text)

    def to_markdown(self):
        # le HTML ne garde pas le niveau de citation : on le remet avant l'export
        doc = self.document().clone()
        block = doc.begin()
        while block.isValid():
            if block_kind(block) == "quote":
                c = QTextCursor(block)
                bf = block.blockFormat()
                bf.setProperty(QTextFormat.BlockQuoteLevel, 1)
                c.setBlockFormat(bf)
            block = block.next()
        return doc.toMarkdown().replace("\ufffc", "").strip() + "\n"

    @staticmethod
    def _local_images(source):
        if not source.hasUrls():
            return []
        exts = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
        return [u.toLocalFile() for u in source.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(exts)]

    def insert_image(self, img):
        rel, path = self.store.new_image_path()
        img.save(str(path), "PNG")
        self._natural[rel] = img.size()
        fmt = QTextImageFormat()
        fmt.setName(rel)
        w = self._fit_width(img.width())
        fmt.setWidth(w)
        fmt.setHeight(w * img.height() / img.width())
        cur = self.textCursor()
        if cur.positionInBlock() > 0:
            cur.insertBlock()
        cur.insertImage(fmt)
        cur.insertBlock()
        self.setTextCursor(cur)
        self.image_inserted.emit()

    def _fit_width(self, natural):
        avail = max(40, self.viewport().width() - 2 * int(self.document().documentMargin()) - 4)
        return min(natural, avail)

    def _natural_size(self, src):
        if src not in self._natural:
            # on lit juste l'en-tête du fichier, sans décoder l'image
            size = QImageReader(str(DATA_DIR / src)).size()
            self._natural[src] = size if size.isValid() else None
        return self._natural[src]

    def loadResource(self, kind, url):
        """Les images sont gardées en mémoire en taille réduite : une capture 2560x1600
        décodée pèse ~16 Mo, alors qu'elle s'affiche sur quelques centaines de pixels.
        L'original reste sur le disque (double-clic pour l'ouvrir)."""
        path = url.toLocalFile() if url.isLocalFile() else str(DATA_DIR / url.path())
        if kind == QTextDocument.ImageResource and path.startswith(str(DATA_DIR)):
            reader = QImageReader(path)
            size = reader.size()
            if size.isValid() and size.width() > DISPLAY_MAX:
                reader.setScaledSize(size.scaled(DISPLAY_MAX, size.height(), Qt.KeepAspectRatio))
            img = reader.read()
            if not img.isNull():
                return img
        return super().loadResource(kind, url)

    def fit_images(self):
        """Adapte la largeur des images à la largeur de la note."""
        doc = self.document()
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid() and frag.charFormat().isImageFormat():
                    fmt = frag.charFormat().toImageFormat()
                    nat = self._natural_size(fmt.name())
                    if nat and nat.width() > 0:
                        w = self._fit_width(nat.width())
                        h = w * nat.height() / nat.width()
                        if abs(fmt.width() - w) > 1 or abs(fmt.height() - h) > 1:
                            fmt.setWidth(w)
                            fmt.setHeight(h)
                            cur = QTextCursor(doc)
                            cur.setPosition(frag.position())
                            cur.setPosition(frag.position() + frag.length(), QTextCursor.KeepAnchor)
                            cur.setCharFormat(fmt)
                it += 1
            block = block.next()

    def image_at(self, pos):
        cur = self.cursorForPosition(pos)
        for p in (cur.position(), cur.position() - 1):
            if p < 0:
                continue
            c = QTextCursor(self.document())
            c.setPosition(p)
            c.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
            fmt = c.charFormat()
            if fmt.isImageFormat():
                return fmt.toImageFormat().name()
        return None

    # --- cases à cocher -------------------------------------------------
    def toggle_checklist(self):
        cur = self.textCursor()
        block = cur.block()
        if block.blockFormat().marker() != QTextBlockFormat.MarkerType.NoMarker:
            # on enlève la case et on sort de la liste
            cur.beginEditBlock()
            lst = cur.currentList()
            if lst:
                lst.remove(cur.block())
            fmt = cur.blockFormat()
            fmt.setMarker(QTextBlockFormat.MarkerType.NoMarker)
            fmt.setIndent(0)
            cur.setBlockFormat(fmt)
            cur.endEditBlock()
            return
        lf = QTextListFormat()
        lf.setStyle(QTextListFormat.Style.ListDisc)
        cur.createList(lf)
        fmt = cur.blockFormat()
        fmt.setMarker(QTextBlockFormat.MarkerType.Unchecked)
        cur.setBlockFormat(fmt)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and e.modifiers() & Qt.ControlModifier:
            href = self.anchorAt(e.position().toPoint())
            if href:
                QDesktopServices.openUrl(QUrl(href))
                return
        if e.button() == Qt.LeftButton:
            cur = self.cursorForPosition(e.position().toPoint())
            block = cur.block()
            marker = block.blockFormat().marker()
            if marker != QTextBlockFormat.MarkerType.NoMarker:
                start = QTextCursor(block)
                if e.position().x() < self.cursorRect(start).left():
                    fmt = block.blockFormat()
                    fmt.setMarker(
                        QTextBlockFormat.MarkerType.Unchecked
                        if marker == QTextBlockFormat.MarkerType.Checked
                        else QTextBlockFormat.MarkerType.Checked
                    )
                    start.setBlockFormat(fmt)
                    return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        on_link = bool(self.anchorAt(pos))
        self.viewport().setCursor(Qt.PointingHandCursor if on_link else Qt.IBeamCursor)
        self.viewport().setToolTip("Ctrl+clic pour ouvrir le lien" if on_link else "")
        super().mouseMoveEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Backspace and self.md.on_backspace():
            return
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            if self.md.on_enter():
                return
        # Entrée sur une ligne cochable vide = on sort de la liste
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            block = self.textCursor().block()
            if block.blockFormat().marker() != QTextBlockFormat.MarkerType.NoMarker:
                if block.text() == "":
                    self.toggle_checklist()
                    return
                super().keyPressEvent(e)
                cur = self.textCursor()
                fmt = cur.blockFormat()
                fmt.setMarker(QTextBlockFormat.MarkerType.Unchecked)
                cur.setBlockFormat(fmt)
                return
        super().keyPressEvent(e)
        if e.text() and not e.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self.md.after_char(e.text())

    def mouseDoubleClickEvent(self, e):
        src = self.image_at(e.position().toPoint())
        if src:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR / src)))
            return
        super().mouseDoubleClickEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.parent().window().zoom(1 if e.angleDelta().y() > 0 else -1)
            return
        super().wheelEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit_images()


class TitleBar(QWidget):
    def __init__(self, note):
        super().__init__(note)
        self.note = note
        self.setFixedHeight(TITLE_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 0)
        lay.setSpacing(1)

        def btn(kind, tip, slot):
            b = QToolButton(self)
            b.setProperty("kind", kind)
            b.setIconSize(QSize(16, 16))
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            lay.addWidget(b)
            return b

        self.new_btn = btn("new", "Nouvelle note  (Ctrl+N)", note.app.new_note)
        self.pin_btn = btn("pin", "Toujours au-dessus  (Ctrl+T)", note.toggle_pinned)
        self.shot_btn = btn("shot", "Capture d'écran  (Ctrl+Shift+S)", note.capture)
        self.calc_btn = btn("calc", "Calculatrice NumWorks  (Ctrl+K)", note.app.toggle_calc)
        self.title = QLabel(self)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.title, 1)
        self.menu_btn = btn("menu", "Options", note.show_menu)
        self.close_btn = btn("close", "Supprimer la note  (Ctrl+Shift+Suppr)\nrécupérable via « Restaurer »", note.delete)

    def set_buttons_visible(self, show):
        for b in (self.new_btn, self.shot_btn, self.calc_btn, self.menu_btn, self.close_btn):
            b.setVisible(show)
        # la punaise reste visible quand la note est épinglée, c'est l'indicateur
        self.pin_btn.setVisible(show or self.note.data.get("pinned", False))

    def recolor(self, fg, pinned):
        for b in (self.new_btn, self.pin_btn, self.shot_btn, self.calc_btn, self.menu_btn, self.close_btn):
            kind = b.property("kind")
            if kind == "pin" and pinned:
                kind = "pinned"
            b.setIcon(paint_icon(kind, fg))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.note.windowHandle().startSystemMove()
        elif e.button() == Qt.MiddleButton:
            self.note.hide_note()

    def mouseDoubleClickEvent(self, e):
        self.note.toggle_rolled()

    def contextMenuEvent(self, e):
        self.note.show_menu(e.globalPos())


class FramedWindow(QWidget):
    """Le cadre commun aux post-it : coins arrondis, coin corné, redimensionnement par les bords."""

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setMouseTracking(True)

    def frame_color(self):
        return COLORS["jaune"]

    def frame_rolled(self):
        return False

    def paintEvent(self, e):
        bg = QColor(self.frame_color())
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rolled = self.frame_rolled()

        # corps de la note, avec le coin en bas à droite coupé
        path = QPainterPath()
        path.moveTo(r.left() + RADIUS, r.top())
        path.lineTo(r.right() - RADIUS, r.top())
        path.quadTo(r.right(), r.top(), r.right(), r.top() + RADIUS)
        if rolled:
            path.lineTo(r.right(), r.bottom() - RADIUS)
            path.quadTo(r.right(), r.bottom(), r.right() - RADIUS, r.bottom())
        else:
            path.lineTo(r.right(), r.bottom() - FOLD)
            path.lineTo(r.right() - FOLD, r.bottom())
        path.lineTo(r.left() + RADIUS, r.bottom())
        path.quadTo(r.left(), r.bottom(), r.left(), r.bottom() - RADIUS)
        path.lineTo(r.left(), r.top() + RADIUS)
        path.quadTo(r.left(), r.top(), r.left() + RADIUS, r.top())
        p.setPen(QPen(bg.darker(125), 1))
        p.setBrush(bg)
        p.drawPath(path)

        # barre du haut un peu plus foncée
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, 0, self.width(), TITLE_H), bg.darker(106))
        p.restore()

        if not rolled:
            # le coin corné
            fold = QPainterPath()
            fold.moveTo(r.right(), r.bottom() - FOLD)
            fold.lineTo(r.right() - FOLD + 3, r.bottom() - FOLD + 3)
            fold.quadTo(r.right() - FOLD, r.bottom() - FOLD, r.right() - FOLD, r.bottom())
            fold.closeSubpath()
            p.setPen(QPen(bg.darker(135), 1))
            p.setBrush(bg.darker(118))
            p.drawPath(fold)
        p.end()

    # --- redimensionnement par les bords -------------------------------
    def _edges(self, pos):
        r = self.rect()
        e = Qt.Edges()
        if pos.x() <= EDGE:
            e |= Qt.LeftEdge
        if pos.x() >= r.width() - EDGE:
            e |= Qt.RightEdge
        if pos.y() <= 3:
            e |= Qt.TopEdge
        if pos.y() >= r.height() - EDGE:
            e |= Qt.BottomEdge
        return e

    def mouseMoveEvent(self, e):
        edges = self._edges(e.position().toPoint())
        cursors = {
            Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor,
            Qt.TopEdge: Qt.SizeVerCursor, Qt.BottomEdge: Qt.SizeVerCursor,
            Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor, Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
            Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor, Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor,
        }
        self.setCursor(cursors.get(edges, Qt.ArrowCursor))
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            edges = self._edges(e.position().toPoint())
            if edges:
                self.windowHandle().startSystemResize(edges)
                return
            self.windowHandle().startSystemMove()
        super().mousePressEvent(e)


class NoteWindow(FramedWindow):
    changed = Signal(str)

    def __init__(self, app, nid, data):
        super().__init__()
        self.app = app
        self.nid = nid
        self.data = data
        self._hover = False
        self.setMinimumSize(150, TITLE_H + 6)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(EDGE // 2, 0, EDGE // 2, EDGE // 2 + 2)
        lay.setSpacing(0)
        self.bar = TitleBar(self)
        lay.addWidget(self.bar)
        self.edit = NoteEdit(app.store, self)
        lay.addWidget(self.edit, 1)
        # poignée posée à la main sur le coin corné (hors layout)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(FOLD, FOLD)
        self.grip.setToolTip("Glisser pour redimensionner")

        self.edit.setHtml(data.get("html", ""))
        self.edit.document().setModified(False)
        self.edit.textChanged.connect(self._on_text)
        self.edit.image_inserted.connect(self._on_text)

        self._title_timer = QTimer(self, singleShot=True, interval=300, timeout=self._update_title)
        self._fit_timer = QTimer(self, singleShot=True, interval=80, timeout=self.edit.fit_images)
        self._shot_pending = False
        self._full_h = data["h"]

        self._shortcuts()
        self.apply_style()
        self.apply_font()
        self.setWindowOpacity(data.get("opacity", 1.0))
        self.resize(data["w"], data["h"])
        if data.get("x") is not None:
            self.move(data["x"], data["y"])
        self._set_pin_flag(data.get("pinned", False), show=False)
        if data.get("rolled"):
            self._apply_rolled(True)
        self._update_title()
        self._sync_buttons()

    # --- raccourcis -----------------------------------------------------
    def _shortcuts(self):
        def sc(keys, slot):
            s = QShortcut(QKeySequence(keys), self)
            s.setContext(Qt.WindowShortcut)
            s.activated.connect(slot)

        sc("Ctrl+N", self.app.new_note)
        sc("Ctrl+T", self.toggle_pinned)
        sc("Ctrl+Shift+S", self.capture)
        sc("Ctrl+W", self.hide_note)
        sc("Ctrl+Shift+Del", self.delete)
        sc("Ctrl+L", self.edit.toggle_checklist)
        sc("Ctrl+B", lambda: self._fmt_toggle("bold"))
        sc("Ctrl+I", lambda: self._fmt_toggle("italic"))
        sc("Ctrl+U", lambda: self._fmt_toggle("underline"))
        sc("Ctrl+Shift+X", lambda: self._fmt_toggle("strike"))
        sc("Ctrl+=", lambda: self.zoom(1))
        sc("Ctrl++", lambda: self.zoom(1))
        sc("Ctrl+-", lambda: self.zoom(-1))
        sc("Ctrl+0", lambda: self.zoom(0))
        sc("Ctrl+R", self.toggle_rolled)
        sc("Ctrl+K", self.app.toggle_calc)
        sc("Ctrl+Shift+V", self.edit.paste_plain)
        sc("Ctrl+Shift+C", self.copy_markdown)
        for i, name in enumerate(COLORS, start=1):
            sc(f"Ctrl+{i}", lambda n=name: self.set_color(n))

    def _fmt_toggle(self, what):
        cur = self.edit.textCursor()
        cf = cur.charFormat()
        fmt = QTextCharFormat()
        if what == "bold":
            fmt.setFontWeight(QFont.Normal if cf.fontWeight() > QFont.Normal else QFont.Bold)
        elif what == "italic":
            fmt.setFontItalic(not cf.fontItalic())
        elif what == "underline":
            fmt.setFontUnderline(not cf.fontUnderline())
        elif what == "strike":
            fmt.setFontStrikeOut(not cf.fontStrikeOut())
        self.edit.mergeCurrentCharFormat(fmt)

    # --- apparence ------------------------------------------------------
    def apply_style(self):
        bg = COLORS.get(self.data["color"], COLORS["jaune"])
        fg = text_color(bg)
        dark = QColor(bg).darker(115).name()
        light_bg = QColor(bg).lightness() >= 110
        hover = "rgba(0,0,0,30)" if light_bg else "rgba(255,255,255,40)"
        handle = "rgba(0,0,0,55)" if light_bg else "rgba(255,255,255,70)"
        self.edit.setStyleSheet(f"""
            QTextEdit {{ background: transparent; color: {fg}; border: none;
                         selection-background-color: {dark}; selection-color: {fg}; }}
            QScrollBar:vertical {{ width: 6px; background: transparent; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {handle}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
        """)
        self.bar.setStyleSheet(f"""
            QLabel {{ color: {fg}; font-size: 9pt; }}
            QToolButton {{ border: none; padding: 3px; border-radius: 4px; }}
            QToolButton:hover {{ background: {hover}; }}
            QToolButton:pressed {{ background: {handle}; }}
        """)
        self.grip.setStyleSheet("background: transparent;")
        pal = self.edit.palette()
        ph = QColor(fg)
        ph.setAlpha(110)
        pal.setColor(QPalette.PlaceholderText, ph)
        self.edit.setPalette(pal)
        self.bar.recolor(fg, self.data.get("pinned", False))
        self._sync_buttons()
        self.update()

    def frame_color(self):
        return COLORS.get(self.data["color"], COLORS["jaune"])

    def frame_rolled(self):
        return self.data.get("rolled", False)

    def _sync_buttons(self):
        self.bar.set_buttons_visible(self._hover or self.isActiveWindow())

    def enterEvent(self, e):
        self._hover = True
        self._sync_buttons()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self._sync_buttons()
        super().leaveEvent(e)

    def apply_font(self):
        f = self.edit.document().defaultFont()
        f.setPointSize(self.data.get("font_size", 11))
        self.edit.document().setDefaultFont(f)

    def zoom(self, step):
        size = 11 if step == 0 else max(6, min(48, self.data.get("font_size", 11) + step))
        self.data["font_size"] = size
        self.apply_font()
        self.changed.emit(self.nid)

    def set_color(self, name):
        self.data["color"] = name
        self.apply_style()
        self.changed.emit(self.nid)

    def set_opacity(self, val):
        self.data["opacity"] = val
        self.setWindowOpacity(val)
        self.changed.emit(self.nid)

    def _update_title(self):
        text = self.edit.toPlainText().strip().replace("￼", "").strip()
        first = text.splitlines()[0] if text else ""
        if not first and "<img" in self.data.get("html", ""):
            first = "Capture"
        self.setWindowTitle(f"{first or 'Note'} — Collant")
        short = first if len(first) < 28 else first[:26] + "…"
        self.bar.title.setText(short if self.data.get("rolled") else "")

    # --- toujours au-dessus / normal -----------------------------------
    def _set_pin_flag(self, on, show=True):
        visible = self.isVisible()
        geo = self.geometry()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.data["pinned"] = on
        self.apply_style()
        if show and visible:
            self.setGeometry(geo)
            self.show()
            self.raise_()
            self.activateWindow()

    def toggle_pinned(self):
        self._set_pin_flag(not self.data.get("pinned", False))
        self.changed.emit(self.nid)

    # --- repli (juste la barre de titre) ----------------------------------
    def _apply_rolled(self, rolled):
        self.edit.setVisible(not rolled)
        self.grip.setVisible(not rolled)
        if rolled:
            self.setFixedHeight(TITLE_H + EDGE // 2)
        else:
            target = max(self._full_h, 80)
            self.setMinimumHeight(TITLE_H + 6)
            self.setMaximumHeight(16777215)
            self.resize(self.width(), target)

    def toggle_rolled(self):
        rolled = not self.data.get("rolled", False)
        if rolled:
            self._full_h = self.height()
            self.data["h"] = self.height()
        self.data["rolled"] = rolled
        self._apply_rolled(rolled)
        self.update()
        self._update_title()
        self.changed.emit(self.nid)

    # --- capture --------------------------------------------------------
    def capture(self):
        self._shot_pending = True
        self.app.start_capture(self)

    def capture_done(self, path):
        self._shot_pending = False
        if path:
            img = QImage(path)
            if not img.isNull():
                if self.data.get("rolled"):
                    self.toggle_rolled()
                self.edit.insert_image(img)
        self.show()
        self.raise_()
        self.activateWindow()

    # --- menu -----------------------------------------------------------
    def show_menu(self, pos=None):
        m = QMenu(self)
        colors = m.addMenu("Couleur")
        for i, (name, hexa) in enumerate(COLORS.items(), start=1):
            a = colors.addAction(swatch(hexa), f"{name.capitalize()}\tCtrl+{i}")
            a.setCheckable(True)
            a.setChecked(self.data["color"] == name)
            a.triggered.connect(lambda _=False, n=name: self.set_color(n))
        op = m.addMenu("Opacité")
        for v in (1.0, 0.9, 0.75, 0.6, 0.45):
            a = op.addAction(f"{int(v * 100)} %")
            a.setCheckable(True)
            a.setChecked(abs(self.data.get("opacity", 1.0) - v) < 0.01)
            a.triggered.connect(lambda _=False, v=v: self.set_opacity(v))
        m.addSeparator()
        a = m.addAction("Toujours au-dessus\tCtrl+T")
        a.setCheckable(True)
        a.setChecked(self.data.get("pinned", False))
        a.triggered.connect(self.toggle_pinned)
        m.addAction("Replier / déplier\tCtrl+R", self.toggle_rolled)
        m.addAction("Liste à cocher\tCtrl+L", self.edit.toggle_checklist)
        m.addAction("Capture d'écran\tCtrl+Shift+S", self.capture)
        m.addAction("Calculatrice NumWorks\tCtrl+K", self.app.toggle_calc)
        md = m.addMenu("Markdown")
        md.addAction("Copier en Markdown\tCtrl+Shift+C", self.copy_markdown)
        md.addAction("Coller sans mise en forme\tCtrl+Shift+V", self.edit.paste_plain)
        md.addSeparator()
        for syntax, what in CHEATSHEET:
            a = md.addAction(f"{syntax}\t{what}")
            a.setEnabled(False)
        m.addSeparator()
        m.addAction("Copier le texte", self.copy_text)
        m.addAction("Masquer\tCtrl+W", self.hide_note)
        m.addAction("Masquer toutes les notes", self.app.hide_all)
        m.addAction("Restaurer la dernière supprimée", self.app.restore_last)
        m.addSeparator()
        m.addAction("Supprimer\tCtrl+Shift+Suppr", self.delete)
        m.addAction("Quitter Collant", self.app.quit_app)
        m.exec(pos or QCursor.pos())

    def copy_text(self):
        self.app.clipboard().setText(self.edit.toPlainText().replace("￼", ""))

    def copy_markdown(self):
        self.app.clipboard().setText(self.edit.to_markdown())

    def hide_note(self):
        self.data["visible"] = False
        self.hide()
        self.changed.emit(self.nid)

    def delete(self):
        self.app.delete_note(self.nid)

    # --- événements -----------------------------------------------------
    def _on_text(self):
        self.data["html"] = self.edit.toHtml()
        self._title_timer.start()
        self.changed.emit(self.nid)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grip.move(self.width() - FOLD, self.height() - FOLD)
        self.grip.raise_()
        self.data["w"] = self.width()
        if not (self.edit.isHidden() or self.data.get("rolled")):
            self.data["h"] = self._full_h = self.height()
        self._fit_timer.start()
        self.changed.emit(self.nid)

    def moveEvent(self, e):
        super().moveEvent(e)
        self.data["x"], self.data["y"] = self.x(), self.y()
        self.changed.emit(self.nid)

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange:
            if self.isActiveWindow():
                self.app.last_active = self.nid
            self._sync_buttons()
        super().changeEvent(e)

    def closeEvent(self, e):
        if self.app.quitting:
            e.accept()
            return
        # Alt+F4 ou équivalent : on masque, on ne détruit pas
        e.ignore()
        self.hide_note()

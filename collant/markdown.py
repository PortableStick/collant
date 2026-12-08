"""Markdown « à la volée » : on tape la syntaxe, elle se transforme tout de suite en mise en forme.

Pas de mode édition / aperçu : la note reste du texte riche, on utilise juste les
raccourcis Markdown pour la mettre en forme. Ctrl+Z annule une transformation.
Pour le collage et l'export, on s'appuie sur le parseur Markdown déjà inclus dans Qt.
"""

import re

from PySide6.QtGui import (
    QColor, QFont, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat,
    QTextListFormat,
)

Marker = QTextBlockFormat.MarkerType

QUOTE_MARGIN = 14
HEADING_ADJUST = {1: 2, 2: 1, 3: 0}

# syntaxe en ligne : (regex sur le texte avant le curseur, format)
INLINE = [
    (re.compile(r"\*\*([^*\s](?:[^*]*[^*\s])?)\*\*$"), "bold"),
    (re.compile(r"__([^_\s](?:[^_]*[^_\s])?)__$"), "bold"),
    (re.compile(r"~~([^~\s](?:[^~]*[^~\s])?)~~$"), "strike"),
    (re.compile(r"`([^`]+)`$"), "code"),
    (re.compile(r"(?<![*\w])\*([^*\s](?:[^*]*[^*\s])?)\*$"), "italic"),
    (re.compile(r"(?<![_\w])_([^_\s](?:[^_]*[^_\s])?)_$"), "italic"),
]
URL_RE = re.compile(r"(https?://[^\s<>\"]+|www\.[^\s<>\"]+\.[^\s<>\"]+)$")
LOOKS_LIKE_MD = re.compile(
    r"(^|\n)\s{0,3}(#{1,6} |[-*+] |\d+\. |> |- \[[ xX]\] |```)|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\)"
)

TRIGGERS = set(" *_~`")


def char_fmt(kind):
    f = QTextCharFormat()
    if kind == "bold":
        f.setFontWeight(QFont.Bold)
    elif kind == "italic":
        f.setFontItalic(True)
    elif kind == "strike":
        f.setFontStrikeOut(True)
    elif kind == "code":
        f.setFontFamilies(["monospace"])
        f.setFontFixedPitch(True)
        f.setBackground(QColor(0, 0, 0, 30))
    return f


def plain_fmt():
    """Format « normal » pour ce qu'on tape après une transformation."""
    # setCurrentCharFormat remplace tout le format : un format vide = texte par défaut
    return QTextCharFormat()


def block_kind(block):
    fmt = block.blockFormat()
    if fmt.headingLevel():
        return "heading"
    if block.textList() is None and fmt.leftMargin() >= QUOTE_MARGIN:
        return "quote"
    return None


class MarkdownEngine:
    def __init__(self, edit):
        self.edit = edit

    # --- appelé après chaque caractère tapé -----------------------------
    def after_char(self, ch):
        if ch not in TRIGGERS:
            return False
        cur = self.edit.textCursor()
        if cur.hasSelection():
            return False
        block = cur.block()
        before = block.text()[: cur.positionInBlock()]
        if ch == " ":
            cur.beginEditBlock()  # un seul Ctrl+Z pour annuler la transformation
            done = self._block_rule(cur, before) or self._autolink(cur, before[:-1])
            cur.endEditBlock()
            return done
        return self._inline_rule(cur, before)

    # --- règles de début de ligne ---------------------------------------
    def _block_rule(self, cur, before):
        prefix = before[:-1]  # sans l'espace qu'on vient de taper
        block = cur.block()
        in_list = block.textList() is not None

        m = re.fullmatch(r"(#{1,3})", prefix)
        if m and not in_list:
            self._strip_prefix(cur, len(before))
            self.set_heading(cur, len(m.group(1)))
            return True

        if prefix in ("[ ]", "[]", "[x]", "[X]", "- [ ]", "- [x]", "- [X]", "* [ ]", "* [x]"):
            checked = "x" in prefix.lower()
            self._strip_prefix(cur, len(before))
            cur.beginEditBlock()
            if not in_list:
                cur.createList(QTextListFormat.Style.ListDisc)
            fmt = cur.blockFormat()
            fmt.setMarker(Marker.Checked if checked else Marker.Unchecked)
            cur.setBlockFormat(fmt)
            cur.endEditBlock()
            return True

        if in_list and (prefix in ("-", "*", "+") or re.fullmatch(r"\d{1,3}[.)]", prefix)):
            # la liste continue déjà toute seule après Entrée : on avale juste le marqueur
            self._strip_prefix(cur, len(before))
            return True

        if prefix in ("-", "*", "+") and not in_list:
            self._strip_prefix(cur, len(before))
            cur.createList(QTextListFormat.Style.ListDisc)
            return True

        if re.fullmatch(r"\d{1,3}[.)]", prefix) and not in_list:
            self._strip_prefix(cur, len(before))
            lf = QTextListFormat()
            lf.setStyle(QTextListFormat.Style.ListDecimal)
            lf.setStart(int(prefix[:-1]))
            cur.createList(lf)
            return True

        if prefix == ">" and not in_list:
            self._strip_prefix(cur, len(before))
            self.set_quote(cur, True)
            return True
        return False

    def _strip_prefix(self, cur, n):
        c = QTextCursor(cur.block())
        c.setPosition(cur.block().position() + n, QTextCursor.KeepAnchor)
        c.removeSelectedText()

    def normalize(self):
        """Remet à notre échelle les titres et citations venant du parseur Markdown de Qt."""
        doc = self.edit.document()
        block = doc.begin()
        while block.isValid():
            cur = QTextCursor(block)
            level = block.blockFormat().headingLevel()
            if level:
                self.set_heading(cur, min(level, 3), typing=False)
            elif block.blockFormat().property(QTextFormat.BlockQuoteLevel):
                bf = block.blockFormat()
                bf.clearProperty(QTextFormat.BlockQuoteLevel)
                bf.setRightMargin(0)
                cur.setBlockFormat(bf)
                self.set_quote(cur, True, typing=False)
            block = block.next()

    def set_heading(self, cur, level, typing=True):
        cur.beginEditBlock()
        bf = cur.blockFormat()
        bf.setHeadingLevel(level)
        bf.setTopMargin(6 if level else 0)
        bf.setBottomMargin(2 if level else 0)
        cur.setBlockFormat(bf)
        cf = QTextCharFormat()
        cf.setProperty(QTextFormat.FontSizeAdjustment, HEADING_ADJUST.get(level, 0))
        cf.setFontWeight(QFont.Bold if level else QFont.Normal)
        c = QTextCursor(cur.block())
        c.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        # le parseur de Qt met une taille fixe (xx-large) : on l'enlève
        it = cur.block().begin()
        while not it.atEnd():
            frag = it.fragment()
            f = frag.charFormat()
            if f.hasProperty(QTextFormat.FontPointSize) or f.hasProperty(QTextFormat.FontPixelSize):
                f.clearProperty(QTextFormat.FontPointSize)
                f.clearProperty(QTextFormat.FontPixelSize)
                fc = QTextCursor(cur.document())
                fc.setPosition(frag.position())
                fc.setPosition(frag.position() + frag.length(), QTextCursor.KeepAnchor)
                fc.setCharFormat(f)
            it += 1
        c.mergeCharFormat(cf)
        cur.mergeBlockCharFormat(cf)
        if typing:
            self.edit.mergeCurrentCharFormat(cf)
        cur.endEditBlock()

    def set_quote(self, cur, on, typing=True):
        cur.beginEditBlock()
        bf = cur.blockFormat()
        bf.setLeftMargin(QUOTE_MARGIN if on else 0)
        cur.setBlockFormat(bf)
        cf = QTextCharFormat()
        cf.setFontItalic(on)
        c = QTextCursor(cur.block())
        c.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        c.mergeCharFormat(cf)
        cur.mergeBlockCharFormat(cf)
        if typing:
            self.edit.mergeCurrentCharFormat(cf)
        cur.endEditBlock()

    # --- règles en ligne : **gras**, *italique*, ~~barré~~, `code` ------
    def _inline_rule(self, cur, before):
        for rx, kind in INLINE:
            m = rx.search(before)
            if not m:
                continue
            start = cur.block().position() + m.start()
            end = cur.block().position() + m.end()
            inner = m.group(1)
            base = QTextCursor(self.edit.document())
            base.setPosition(start + (m.start(1) - m.start()))
            base.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
            fmt = base.charFormat()
            fmt.merge(char_fmt(kind))

            c = QTextCursor(self.edit.document())
            c.beginEditBlock()
            c.setPosition(start)
            c.setPosition(end, QTextCursor.KeepAnchor)
            c.insertText(inner, fmt)
            c.endEditBlock()
            self.edit.setTextCursor(c)
            self._reset_typing_format(c)
            return True
        return False

    def _reset_typing_format(self, c):
        """Ce qu'on tape ensuite repart en texte normal (en gardant la taille d'un titre)."""
        f = plain_fmt()
        if c.blockFormat().headingLevel():
            f.setFontWeight(QFont.Bold)
        if block_kind(c.block()) == "quote":
            f.setFontItalic(True)
        self.edit.setCurrentCharFormat(self._keep_size(c, f))

    def _keep_size(self, c, f):
        adj = c.charFormat().property(QTextFormat.FontSizeAdjustment)
        if adj is not None:
            f.setProperty(QTextFormat.FontSizeAdjustment, adj)
        return f

    # --- liens ----------------------------------------------------------
    def _autolink(self, cur, before):
        m = URL_RE.search(before)
        if not m:
            return False
        url = m.group(1).rstrip(".,;:!?)")
        href = url if url.startswith("http") else "https://" + url
        start = cur.block().position() + m.start()
        c = QTextCursor(self.edit.document())
        c.setPosition(start)
        c.setPosition(start + len(url), QTextCursor.KeepAnchor)
        f = QTextCharFormat()
        f.setAnchor(True)
        f.setAnchorHref(href)
        f.setFontUnderline(True)
        f.setForeground(QColor("#1565c0"))
        c.mergeCharFormat(f)
        self.edit.setCurrentCharFormat(self._keep_size(cur, plain_fmt()))
        return True

    # --- Entrée et Retour arrière ---------------------------------------
    def on_enter(self):
        """Renvoie True si on a géré la touche Entrée nous-mêmes."""
        cur = self.edit.textCursor()
        block = cur.block()
        text = block.text()

        # --- ou *** = ligne horizontale
        if text.strip() in ("---", "***", "___") and block.textList() is None:
            cur.beginEditBlock()
            c = QTextCursor(block)
            c.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            c.removeSelectedText()
            bf = QTextBlockFormat()
            bf.setProperty(QTextFormat.BlockTrailingHorizontalRulerWidth, 1)
            c.setBlockFormat(bf)
            c.insertBlock(QTextBlockFormat(), plain_fmt())
            cur.endEditBlock()
            self.edit.setTextCursor(c)
            return True

        kind = block_kind(block)
        if kind == "heading" and cur.atBlockEnd():
            # après un titre, on revient en texte normal
            cur.insertBlock(QTextBlockFormat(), plain_fmt())
            self.edit.setTextCursor(cur)
            return True
        if kind == "quote" and text.strip() == "":
            self.set_quote(cur, False)
            return True
        return False

    def on_backspace(self):
        """Retour arrière en début de titre / citation : on revient à un paragraphe normal."""
        cur = self.edit.textCursor()
        if cur.hasSelection() or not cur.atBlockStart():
            return False
        kind = block_kind(cur.block())
        if kind == "heading":
            self.set_heading(cur, 0)
            return True
        if kind == "quote":
            self.set_quote(cur, False)
            return True
        return False


CHEATSHEET = [
    ("# Titre", "titre (## et ### pour plus petit)"),
    ("- élément", "liste à puces"),
    ("1. élément", "liste numérotée"),
    ("[ ] tâche", "case à cocher ([x] pour cochée)"),
    ("> texte", "citation"),
    ("**gras**", "gras"),
    ("*italique*", "italique"),
    ("~~barré~~", "barré"),
    ("`code`", "code"),
    ("---  puis Entrée", "ligne de séparation"),
    ("https://…", "lien (Ctrl+clic pour l'ouvrir)"),
]

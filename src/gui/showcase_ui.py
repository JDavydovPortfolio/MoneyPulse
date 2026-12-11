"""Presentation-only enhancement for the MoneyPulse review workspace."""
from pathlib import Path
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QImage, QImageReader, QPixmap, QColor
from PySide6.QtWidgets import QLabel, QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QSizePolicy, QFrame

STYLE = """
QWidget#workspace { background: #0d1521; font-size: 15px; color: #dce6ef; }
QWidget#workspace QWidget#workspaceHeader { background: #142234; border: 1px solid #26394c; }
QWidget#workspace QWidget#workflowControls, QWidget#workspace QWidget#resultsPanel { background: #142132; }
QWidget#workspace QGroupBox { font-size: 15px; }
QWidget#workspace QPushButton { min-height: 32px; font-size: 14px; padding: 7px 10px; }
QWidget#workspace QComboBox { min-height: 29px; font-size: 14px; }
QWidget#workspace QTabBar::tab { font-size: 14px; padding: 12px 9px; }
QWidget#workspace QTabBar { background: #142132; }
QWidget#workspace QTreeWidget { font-size: 15px; alternate-background-color: #162638; }
QWidget#workspace QTreeWidget::item { height: 29px; }
QWidget#workspace QHeaderView::section { font-size: 13px; padding: 9px; }
QWidget#workspace QTextEdit, QWidget#workspace QListWidget { font-size: 14px; }
QWidget#workspace QLabel#resultsTitle { font-size: 25px; }
QWidget#workspace QLabel#mpMetric { color: #eaf6fa; font-size: 23px; font-weight: 700; }
QWidget#workspace QLabel#mpGood { color: #83e6c4; font-size: 19px; font-weight: 700; }
QWidget#workspace QLabel#mpNeutral { color: #b8c8d7; font-size: 19px; font-weight: 700; }
QWidget#workspace QLabel#mpAlert { color: #ffc88a; font-size: 19px; font-weight: 700; }
QWidget#workspaceHeader { background: #152332; border: 1px solid #2b3d4e; border-radius: 10px; }
QLabel#workspaceTitle { font-size: 28px; color: #f1f5f9; }
QLabel#workspaceSubtitle { color: #a5b6c7; font-size: 13px; }
QWidget#workspace QLabel#mpEyebrow { color: #91b0bc; font-size: 12px; font-weight: 700; }
QWidget#workspace QLabel#mpValue { color: #eaf2f7; font-size: 19px; font-weight: 700; }
QWidget#workspace QLabel#mpDetail { color: #a3b4c4; font-size: 12px; }
QWidget#workspace QFrame#mpCard, QWidget#workspace QFrame#mpSource {
    background: #101b28; border: 1px solid #2b3d4f; border-radius: 9px;
}
QWidget#workspace QLabel#mpPage { color: #91a7bb; background: #0b1420; border: 1px solid #26394a; border-radius: 6px; }
QWidget#workspace QLabel#mpStage { color: #b4c6d4; font-size: 12px; font-weight: 600; }
QWidget#workspace QTreeWidget { alternate-background-color: #142334; }
QWidget#workspace QSplitter::handle { background: #293c4d; }
"""

def label(text, name):
    item = QLabel(text)
    item.setObjectName(name)
    item.setTextFormat(Qt.PlainText)
    return item

def card(title, initial, detail):
    frame = QFrame()
    frame.setObjectName("mpCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 9, 12, 9)
    layout.setSpacing(4)
    layout.addWidget(label(title, "mpEyebrow"))
    value = label(initial, "mpValue")
    value.setWordWrap(True)
    layout.addWidget(value)
    description = label(detail, "mpDetail")
    description.setWordWrap(True)
    layout.addWidget(description)
    return frame, value

class SourcePage(QLabel):
    def __init__(self):
        super().__init__()
        self.setObjectName("mpPage")
        self.setAlignment(Qt.AlignCenter)
        self.setTextFormat(Qt.PlainText)
        self.setMinimumSize(120, 110)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self._image = QImage()
        self.reset("Select a source document")

    def reset(self, message):
        self._image = QImage()
        self.clear()
        self.setText(message)
        self.setWordWrap(True)

    def load(self, path):
        self.reset("Source preview unavailable. OCR remains available in the review tabs.")
        try:
            if not path or not path.is_file():
                return
            if path.suffix.lower() == ".pdf":
                from PySide6.QtPdf import QPdfDocument
                pdf = QPdfDocument(self)
                try:
                    if pdf.load(str(path)) != QPdfDocument.Error.None_ or pdf.pageCount() < 1:
                        return
                    size = pdf.pagePointSize(0).toSize()
                    if not size.isValid() or size.isEmpty():
                        return
                    size.scale(QSize(1200, 1500), Qt.KeepAspectRatio)
                    image = pdf.render(0, size)
                finally:
                    pdf.close()
                    pdf.deleteLater()
            else:
                reader = QImageReader(str(path))
                reader.setAutoTransform(True)
                size = reader.size()
                if not size.isValid() or size.width() * size.height() > 40_000_000:
                    return
                if size.width() > 1600 or size.height() > 1600:
                    size.scale(QSize(1600, 1600), Qt.KeepAspectRatio)
                    reader.setScaledSize(size)
                image = reader.read()
            if not image.isNull():
                self._image = image
                self._fit()
        except (ImportError, OSError, RuntimeError, AttributeError, ValueError, OverflowError):
            return

    def _fit(self):
        if not self._image.isNull() and not self.contentsRect().size().isEmpty():
            self.setPixmap(QPixmap.fromImage(self._image).scaled(
                self.contentsRect().size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

class WorkspacePresentation:
    def __init__(self, window):
        self.window = window
        self.source_path = None
        self.result = None
        root = window.centralWidget()
        root.setStyleSheet(root.styleSheet() + STYLE)
        title = root.findChild(QLabel, "workspaceSubtitle")
        if title:
            title.setText("Local-first document intelligence  /  Underwriting intake")
        window.resize(1600, 900)
        sidebar = root.findChild(QWidget, "workflowPanel")
        if sidebar:
            sidebar.setMinimumWidth(260)
            sidebar.setMaximumWidth(300)
        window.data_tree.setAlternatingRowColors(True)
        window.data_tree.setUniformRowHeights(True)
        panel = root.findChild(QWidget, "resultsPanel")
        layout = panel.layout()
        strip = QHBoxLayout()
        strip.setSpacing(8)
        for heading, initial, detail, attr in [
            ("DOCUMENTS", "0 selected", "Intake queue", "selection"),
            ("VALIDATION", "Not processed", "Pipeline-reported status", "validation"),
            ("REVIEW", "Not processed", "Pipeline-reported review state", "review"),
        ]:
            frame, value = card(heading, initial, detail)
            setattr(self, attr, value)
            strip.addWidget(frame, 1)
        layout.insertLayout(1, strip)
        amounts = QHBoxLayout()
        amounts.setSpacing(8)
        for heading, attr in [
            ("REQUESTED FUNDING", "funding"),
            ("ANNUAL REVENUE", "revenue"),
            ("PROCESSING VOLUME", "volume"),
        ]:
            frame, value = card(heading, "—", "Source-backed extraction")
            value.setObjectName("mpMetric")
            setattr(self, attr, value)
            amounts.addWidget(frame, 1)
        layout.insertLayout(2, amounts)
        stage = label("WORKFLOW   /   OCR  →  Local model  →  Source checks  →  Review  →  Export", "mpStage")
        stage.setWordWrap(True)
        layout.insertWidget(3, stage)
        source = QFrame()
        source.setObjectName("mpSource")
        source_layout = QVBoxLayout(source)
        source_layout.setContentsMargins(10, 10, 10, 10)
        source_layout.addWidget(label("SOURCE DOCUMENT", "mpEyebrow"))
        self.filename = label("No document selected", "mpDetail")
        self.filename.setWordWrap(True)
        source_layout.addWidget(self.filename)
        self.page = SourcePage()
        source_layout.addWidget(self.page, 1)
        source_layout.addWidget(label("First page preview · original source", "mpDetail"))
        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        layout.removeWidget(window.tab_widget)
        splitter.addWidget(source)
        splitter.addWidget(window.tab_widget)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 6)
        splitter.setSizes([500, 620])
        layout.addWidget(splitter, 1)
        window.tab_widget.setCurrentWidget(window.data_tree)

    def decorate_fields(self):
        tree = self.window.data_tree
        for index in range(tree.topLevelItemCount()):
            group = tree.topLevelItem(index)
            font = group.font(0)
            font.setBold(True)
            group.setFont(0, font)
            group.setForeground(0, QColor("#a7c8df"))
            for i in range(group.childCount()):
                item = group.child(i)
                status = item.text(2)
                item.setForeground(2, QColor("#81d9bd" if status == "Present" else "#b5a68d"))

    @staticmethod
    def _state(widget, value, tone):
        widget.setText("Not processed" if value == "Not processed" else str(value).replace("_", " ").title())
        widget.setObjectName(tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    @staticmethod
    def _amount(value):
        if value is None or value == "":
            return "—"
        # Display source-backed values as returned, with grouping only for simple dollars.
        import re
        text = str(value)
        match = re.fullmatch(r"\$([0-9]+)(\.[0-9]{1,2})?", text)
        if match:
            return "$" + format(int(match.group(1)), ",") + (match.group(2) or "")
        return text

    def refresh(self, result=None):
        paths = [Path(p) for p in self.window.selected_files]
        self.selection.setText(f"{len(paths)} selected")
        self.result = result
        path = None
        data = result if result and result.get("processing_status") == "completed" else {}
        business = data.get("business_info") or {}
        self.funding.setText(self._amount(data.get("requested_amount")))
        self.revenue.setText(self._amount(business.get("annual_revenue")))
        self.volume.setText(self._amount(business.get("processing_volume")))
        if result is not None:
            source_name = str(result.get("source_file") or "")
            exact = [p for p in paths if str(p) == source_name]
            candidates = exact or [p for p in paths if p.name == Path(source_name).name]
            if source_name and len(candidates) == 1:
                path = candidates[0]
            state = result.get("processing_status", "unknown")
            validation = result.get("validation_status") or ("failed" if state == "failed" else "unknown")
            review = result.get("review_state") or "not available"
            self._state(self.validation, validation, "mpGood" if validation == "passed" else "mpAlert")
            self._state(self.review, review, "mpGood" if result.get("review_approved") is True else "mpNeutral")
        else:
            self._state(self.validation, "Not processed", "mpNeutral")
            self._state(self.review, "Not processed", "mpNeutral")
            if len(paths) == 1:
                path = paths[0]
        if path != self.source_path or path is None:
            self.source_path = path
            self.filename.setText(path.name if path else "No unambiguous source selected")
            if path:
                self.page.load(path)
            else:
                self.page.reset("Select one document or a processed result to preview its source.")

def enhance_workspace(window):
    window._workspace_presentation = WorkspacePresentation(window)

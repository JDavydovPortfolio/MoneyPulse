"""Institutional document review workspace using the existing MoneyPulse controller."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re

from PySide6.QtCore import Qt, QSize, QObject, QRunnable, QThreadPool, Signal, QTimer
from PySide6.QtGui import QImage, QImageReader, QPixmap, QColor, QBrush
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QScrollArea, QSplitter, QGroupBox, QDialog, QHeaderView, QBoxLayout,
)
import qtawesome as qta
from pdf2image import convert_from_path, pdfinfo_from_path

from .premium_gui import PremiumDocumentProcessor

GOLD = '#ae8540'
STYLE = '''
QMainWindow,QWidget#workspace {background:#222526;color:#f7f3ea;}
QMenuBar,QStatusBar {background:#202323;color:#eee8db;}
QWidget#workspaceHeader {background:#222526;border-bottom:1px solid #ae8540;}
QWidget#workspaceHeader QLabel {background:transparent;}
QLabel#workspaceTitle {font-family:Georgia;font-size:28px;font-weight:bold;color:#fff9ec;}
QLabel#workspaceSubtitle {color:#e2d8c4;font-size:13px;}
QLabel#brandMark {background:#222526;}
QScrollArea#workflowPanel,QWidget#workflowControls,QWidget#workflowControls QGroupBox {background:#222526;border:0;color:#f4f1e9;}
QWidget#workflowControls QGroupBox {margin-top:19px;padding-top:5px;font-weight:bold;}
QWidget#workflowControls QGroupBox::title {subcontrol-origin:margin;subcontrol-position:top left;color:#f5ead6;background:#222526;}
QLabel#documentDrop {background:#2b2e2e;color:#f6f1e4;border:1px dashed #a79a80;border-radius:7px;padding:8px;}
QWidget#workspace QPushButton {background:#303333;color:#f6efdf;border:1px solid #a3916c;border-radius:5px;padding:6px 9px;min-height:20px;font-weight:600;}
QWidget#workspace QPushButton:hover:enabled {background:#49443a;}
QWidget#workspace QPushButton:focus:enabled {border:2px solid #be9348;}
QWidget#workspace QPushButton:disabled {background:#373a3a;color:#a7aaa7;border:1px solid #555957;}
QWidget#workspace QPushButton#processDocuments:enabled {background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #f2dda4,stop:1 #c6a05b);color:#20190d;border:1px solid #e8cb87;}
QWidget#workspace QPushButton#processDocuments:hover:enabled {background:#f3d99a;}
QWidget#resultsPanel {background:#f7f4ee;color:#202321;border:1px solid #d0c8b9;border-radius:9px;}
QWidget#resultsPanel QLabel {background:transparent;color:#272b28;}
QLabel#resultsTitle {font-family:Georgia;font-size:25px;font-weight:bold;}
QWidget#resultsPanel QPushButton {background:#fbf9f4;color:#292921;border:1px solid #c8c0b2;border-radius:5px;padding:5px 9px;}
QWidget#resultsPanel QPushButton:hover:enabled {background:#eee4cd;}
QWidget#resultsPanel QPushButton:disabled {color:#8c8b84;background:#e9e7e1;border-color:#d8d4ca;}
QWidget#resultsPanel QComboBox,QWidget#resultsPanel QTextEdit,QWidget#resultsPanel QTreeWidget,QWidget#resultsPanel QListWidget {background:#fffdf8;color:#252725;border:1px solid #d4cec2;border-radius:5px;padding:3px;selection-background-color:#dfc894;selection-color:#211b12;}
QWidget#resultsPanel QComboBox QAbstractItemView {background:#fffdf8;color:#252725;selection-background-color:#dfc894;selection-color:#211b12;}
QWidget#resultsPanel QTreeWidget {alternate-background-color:#f4f0e7;}
QWidget#resultsPanel QHeaderView::section {background:#eee8dc;color:#292921;border:0;border-right:1px solid #d9d2c4;padding:6px;font-weight:bold;}
QWidget#resultsPanel QTabWidget::pane {background:#faf7f0;border:1px solid #d4cec2;border-radius:5px;}
QWidget#resultsPanel QTabBar::tab {background:#f4f0e7;color:#554e40;border:0;border-bottom:2px solid #d4cec2;padding:8px 10px;}
QWidget#resultsPanel QTabBar::tab:selected {background:#f7edda;color:#61491f;border-bottom:3px solid #a77e3a;font-weight:bold;}
QWidget#resultsPanel QTabBar::tab:hover {background:#ebe1cc;}
QWidget#resultsPanel QWidget#metricCard {background:#fcfaf5;border:1px solid #d3ccbe;border-radius:8px;}
QWidget#resultsPanel QWidget#metricCard[semantic="passed"] {background:#e4f1df;border:1px solid #91af85;}
QWidget#resultsPanel QWidget#metricCard[semantic="failed"] {background:#fae9e5;border:1px solid #c58b80;}
QWidget#resultsPanel QWidget#metricCard[semantic="review"] {background:#f8edce;border:1px solid #cbb47a;}
QWidget#resultsPanel QLabel#metricLabel {font-size:11px;font-weight:bold;color:#655c4c;}
QWidget#resultsPanel QLabel#metricValue {font-size:19px;font-weight:bold;color:#202522;}
QWidget#resultsPanel QLabel#metricNote {font-size:11px;color:#625c50;}
QWidget#sourcePanel {background:#faf7f0;border:1px solid #d4cec2;border-radius:7px;color:#292921;}
QWidget#sourcePanel QLabel {color:#292921;}
QScrollArea#sourceScroll {background:#dfded9;border:1px solid #cecac1;border-radius:4px;}
QSplitter::handle {background:transparent;}
QWidget#workflowControls QTextEdit {background:#292c2d;color:#eee9dc;border:1px solid #776f60;border-radius:5px;}
'''


def display_amount(value):
    """Format only existing validated values; never invent missing amounts."""
    if value is None or value == '' or isinstance(value, bool):
        return '—'
    raw = str(value).strip()
    if not re.fullmatch(r'\$?-?\d[\d,]*(?:\.\d+)?', raw):
        return raw or '—'
    try:
        number = Decimal(raw.replace('$', '').replace(',', ''))
        if not number.is_finite():
            return raw
        digits = max(0, -number.as_tuple().exponent)
        return ('$' if raw.startswith('$') else '') + f'{number:,.{digits}f}'
    except (InvalidOperation, ValueError):
        return raw


class RenderSignals(QObject):
    done = Signal(int, int, object, str)


class RenderPage(QRunnable):
    """Render a bounded local preview off the GUI thread."""
    def __init__(self, generation, path, page, limits):
        super().__init__()
        self.generation, self.path, self.page = generation, Path(path), page
        self.limits = limits
        self.signals = RenderSignals()

    def run(self):
        count, image, error = 0, QImage(), ''
        try:
            if not self.path.is_file():
                raise ValueError('Source file is not available.')
            max_mb, max_pages, max_pixels = self.limits
            if self.path.stat().st_size > max_mb * 1024 * 1024:
                raise ValueError('Source exceeds configured file-size limit.')
            if self.path.suffix.lower() == '.pdf':
                count = int(pdfinfo_from_path(str(self.path), timeout=12)['Pages'])
                if not 1 <= count <= max_pages:
                    raise ValueError('PDF exceeds configured page limit or is empty.')
                if not 0 <= self.page < count:
                    raise ValueError('Page is outside the source document.')
                size = min(2200, max(1, int(max_pixels ** 0.5)))
                pages = convert_from_path(str(self.path), first_page=self.page+1,
                                          last_page=self.page+1, size=size,
                                          thread_count=1, timeout=20)
                if not pages:
                    raise ValueError('No PDF page could be rendered.')
                rgb = pages[0].convert('RGB')
                image = QImage(rgb.tobytes(), rgb.width, rgb.height,
                               rgb.width*3, QImage.Format_RGB888).copy()
            else:
                if self.path.suffix.lower() not in {'.png', '.jpg', '.jpeg'}:
                    raise ValueError('Unsupported source format.')
                count = 1
                reader = QImageReader(str(self.path))
                reader.setAutoTransform(True)
                size = reader.size()
                if not size.isValid() or size.width()*size.height() > max_pixels:
                    raise ValueError('Image dimensions exceed configured limits or cannot be read.')
                if size.width() > 2200 or size.height() > 2200:
                    size.scale(QSize(2200, 2200), Qt.KeepAspectRatio)
                    reader.setScaledSize(size)
                image = reader.read()
                if image.isNull():
                    raise ValueError(reader.errorString())
        except Exception as exc:
            image, count, error = QImage(), 0, str(exc)
        self.signals.done.emit(self.generation, count, image, error)


class SourceViewer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('sourcePanel')
        self.path, self.page, self.count = None, 0, 0
        self.generation = 0
        self.image = QImage()
        self.zoom = None
        self.limits = (25, 50, 25_000_000)
        self.pool = QThreadPool.globalInstance()
        self.jobs = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 8)
        title = QLabel('Source Document')
        title.setStyleSheet('font-weight:bold;font-size:15px;')
        layout.addWidget(title)
        self.filename = QLabel('No document selected')
        self.filename.setTextFormat(Qt.PlainText)
        self.filename.setWordWrap(True)
        layout.addWidget(self.filename)
        self.scroll = QScrollArea()
        self.scroll.setObjectName('sourceScroll')
        self.scroll.setAlignment(Qt.AlignCenter)
        self.scroll.setWidgetResizable(False)
        self.preview = QLabel('Select a document to preview')
        self.preview.setTextFormat(Qt.PlainText)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet('background:#dfded9;color:#55534d;')
        self.scroll.setWidget(self.preview)
        layout.addWidget(self.scroll, 1)
        controls = QHBoxLayout()
        controls.setSpacing(4)
        self.prev = QPushButton('‹')
        self.prev.setToolTip('Previous page')
        self.next = QPushButton('›')
        self.next.setToolTip('Next page')
        self.page_label = QLabel('— / —')
        self.page_label.setAlignment(Qt.AlignCenter)
        self.minus = QPushButton('−')
        self.plus = QPushButton('+')
        self.fit = QPushButton('Fit')
        self.actual = QPushButton('100%')
        self.expand = QPushButton('↗')
        self.expand.setToolTip('Open larger preview')
        for button, slot in [
            (self.prev, lambda: self.move_page(-1)), (self.next, lambda: self.move_page(1)),
            (self.minus, lambda: self.adjust_zoom(1/1.25)), (self.plus, lambda: self.adjust_zoom(1.25)),
            (self.fit, self.fit_page), (self.actual, self.actual_size), (self.expand, self.open_large),
        ]:
            button.clicked.connect(slot)
        for control in (self.prev, self.page_label, self.next):
            controls.addWidget(control)
        controls.addStretch(1)
        for control in (self.minus, self.fit, self.actual, self.plus, self.expand):
            controls.addWidget(control)
        layout.addLayout(controls)
        self._sync_buttons()

    def set_source(self, path, limits=None):
        self.generation += 1
        self.path = str(path) if path else None
        self.page, self.count, self.zoom = 0, 0, None
        if limits:
            self.limits = limits
        self.image = QImage()
        self.filename.setText(Path(path).name if path else 'No document selected')
        self.filename.setToolTip(str(path or ''))
        if path:
            self._load()
        else:
            self._message('Select a document to preview')
            self._sync_buttons()

    def _message(self, text):
        self.preview.clear()
        self.preview.setText(text)
        self.preview.resize(max(80, self.scroll.viewport().width()-8),
                            max(80, self.scroll.viewport().height()-8))

    def _load(self):
        self.generation += 1
        self.image = QImage()
        self._message('Loading local source…')
        self._sync_buttons()
        job = RenderPage(self.generation, self.path, self.page, self.limits)
        self.jobs[self.generation] = job
        job.signals.done.connect(self._loaded, Qt.QueuedConnection)
        self.pool.start(job)

    def _loaded(self, generation, count, image, error):
        self.jobs.pop(generation, None)
        if generation != self.generation:
            return
        self.count, self.image = count, image
        if error:
            self._message('Preview unavailable\n' + error)
        else:
            self._paint()
        self._sync_buttons()

    def _sync_buttons(self):
        ready = not self.image.isNull()
        self.prev.setEnabled(ready and self.page > 0)
        self.next.setEnabled(ready and self.page + 1 < self.count)
        self.page_label.setText(f'{self.page+1} / {self.count}' if self.count else '— / —')
        for button in (self.minus, self.plus, self.fit, self.actual, self.expand):
            button.setEnabled(ready)

    def move_page(self, delta):
        if not self.image.isNull() and 0 <= self.page + delta < self.count:
            self.page += delta
            self._load()

    def _fit_scale(self):
        if self.image.isNull():
            return 1.0
        v = self.scroll.viewport().size()
        return max(0.01, min((v.width()-12)/self.image.width(),
                             (v.height()-12)/self.image.height(), 1.0))

    def _paint(self):
        if self.image.isNull():
            return
        scale = self._fit_scale() if self.zoom is None else self.zoom
        size = QSize(max(1, round(self.image.width()*scale)),
                     max(1, round(self.image.height()*scale)))
        pix = QPixmap.fromImage(self.image).scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.preview.setPixmap(pix)
        self.preview.resize(pix.size())
        self.actual.setToolTip(f'Current preview scale: {round(scale*100)}%; click for 100%')

    def adjust_zoom(self, factor):
        if self.image.isNull():
            return
        self.zoom = max(0.05, min(2.0, (self._fit_scale() if self.zoom is None else self.zoom)*factor))
        self._paint()

    def fit_page(self):
        self.zoom = None
        self._paint()

    def actual_size(self):
        self.zoom = 1.0
        self._paint()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.zoom is None and not self.image.isNull():
            QTimer.singleShot(0, self._paint)

    def open_large(self):
        if not self.path or self.image.isNull():
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('MoneyPulse — Source Document')
        dialog.resize(900, 760)
        dialog.setStyleSheet(STYLE)
        layout = QVBoxLayout(dialog)
        viewer = SourceViewer(dialog)
        layout.addWidget(viewer)
        viewer.path = self.path
        viewer.limits = self.limits
        viewer.page = self.page
        viewer.filename.setText(Path(self.path).name)
        viewer._load()
        dialog.exec()
        viewer.generation += 1
        dialog.deleteLater()


class MetricCard(QWidget):
    def __init__(self, title, icon, note):
        super().__init__()
        self.setObjectName('metricCard')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(11, 7, 11, 7)
        layout.setSpacing(10)
        mark = QLabel()
        mark.setPixmap(qta.icon(icon, color=GOLD).pixmap(26, 26))
        layout.addWidget(mark)
        col = QVBoxLayout()
        col.setSpacing(1)
        label = QLabel(title)
        label.setObjectName('metricLabel')
        col.addWidget(label)
        self.value = QLabel('—')
        self.value.setObjectName('metricValue')
        self.value.setTextFormat(Qt.PlainText)
        self.value.setWordWrap(True)
        col.addWidget(self.value)
        self.note = QLabel(note)
        self.note.setObjectName('metricNote')
        self.note.setWordWrap(True)
        col.addWidget(self.note)
        layout.addLayout(col, 1)

    def update_value(self, value, semantic='neutral'):
        self.value.setText(str(value))
        self.setProperty('semantic', semantic)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()


class InstitutionalDocumentProcessor(PremiumDocumentProcessor):
    """Preserve the original processing controller; replace its presentation."""
    def setup_ui(self):
        self._source_index = 0
        super().setup_ui()
        self.centralWidget().setStyleSheet(STYLE)
        self.menuBar().setStyleSheet('QMenuBar {background:#202323;color:#eee8db;}')
        self.status_bar.setStyleSheet('QStatusBar {background:#202323;color:#eee8db;} QLabel {color:#eee8db;}')
        self.setWindowIcon(qta.icon('fa5s.chart-bar', color=GOLD))
        self.resize(1460, 900)
        self.centralWidget().layout().setContentsMargins(0, 0, 8, 8)
        self.centralWidget().layout().setSpacing(5)
        subtitle = self.findChild(QLabel, 'workspaceSubtitle')
        subtitle.setText('Local-first, air-gap-capable financial document intelligence for merchant underwriting')
        subtitle.setWordWrap(True)
        header = self.findChild(QWidget, 'workspaceHeader')
        identity = header.layout().itemAt(1).layout()
        identity.setDirection(QBoxLayout.LeftToRight)
        identity.setSpacing(18)
        mark = self.findChild(QLabel, 'brandMark')
        mark.setPixmap(qta.icon('fa5s.chart-bar', color='#e1c17b').pixmap(30, 30))
        self.configuration_btn.setIcon(qta.icon('fa5s.cog', color='#e1c17b'))
        self.mode_label = QLabel()
        self.status_bar.addPermanentWidget(self.mode_label)
        self._update_mode()
        self._sync_export()

    def create_control_panel(self):
        widget = super().create_control_panel()
        layout = widget.layout()
        group = QGroupBox('Export')
        actions = QVBoxLayout(group)
        self.sidebar_export = QPushButton('Export CSV Summary')
        self.sidebar_export.setEnabled(False)
        self.sidebar_export.clicked.connect(self.export_csv)
        self.sidebar_folder = QPushButton('Open Output Folder')
        self.sidebar_folder.clicked.connect(self.open_output_folder)
        actions.addWidget(self.sidebar_export)
        actions.addWidget(self.sidebar_folder)
        layout.insertWidget(2, group)
        for button, icon in [
            (self.browse_btn, 'fa5s.folder-open'), (self.clear_btn, 'fa5s.trash-alt'),
            (self.process_btn, 'fa5s.play'), (self.stop_btn, 'fa5s.stop'),
            (self.sidebar_export, 'fa5s.table'), (self.sidebar_folder, 'fa5s.folder-open'),
            (self.test_btn, 'fa5s.heartbeat'),
        ]:
            button.setIcon(qta.icon(icon, color='#423217' if button is self.process_btn else '#e1c17b'))
        self.drop_area.setTextFormat(Qt.PlainText)
        self.drop_area.setWordWrap(True)
        self.status_text.setMinimumHeight(135)
        self.status_text.setMaximumHeight(210)
        return widget

    def create_results_panel(self):
        widget = super().create_results_panel()
        layout = widget.layout()
        widget.findChild(QLabel, 'resultsTitle').setText('Document Review')
        grid = QGridLayout()
        grid.setSpacing(7)
        definitions = [
            ('documents', 'DOCUMENTS', 'fa5s.file-alt', 'Intake queue'),
            ('validation', 'VALIDATION', 'fa5s.shield-alt', 'Pipeline-reported status'),
            ('review', 'REVIEW', 'fa5s.clipboard-check', 'Pipeline-reported review state'),
            ('funding', 'REQUESTED FUNDING', 'fa5s.coins', 'Source-backed extraction'),
            ('revenue', 'ANNUAL REVENUE', 'fa5s.chart-bar', 'Source-backed extraction'),
            ('volume', 'PROCESSING VOLUME', 'fa5s.database', 'Source-backed extraction'),
        ]
        self.cards = {}
        for i, (key, label, icon, note) in enumerate(definitions):
            card = MetricCard(label, icon, note)
            self.cards[key] = card
            grid.addWidget(card, i//3, i%3)
        for i in range(3):
            grid.setColumnStretch(i, 1)
        layout.insertLayout(1, grid)
        workflow = QLabel('WORKFLOW   /   OCR  →  Local model  →  Source checks  →  Review  →  Export')
        workflow.setWordWrap(True)
        workflow.setStyleSheet('font-weight:600;color:#766039;')
        layout.insertWidget(2, workflow)
        layout.removeWidget(self.tab_widget)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        self.source_viewer = SourceViewer()
        self.source_viewer.setMinimumWidth(270)
        split.addWidget(self.source_viewer)
        split.addWidget(self.tab_widget)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)
        split.setSizes([450, 650])
        layout.addWidget(split, 1)
        self.data_tree.setAlternatingRowColors(True)
        self.data_tree.setUniformRowHeights(True)
        self.data_tree.header().setSectionResizeMode(0, QHeaderView.Interactive)
        self.data_tree.header().resizeSection(0, 155)
        self.tab_widget.tabBar().setUsesScrollButtons(True)
        for i, icon in enumerate(('fa5s.expand', 'fa5s.table', 'fa5s.shield-alt', 'fa5s.list')):
            self.tab_widget.setTabIcon(i, qta.icon(icon, color='#795c2b'))
        self.tab_widget.setCurrentWidget(self.data_tree)
        self._reset_cards()
        return widget

    def _limits(self):
        from src.ocr import DEFAULT_MAX_FILE_SIZE_MB, DEFAULT_MAX_PDF_PAGES, DEFAULT_MAX_IMAGE_PIXELS
        c = self.pipeline.config
        return (c.get('ocr_max_file_mb', DEFAULT_MAX_FILE_SIZE_MB),
                c.get('ocr_max_pdf_pages', DEFAULT_MAX_PDF_PAGES),
                c.get('ocr_max_image_pixels', DEFAULT_MAX_IMAGE_PIXELS))

    def _update_mode(self):
        remote = self.pipeline.config.get('allow_remote_llm') is True
        self.mode_label.setText('Remote inference permitted' if remote else 'Local/private model policy  |  Air-gap capable')

    def _reset_cards(self):
        self.cards['documents'].update_value(f'{len(self.selected_files)} selected')
        self.cards['validation'].update_value('Not processed')
        self.cards['review'].update_value('Not reviewed')
        for key in ('funding', 'revenue', 'volume'):
            self.cards[key].update_value('—')

    def _sync_export(self):
        self.sidebar_export.setEnabled(self.export_csv_btn.isEnabled())

    def files_selected(self, files):
        if self.processing_active:
            return
        super().files_selected(files)
        self.drop_area.setText(f'{len(files)} file(s) selected' + ('\n'+Path(files[0]).name if len(files) == 1 else ''))

    def clear_results(self):
        super().clear_results()
        self._source_index = 0
        self._reset_cards()
        self._sync_export()
        self.source_viewer.set_source(self.selected_files[0] if self.selected_files else None, self._limits())

    def set_processing_active(self, active):
        super().set_processing_active(active)
        self._sync_export()
        if active:
            self.cards['validation'].update_value('Processing')
            self.cards['review'].update_value('Pending')

    def document_processed(self, result):
        # Input order is authoritative, even when two source basenames match.
        index = self._source_index
        self._source_index += 1
        self.source_viewer.set_source(self.selected_files[index] if index < len(self.selected_files) else None, self._limits())
        super().document_processed(result)

    def show_selected_result(self, index):
        if 0 <= index < len(self.processed_documents):
            self.source_viewer.set_source(self.selected_files[index] if index < len(self.selected_files) else None, self._limits())
        super().show_selected_result(index)

    def processing_completed(self, processed_documents):
        super().processing_completed(processed_documents)
        self._sync_export()
        if len(processed_documents) < len(self.selected_files):
            self.status_bar.showMessage(f'Processing stopped: {len(processed_documents)} of {len(self.selected_files)} documents processed')

    def processing_error(self, error_message):
        self.cards['validation'].update_value('Processing failed', 'failed')
        self.cards['review'].update_value('Unavailable')
        for key in ('funding', 'revenue', 'volume'):
            self.cards[key].update_value('—')
        super().processing_error(error_message)

    def update_results_display(self, result):
        super().update_results_display(result)
        if result.get('processing_status') == 'failed':
            self.cards['validation'].update_value('Processing failed', 'failed')
            self.cards['review'].update_value('Unavailable')
            for key in ('funding', 'revenue', 'volume'):
                self.cards[key].update_value('—')
            return
        status = str(result.get('validation_status') or 'unknown')
        review = str(result.get('review_state') or 'unreviewed')
        self.cards['validation'].update_value(status.replace('_', ' ').title(),
            'passed' if status == 'passed' else 'failed' if status == 'failed' else 'review')
        self.cards['review'].update_value(review.replace('_', ' ').title())
        business = result.get('business_info') or {}
        for key, value in [('funding', result.get('requested_amount')),
                           ('revenue', business.get('annual_revenue')),
                           ('volume', business.get('processing_volume'))]:
            self.cards[key].update_value(display_amount(value))
        for i in range(self.data_tree.topLevelItemCount()):
            group = self.data_tree.topLevelItem(i)
            for c in range(3):
                group.setBackground(c, QBrush(QColor('#e8e2d5')))
                group.setForeground(c, QBrush(QColor('#292921')))
                font = group.font(c)
                font.setBold(True)
                group.setFont(c, font)
            for j in range(group.childCount()):
                item = group.child(j)
                present = item.text(2) == 'Present'
                item.setForeground(2, QBrush(QColor('#276534' if present else '#8a6228')))
                item.setIcon(2, qta.icon('fa5s.check-circle' if present else 'fa5s.minus-circle',
                                       color='#328342' if present else '#a07739'))
        self.tab_widget.setCurrentWidget(self.data_tree)

    def show_configuration(self):
        super().show_configuration()
        self._update_mode()

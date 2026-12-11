import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import time
import shutil
import pytest
pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication
from PIL import Image
from src.gui.institutional_gui import InstitutionalDocumentProcessor, display_amount
from test_crm_submit import validated_document


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = QApplication.instance() or QApplication([])
    w = InstitutionalDocumentProcessor()
    w.startup_check_timer.stop()
    yield w, app
    w.source_viewer.pool.waitForDone(30000)
    w.close()
    app.processEvents()


def until(app, condition, seconds=15):
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.01)
    assert condition()


def test_source_preview_and_batch_identity(window, tmp_path):
    w, app = window
    a, b = tmp_path/'a', tmp_path/'b'
    a.mkdir()
    b.mkdir()
    first, second = a/'same.png', b/'same.png'
    Image.new('RGB', (300,400), 'red').save(first)
    Image.new('RGB', (300,400), 'blue').save(second)
    w.files_selected([str(first), str(second)])
    until(app, lambda: not w.source_viewer.image.isNull())
    assert w.source_viewer.image.pixelColor(0,0).red() == 255
    assert w.cards['documents'].value.text() == '2 selected'
    assert w.cards['funding'].value.text() == '—'
    w.source_viewer.actual.click()
    assert w.source_viewer.zoom == 1.0
    w.source_viewer.plus.click()
    assert w.source_viewer.zoom == 1.25
    w.source_viewer.fit.click()
    assert w.source_viewer.zoom is None
    result = validated_document()
    result.update(source_file='same.png', processing_status='completed', extracted_text='<b>plain text</b>')
    failed = {'source_file':'same.png', 'processing_status':'failed', 'error':'No text'}
    w.processing_completed([result, failed])
    w.set_processing_active(False)
    until(app, lambda: not w.source_viewer.image.isNull())
    assert w.source_viewer.image.pixelColor(0,0).blue() == 255
    assert w.cards['validation'].value.text() == 'Processing failed'
    assert w.cards['funding'].value.text() == '—'
    w.result_selector.setCurrentIndex(0)
    until(app, lambda: not w.source_viewer.image.isNull())
    assert w.source_viewer.image.pixelColor(0,0).red() == 255
    assert w.cards['funding'].value.text() == '$75,000'
    assert w.cards['revenue'].value.text() == '$525,000'
    assert w.cards['volume'].value.text() == '$48,000'
    assert w.cards['review'].value.text() == 'Ready For Review'
    assert w.ocr_preview.toPlainText() == '<b>plain text</b>'
    assert w.sidebar_export.isEnabled() == w.export_csv_btn.isEnabled() == True
    w.clear_selection()
    assert w.source_viewer.path is None
    assert w.cards['funding'].value.text() == '—'
    assert not w.sidebar_export.isEnabled()


@pytest.mark.parametrize('value,expected', [(None,'—'), ('','—'), ('$75000','$75,000'),
    ('$525000.50','$525,000.50'), ('0','0'), (False,'—')])
def test_amount_format(value, expected):
    assert display_amount(value) == expected


def test_pdf_page_navigation(window, tmp_path):
    if not shutil.which('pdfinfo') or not shutil.which('pdftoppm'):
        pytest.skip('Poppler is not installed')
    w, app = window
    pdf = tmp_path/'two.pdf'
    one = Image.new('RGB', (200,300), 'white')
    two = Image.new('RGB', (200,300), 'black')
    one.save(pdf, save_all=True, append_images=[two])
    w.files_selected([str(pdf)])
    until(app, lambda: not w.source_viewer.image.isNull(), 25)
    assert w.source_viewer.page_label.text() == '1 / 2'
    assert w.source_viewer.next.isEnabled() and not w.source_viewer.prev.isEnabled()
    w.source_viewer.next.click()
    until(app, lambda: not w.source_viewer.image.isNull(), 25)
    assert w.source_viewer.page_label.text() == '2 / 2'
    assert w.source_viewer.image.pixelColor(100,100).red() < 20
    assert w.source_viewer.prev.isEnabled() and not w.source_viewer.next.isEnabled()
    w.source_viewer.prev.click()
    until(app, lambda: not w.source_viewer.image.isNull(), 25)
    assert w.source_viewer.page_label.text() == '1 / 2'


def test_export_controls_use_existing_handler(window, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    w, app = window
    calls = []
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: None)
    monkeypatch.setattr(w.pipeline.crm, 'generate_csv_summary', lambda docs: calls.append(docs) or 'synthetic.csv')
    result = validated_document()
    result['processing_status'] = 'completed'
    w.processing_completed([result])
    w.set_processing_active(False)
    w.sidebar_export.click()
    w.export_csv_btn.click()
    assert calls == [[result], [result]]
    w.set_processing_active(True)
    assert not w.sidebar_export.isEnabled() and not w.export_csv_btn.isEnabled()
    w.set_processing_active(False)

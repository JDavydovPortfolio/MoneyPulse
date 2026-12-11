"""Regression tests for the enhanced source-review workspace."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
import qdarkstyle

from src.gui.premium_gui import PremiumDocumentProcessor, WORKSPACE_STYLE
from test_pipeline import _pipeline, _synthetic_image


def test_workspace_preview_and_real_ocr(tmp_path):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(qdarkstyle.load_stylesheet_pyside6() + WORKSPACE_STYLE)
    window = PremiumDocumentProcessor(data_dir=tmp_path)
    window.startup_check_timer.stop()
    window.pipeline = _pipeline(tmp_path)
    source = tmp_path / "synthetic.png"
    _synthetic_image(source)
    window.resize(1920, 1080)
    window.show()
    try:
        window.files_selected([str(source)])
        view = window._workspace_presentation
        assert view.selection.text() == "1 selected"
        assert not view.page._image.isNull()
        assert view.validation.text() == "Not processed"
        window.process_documents()
        worker = window.worker_thread
        assert worker is not None
        loop = QEventLoop()
        worker.finished.connect(loop.quit)
        if worker.isRunning():
            QTimer.singleShot(30000, loop.quit)
            loop.exec()
        assert worker.wait(1000)
        app.processEvents()
        assert len(window.processed_documents) == 1
        result = window.processed_documents[0]
        assert result["validation_status"] == "passed"
        assert result["review_state"] == "ready_for_review"
        assert result["review_approved"] is False
        assert view.validation.text() == "Passed"
        assert view.review.text() == "Ready For Review"
        assert "Example Harbor Coffee" in window.ocr_preview.toPlainText()
        assert not view.page._image.isNull()
        assert window.export_csv_btn.isEnabled()
        screenshot = os.getenv("MONEYPULSE_SCREENSHOT")
        if screenshot:
            window.tab_widget.setCurrentWidget(window.data_tree)
            window.status_text.setPlainText("Synthetic demonstration\nReal OCR and validation; deterministic test provider.")
            window.status_bar.showMessage("Synthetic demonstration · OCR and validation completed · Test provider")
            app.processEvents()
            assert window.grab().save(str(Path(screenshot).resolve()), "PNG")
        window.clear_selection()
        assert view.selection.text() == "0 selected"
        assert view.validation.text() == "Not processed"
        assert view.page._image.isNull()
    finally:
        worker = window.worker_thread
        if worker and worker.isRunning():
            worker.requestInterruption()
            worker.wait()
        window.close()
        app.processEvents()


def test_duplicate_filename_does_not_show_wrong_source(tmp_path):
    app = QApplication.instance() or QApplication([])
    window = PremiumDocumentProcessor(data_dir=tmp_path)
    window.startup_check_timer.stop()
    try:
        paths = [tmp_path / "a" / "same.png", tmp_path / "b" / "same.png"]
        for p in paths:
            p.parent.mkdir()
            _synthetic_image(p)
        window.files_selected([str(p) for p in paths])
        view = window._workspace_presentation
        view.refresh({"source_file": "same.png", "processing_status": "completed"})
        assert view.page._image.isNull()
        view.refresh({"source_file": str(paths[0]), "processing_status": "completed"})
        assert not view.page._image.isNull()
        assert view.source_path == paths[0]
    finally:
        window.close()
        app.processEvents()

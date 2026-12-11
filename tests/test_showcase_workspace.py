"""Regression tests for the enhanced source-review workspace."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
import qdarkstyle

from src.gui.premium_gui import PremiumDocumentProcessor, WORKSPACE_STYLE
from test_pipeline import _pipeline, _synthetic_image, _font, DeterministicProvider, FIELD_VALUES
from PIL import Image, ImageDraw


class ShowcaseFixtureProvider(DeterministicProvider):
    def generate(self, prompt, max_tokens=128, temperature=0.0):
        instruction = prompt.partition('from this text:')[0]
        return super().generate(instruction, max_tokens=max_tokens, temperature=temperature)


def _merchant_application(path):
    """Fictional form; all displayed values are grounded in real OCR of this image."""
    image = Image.new("RGB", (1250, 1500), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.text((58, 33), "MERCHANT APPLICATION", font=_font(52), fill="#102234")
    draw.text((60, 109), "FICTIONAL DEMONSTRATION  /  NOT A REAL APPLICATION", font=_font(23), fill="#344e64")
    y = 195
    sections = [
        ("01  BUSINESS INFORMATION", [
            "Business Name: Example Harbor Coffee LLC",
            "EIN: 99-9999999",
            "Business Type: Coffee Shop",
            "Years in Business: 4",
        ]),
        ("02  BUSINESS ADDRESS & CONTACT", [
            "Address: 123 Example Avenue",
            "City: New York",
            "State: NY",
            "ZIP Code: 10001",
            "Phone: 212-555-0100",
            "Email: finance@example.com",
        ]),
        ("03  FUNDING INFORMATION", [
            "Requested Funding Amount: $75,000",
            "Annual Revenue: $525,000",
            "Processing Volume: $48,000",
        ]),
    ]
    for title, lines in sections:
        draw.text((74, y + 9), title[4:], font=_font(29), fill="#102234")
        y += 61
        for line in lines:
            draw.text((74, y), line, font=_font(36), fill="#14212b")
            y += 68
        y += 21
    draw.text((64, 1440), "Synthetic sample for software testing. No real applicant data.", font=_font(22), fill="#44586b")
    image.save(path)


def test_workspace_preview_and_real_ocr(tmp_path):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(qdarkstyle.load_stylesheet_pyside6() + WORKSPACE_STYLE)
    window = PremiumDocumentProcessor(data_dir=tmp_path)
    window.startup_check_timer.stop()
    window.pipeline = _pipeline(tmp_path)
    window.pipeline.llm.provider = ShowcaseFixtureProvider()
    source = tmp_path / "merchant_application_demo.png"
    _merchant_application(source)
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
        assert result["validation_status"] == "passed", result.get("flagged_issues")
        assert result["merchant_name"] == FIELD_VALUES["merchant_name"]
        assert result["review_state"] == "ready_for_review"
        assert result["review_approved"] is False
        assert view.validation.text() == "Passed"
        assert view.review.text() == "Ready For Review"
        assert view.funding.text() == "$75,000"
        assert view.revenue.text() == "$525,000"
        assert view.volume.text() == "$48,000"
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
        assert view.funding.text() == "—"
        assert view.revenue.text() == "—"
        assert view.volume.text() == "—"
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

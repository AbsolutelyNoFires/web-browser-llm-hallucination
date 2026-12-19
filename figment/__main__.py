import sys

from PySide6.QtWidgets import QApplication


def main() -> int:
    app = QApplication(sys.argv)
    app.setOrganizationName("Figment")
    app.setApplicationName("Figment")

    from .app import BrowserWindow  # after QApplication exists (WebEngine needs it)

    window = BrowserWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

from PySide6.QtCore import QThread, Signal


class AsyncJob(QThread):
    result_ready = Signal(object)
    failed = Signal(str)

    def __init__(self, action, parent=None):
        super().__init__(parent)
        self.action = action

    def run(self):
        try:
            self.result_ready.emit(self.action())
        except Exception as error:
            # Les services ne remontent jamais de secret ni de corps HTTP.
            message = str(error) if isinstance(error, (ValueError, RuntimeError)) else 'Le traitement a échoué'
            self.failed.emit(message)

def test_main_window_opens(qapp):
    from services import DatabaseService
    from ui.main_window import MainWindow
    DatabaseService().create_tables()
    window = MainWindow()
    try:
        window.show()
        qapp.processEvents()
        assert window.isVisible()
        assert window.task_model.rowCount() == 0
    finally:
        window.close()
        qapp.processEvents()

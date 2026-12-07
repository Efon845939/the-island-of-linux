# Offscreen render test

Runs the real island QML outside Plasma and saves a picture of every page. Kirigami, sensors and the native plugin are replaced by small stubs (`stubs/`, `native_stub/`), so QML errors and layout problems show up before an install.

It does not cover `main.qml`, `IslandWindow.qml`, or anything that needs a live Plasma session (real blur, window behaviour, shortcuts).

Needs PySide6 on `PYTHONPATH`:

```bash
QSG_RENDER_LOOP=basic PYTHONPATH=/path/to/pyside python3 run.py
```

Pictures are written to `shots/`. The last line printed should be `NO QML MESSAGES AT END`.

"""Launch the native LT Miner window using the operating system WebView."""

import sys

import webview

from miner.app import Desktop, page


def main():
    app = Desktop()
    app._window = webview.create_window(
        "LaTeX Table Miner",
        html=page(),
        js_api=app,
        width=1240,
        height=836,
        min_size=(880, 600),
        background_color="#FAF9F5",
    )
    app._window.events.closing += app.cancel
    webview.start(gui="edgechromium" if sys.platform == "win32" else None)


if __name__ == "__main__":
    main()

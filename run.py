"""Run Smart Lecture Accessibility Assistant locally."""

import threading
import time
import webbrowser

import uvicorn

if __name__ == "__main__":
    url = "http://127.0.0.1:8000"
    server = uvicorn.Server(
        uvicorn.Config(
            "backend.main:app",
            host="127.0.0.1",
            port=8000,
            reload=False,
        )
    )

    def open_browser_when_ready():
        while not server.started and not server.should_exit:
            time.sleep(0.1)
        if server.started and not webbrowser.open(url, new=2):
            print(f"Could not open a browser automatically. Visit {url}")

    threading.Thread(target=open_browser_when_ready, daemon=True).start()
    server.run()

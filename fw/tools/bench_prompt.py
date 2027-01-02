"""A large window that tells the person at the bench what to do, and when it was seen.

    with Prompt("Home switch") as prompt:
        prompt.show("PRESS the switch", "darkgreen")
        ...                       # wait for the event in the recording, not for a time
        prompt.show("Seen: 3 of 10", "gray30")

The window runs in its own process, so a script that is busy with a serial port does not freeze it.
"""
import json
import subprocess
import sys


class Prompt:
    def __init__(self, title="UpBox bench"):
        self._window = subprocess.Popen([sys.executable, __file__, title], stdin=subprocess.PIPE, text=True, encoding="ascii")

    def show(self, text, colour="gray30"):
        """Raises OSError once the person has closed the window: then nobody sees the steps."""
        self._window.stdin.write(json.dumps([colour, text]) + "\n")
        self._window.stdin.flush()

    def close(self):
        try:
            self._window.stdin.close()
        except OSError:
            pass
        self._window.wait(timeout=10)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def main():
    import queue
    import threading
    import tkinter

    lines = queue.Queue()

    def read():
        for line in sys.stdin:
            lines.put(json.loads(line))
        lines.put(None)

    window = tkinter.Tk()
    window.title(sys.argv[1] if len(sys.argv) > 1 else "UpBox bench")
    window.attributes("-topmost", True)
    window.geometry("900x360+200+120")
    label = tkinter.Label(window, font=("Segoe UI", 54, "bold"), fg="white", bg="gray30", wraplength=860)
    label.pack(expand=True, fill="both")

    def tick():
        while not lines.empty():
            line = lines.get()
            if line is None:
                window.destroy()
                return
            label.config(bg=line[0], text=line[1])
        window.after(50, tick)

    threading.Thread(target=read, daemon=True).start()
    tick()
    window.mainloop()


if __name__ == "__main__":
    main()

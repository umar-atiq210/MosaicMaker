# MosaicMaker: the window of the app (Python and Tkinter)
# The parallel work is done by the C++ program mosaic.exe. This file only
# collects the settings, runs mosaic.exe and shows the result.
import os
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

Image.MAX_IMAGE_PIXELS = None      # allow very large mosaics

FOLDER = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(FOLDER, "mosaic.exe" if os.name == "nt" else "mosaic")
RESULT = os.path.join(FOLDER, "result.png")
PHOTO_TYPES = [("Photos", "*.jpg *.jpeg *.png")]


class App:
    def __init__(self, window):
        self.window = window
        window.title("MosaicMaker")
        window.geometry("1100x700")
        window.minsize(800, 600)

        self.photo_path = ""
        self.tiles_folder = os.path.join(FOLDER, "tiles")
        self.photo = None          # the main photo
        self.image = None          # the image shown on the right side
        self.has_mosaic = False
        self.zoom = 1.0
        self.center_x = 0
        self.center_y = 0

        self.make_controls()
        self.make_preview()

    # ---------- Left side: buttons and settings ----------

    def make_controls(self):
        panel = ttk.Frame(self.window, padding=12)
        panel.pack(side="left", fill="y")

        ttk.Button(panel, text="1. Choose photo", command=self.choose_photo).pack(fill="x")
        self.photo_label = ttk.Label(panel, text="No photo chosen")
        self.photo_label.pack(anchor="w", pady=(2, 8))

        ttk.Button(panel, text="2. Choose tiles folder", command=self.choose_tiles).pack(fill="x")
        self.tiles_label = ttk.Label(panel, text="Folder: tiles")
        self.tiles_label.pack(anchor="w", pady=(2, 8))

        self.cell_size = self.add_setting(panel, "Cell size (small = more detail)", 5, 2, 50)
        self.tile_size = self.add_setting(panel, "Tile size in mosaic (pixels)", 32, 8, 64)
        self.max_reuse = self.add_setting(panel, "Use one tile at most (0 = no limit)", 10, 0, 1000)
        self.color = self.add_setting(panel, "Colour adjustment (%)", 30, 0, 100)
        self.threads = self.add_setting(panel, "Threads", os.cpu_count() or 4, 1, 64)
        self.cell_size.trace_add("write", lambda *args: self.show_cells())

        self.start_button = ttk.Button(panel, text="3. Generate mosaic", command=self.start)
        self.start_button.pack(fill="x", pady=(12, 4))
        self.save_button = ttk.Button(panel, text="4. Save mosaic as...", command=self.save, state="disabled")
        self.save_button.pack(fill="x")

        self.progress = ttk.Progressbar(panel, mode="indeterminate")
        self.progress.pack(fill="x", pady=8)
        self.info = tk.Label(panel, text="Choose a photo to start.", justify="left", anchor="nw",
                             font=("Consolas", 9), wraplength=270)
        self.info.pack(fill="both", expand=True)

    def add_setting(self, panel, text, value, smallest, largest):
        ttk.Label(panel, text=text).pack(anchor="w", pady=(6, 0))
        variable = tk.StringVar(value=str(value))
        ttk.Spinbox(panel, from_=smallest, to=largest, textvariable=variable).pack(fill="x")
        return variable

    # ---------- Right side: preview with zoom ----------

    def make_preview(self):
        self.title = ttk.Label(self.window, text="Preview", padding=6)
        self.title.pack(anchor="w")
        self.canvas = tk.Canvas(self.window, bg="#222222", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda event: self.draw())
        self.canvas.bind("<MouseWheel>", lambda event: self.change_zoom(event.delta > 0))
        self.canvas.bind("<ButtonPress-1>", self.drag_start)
        self.canvas.bind("<B1-Motion>", self.drag_move)
        self.canvas.bind("<Double-Button-1>", lambda event: self.fit())

    def show(self, image, title):
        self.image = image
        self.title.config(text=title)
        self.fit()

    def fit(self):
        # show the full image in the middle
        if self.image is None:
            return
        self.zoom = 1.0
        self.center_x = self.image.width / 2
        self.center_y = self.image.height / 2
        self.draw()

    def scale(self):
        # screen pixels for one image pixel
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        return min(width / self.image.width, height / self.image.height) * self.zoom

    def draw(self):
        # draw only the part of the image that is visible on the screen
        self.canvas.delete("all")
        if self.image is None:
            return
        width = self.canvas.winfo_width()
        height = self.canvas.winfo_height()
        scale = self.scale()
        left = max(0, int(self.center_x - width / 2 / scale))
        top = max(0, int(self.center_y - height / 2 / scale))
        right = min(self.image.width, int(self.center_x + width / 2 / scale) + 1)
        bottom = min(self.image.height, int(self.center_y + height / 2 / scale) + 1)
        if right <= left or bottom <= top:
            return
        size = (max(1, round((right - left) * scale)), max(1, round((bottom - top) * scale)))
        method = Image.NEAREST if scale > 1 else Image.BILINEAR
        part = self.image.resize(size, method, box=(left, top, right, bottom))
        self.canvas_image = ImageTk.PhotoImage(part)
        x = width / 2 + (left - self.center_x) * scale
        y = height / 2 + (top - self.center_y) * scale
        self.canvas.create_image(x, y, image=self.canvas_image, anchor="nw")

    def change_zoom(self, zoom_in):
        if self.image is None:
            return
        self.zoom = self.zoom * 1.25 if zoom_in else self.zoom / 1.25
        self.zoom = min(60, max(1, self.zoom))
        if self.zoom == 1:
            self.fit()
        else:
            self.draw()

    def drag_start(self, event):
        self.last_x, self.last_y = event.x, event.y

    def drag_move(self, event):
        if self.image is None:
            return
        scale = self.scale()
        self.center_x -= (event.x - self.last_x) / scale
        self.center_y -= (event.y - self.last_y) / scale
        self.center_x = min(self.image.width, max(0, self.center_x))
        self.center_y = min(self.image.height, max(0, self.center_y))
        self.last_x, self.last_y = event.x, event.y
        self.draw()

    # ---------- What the buttons do ----------

    def choose_photo(self):
        path = filedialog.askopenfilename(filetypes=PHOTO_TYPES)
        if path:
            self.open_photo(path)

    def open_photo(self, path):
        try:
            self.photo = Image.open(path).convert("RGB")
        except Exception:
            messagebox.showerror("MosaicMaker", "This photo could not be opened.")
            return
        self.photo_path = path
        self.photo_label.config(text=os.path.basename(path)[:36])
        self.show_cells()

    def choose_tiles(self):
        folder = filedialog.askdirectory()
        if folder:
            self.tiles_folder = folder
            self.tiles_label.config(text="Folder: " + os.path.basename(folder)[:28])

    def show_cells(self):
        # live preview: one flat colour for every cell
        if self.photo is None or not self.cell_size.get().isdigit():
            return
        size = int(self.cell_size.get())
        if size < 1:
            return
        cols = self.photo.width // size
        rows = self.photo.height // size
        if cols == 0 or rows == 0:
            return
        area = self.photo.crop((0, 0, cols * size, rows * size))
        self.show(area.resize((cols, rows), Image.BOX), f"Preview of cells: {cols} x {rows} = {cols * rows} tiles needed")

    def read_settings(self):
        # check every setting before running the engine
        checks = [("Cell size", self.cell_size, 1, 1000), ("Tile size", self.tile_size, 1, 256),
                  ("Threads", self.threads, 1, 64), ("Tile limit", self.max_reuse, 0, 1000000),
                  ("Colour adjustment", self.color, 0, 100)]
        values = []
        for name, variable, smallest, largest in checks:
            text = variable.get().strip()
            if not text.isdigit() or not smallest <= int(text) <= largest:
                messagebox.showerror("MosaicMaker", f"{name} must be a number from {smallest} to {largest}.")
                return None
            values.append(str(int(text)))
        return values

    def start(self):
        if self.photo_path == "":
            messagebox.showinfo("MosaicMaker", "Please choose a photo first.")
            return
        if not os.path.exists(ENGINE):
            messagebox.showerror("MosaicMaker", "mosaic.exe was not found. Compile mosaic.cpp first.")
            return
        settings = self.read_settings()
        if settings is None:
            return
        command = [ENGINE, self.photo_path, self.tiles_folder, RESULT] + settings
        self.start_button.config(state="disabled")
        self.save_button.config(state="disabled")
        self.info.config(text="Working...")
        self.progress.start()
        # run the engine in a second thread so the window does not freeze
        self.engine_result = None
        threading.Thread(target=self.run_engine, args=(command,), daemon=True).start()
        self.wait_for_engine()

    def wait_for_engine(self):
        # look every 100 ms if the engine has finished
        if self.engine_result is None:
            self.window.after(100, self.wait_for_engine)
        else:
            ok, text = self.engine_result
            self.finish(ok, text)

    def run_engine(self, command):
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            result = subprocess.run(command, capture_output=True, text=True, creationflags=flags)
            ok = result.returncode == 0
            text = result.stdout.strip() or "The engine stopped without a message."
        except OSError as error:
            ok = False
            text = str(error)
        self.engine_result = (ok, text)

    def finish(self, ok, text):
        self.progress.stop()
        self.start_button.config(state="normal")
        if not ok:
            self.info.config(text=text)
            if self.has_mosaic:
                self.save_button.config(state="normal")
            messagebox.showerror("MosaicMaker", text)
            return
        # the "Saved" line is about the temporary file, so it is not shown
        lines = [line for line in text.splitlines() if not line.startswith("Saved")]
        self.info.config(text="\n".join(lines))
        self.has_mosaic = True
        self.save_button.config(state="normal")
        with Image.open(RESULT) as image:
            self.show(image.convert("RGB"), "Mosaic: mouse wheel = zoom, drag = move, double click = full view")

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension=".png", initialfile="my_mosaic.png",
                                            filetypes=[("PNG image", "*.png"), ("JPG image", "*.jpg")])
        if not path:
            return
        try:
            if path.lower().endswith((".jpg", ".jpeg")):
                with Image.open(RESULT) as image:
                    image.convert("RGB").save(path, quality=92)
            else:
                shutil.copyfile(RESULT, path)
        except Exception as error:
            messagebox.showerror("MosaicMaker", f"The mosaic could not be saved.\n{error}")
            return
        messagebox.showinfo("MosaicMaker", "Mosaic saved.")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()

"""Desktop upload and FPGA recognition of a single handwritten number."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from PIL import Image, ImageDraw, ImageTk
from fpga_protocol import BoardClient
from number_input import prepare_number
from number_recognition import recognize_number

ROOT = Path(__file__).resolve().parent


class NumberApp:
    def __init__(self, root, quartus_root=None):
        self.root, self.quartus_root = root, quartus_root
        self.digits, self.path, self.boxes = [], None, []
        self.busy = False
        self.messages = queue.Queue()
        root.title('Handwritten number → FPGA')
        root.geometry('950x720')
        panel = ttk.Frame(root, padding=20)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='Recognize a handwritten number', font=('', 20, 'bold')).pack(anchor='w')
        ttk.Label(panel, text='Choose one line of separated digits on plain paper. Crop the photo before opening.\n'
                  'Check the boxes: each box must contain exactly one digit. Touching digits are unsupported.\n'
                  'Close other JTAG clients and program the existing GUI firmware first. Avoid board keys during recognition.',
                  wraplength=880).pack(anchor='w', pady=10)
        controls = ttk.Frame(panel)
        controls.pack(fill='x')
        self.choose = ttk.Button(controls, text='Choose number image…', command=self.load)
        self.choose.pack(side='left')
        self.polarity = tk.StringVar(value='auto')
        self.background = ttk.Combobox(controls, textvariable=self.polarity, values=['auto', 'dark', 'light'],
                                      state='readonly', width=8)
        self.background.pack(side='left', padx=8)
        self.background.bind('<<ComboboxSelected>>', lambda e: self.prepare())
        ttk.Label(controls, text='Mode:').pack(side='left')
        self.mode = tk.StringVar(value='accel')
        self.mode_box = ttk.Combobox(controls, textvariable=self.mode, values=['accel', 'cpu', 'both'],
                                    state='readonly', width=8)
        self.mode_box.pack(side='left', padx=8)
        self.run_button = ttk.Button(controls, text='Recognize on FPGA', command=self.run, state='disabled')
        self.run_button.pack(side='left')
        self.canvas = tk.Canvas(panel, width=880, height=330, background='#e5ebf3', highlightthickness=0)
        self.canvas.pack(fill='x', pady=12)
        self.strip = tk.Canvas(panel, height=65, background='black', highlightthickness=0)
        self.strip.pack(fill='x')
        self.status = tk.StringVar(value='No image selected')
        ttk.Label(panel, textvariable=self.status, wraplength=880).pack(anchor='w', pady=10)
        self.result = tk.StringVar(value='')
        ttk.Label(panel, textvariable=self.result, font=('', 24, 'bold'), wraplength=880).pack(anchor='w')
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(50, self.poll)

    def close(self):
        if self.busy:
            messagebox.showinfo('Recognition running', 'Wait for recognition to finish before closing.')
            return
        self.root.destroy()

    def load(self):
        path = filedialog.askopenfilename(filetypes=[('Images', '*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff')])
        if path:
            self.path = Path(path)
            self.prepare()

    def prepare(self):
        if not self.path or self.busy:
            return
        self.digits = []
        self.result.set('')
        self.canvas.delete('all')
        self.strip.delete('all')
        try:
            photo, self.boxes, self.digits = prepare_number(self.path, self.polarity.get())
            draw = ImageDraw.Draw(photo)
            for i, box in enumerate(self.boxes):
                draw.rectangle(box, outline='#2563eb', width=2)
                draw.text((box[0], max(0, box[1]-12)), str(i+1), fill='#2563eb')
            photo.thumbnail((880, 330))
            self.photo = ImageTk.PhotoImage(photo)
            self.canvas.create_image(440, 165, image=self.photo)
            strip = Image.new('L', (28*len(self.digits), 28))
            for i, digit in enumerate(self.digits):
                strip.paste(digit, (28*i, 0))
            strip.thumbnail((880, 56))
            self.strip_photo = ImageTk.PhotoImage(strip.resize((strip.width, 56), Image.Resampling.NEAREST))
            self.strip.create_image(10, 4, image=self.strip_photo, anchor='nw')
            self.status.set(f'{self.path.name}: {len(self.digits)} digit regions. Check every box before recognizing.')
        except Exception as error:
            self.digits = []
            self.status.set(str(error))
        self.run_button.configure(state='normal' if self.digits else 'disabled')

    def run(self):
        if self.busy or not self.digits:
            return
        self.busy = True
        for widget in (self.choose, self.background, self.mode_box, self.run_button):
            widget.configure(state='disabled')
        self.result.set('')
        self.status.set('Connecting to FPGA…')
        digits, mode = list(self.digits), self.mode.get()
        metadata = dict(image=str(self.path), boxes=self.boxes, polarity=self.polarity.get(), mode=mode)

        def work():
            client = None
            try:
                client = BoardClient.open(quartus_root=self.quartus_root)
                report = recognize_number(client, digits, mode,
                    progress=lambda n, total, record: self.messages.put(('progress', f'Recognized {n}/{total} digits…')))
                report.update(metadata)
                directory = ROOT/'outputs'/('number_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
                directory.mkdir(parents=True)
                for i, digit in enumerate(digits):
                    digit.save(directory/f'digit_{i+1:02d}.png')
                report['timing_scope'] = 'Compute totals exclude host segmentation and JTAG transfers.'
                (directory/'report.json').write_text(json.dumps(report, indent=2))
                self.messages.put(('done', (report, directory)))
            except Exception as error:
                self.messages.put(('error', str(error)))
            finally:
                if client:
                    client.close()
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == 'progress':
                    self.status.set(value)
                    continue
                self.busy = False
                self.choose.configure(state='normal')
                self.background.configure(state='readonly')
                self.mode_box.configure(state='readonly')
                self.run_button.configure(state='normal')
                if kind == 'error':
                    self.status.set(value)
                else:
                    report, directory = value
                    self.result.set('  |  '.join(f'{m}: {n}' for m, n in report['numbers'].items()))
                    mismatch = len(set(report['numbers'].values())) > 1
                    self.status.set(('CPU and accelerator disagree! ' if mismatch else '') +
                                    f'Report and transmitted digits saved to {directory}. HEX0 shows the final digit.')
        except queue.Empty:
            pass
        self.root.after(50, self.poll)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--quartus-root', type=Path)
    args = parser.parse_args()
    root = tk.Tk()
    NumberApp(root, args.quartus_root)
    root.mainloop()

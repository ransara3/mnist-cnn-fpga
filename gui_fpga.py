"""Desktop image upload, physical-button control and timing dashboard for DE2-115."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
from PIL import Image, ImageTk
from fpga_protocol import BoardClient
from image_input import load_photo, prepare_image

ROOT = Path(__file__).resolve().parent
NAVY = '#14243a'
BLUE = '#2563eb'
BG = '#f1f5f9'
INK = '#14243a'
MUTED = '#52647a'


def image_label(path):
    path = Path(path)
    return f'{path.parent.name}/{path.name}' if path.parent.name else path.name


class BoardWorker(threading.Thread):
    def __init__(self, jobs, messages, quartus_root):
        super().__init__(daemon=True)
        self.jobs, self.messages = jobs, messages
        self.quartus_root = quartus_root
        self.client = None
        self.stopping = threading.Event()
        self.deadline = None

    def emit(self, kind, value=None):
        self.messages.put((kind, value))

    def event(self, value):
        if value['event'] == 'start':
            self.deadline = time.monotonic() + 15
        if value['event'] in ('complete', 'error'):
            self.deadline = None
        self.emit('event', value)

    def disconnect(self):
        if self.client is not None:
            self.client.close()
            self.client = None
        self.deadline = None

    def run(self):
        try:
            while not self.stopping.is_set():
                try:
                    job = self.jobs.get(timeout=.02)
                except queue.Empty:
                    job = None
                try:
                    if job:
                        name, value = job
                        if name == 'disconnect':
                            self.disconnect(); self.emit('disconnected')
                        elif name in ('connect', 'program'):
                            self.disconnect()
                            if name == 'program':
                                command = [sys.executable, str(ROOT/'program_fpga.py'), '--board', 'de2-115']
                                if self.quartus_root:
                                    command.extend(['--quartus-root', str(self.quartus_root)])
                                result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, timeout=180)
                                if result.returncode:
                                    raise RuntimeError(result.stdout + '\n' + result.stderr)
                                self.emit('log', 'FPGA programmed successfully.')
                            self.client = BoardClient.open(self.event, self.quartus_root)
                            self.emit('connected')
                        elif name == 'upload':
                            info = self.client.upload(value['pixels'], lambda fraction: self.emit('progress', fraction))
                            info.update(value['metadata'])
                            self.emit('uploaded', info)
                        elif name == 'run':
                            self.client.run(value)
                            self.deadline = time.monotonic()+15
                    if self.client:
                        self.client.poll()
                    if self.deadline and time.monotonic() > self.deadline:
                        raise TimeoutError('No complete FPGA result within 15 seconds. Reprogram and reconnect.')
                except Exception as error:
                    self.disconnect()
                    self.emit('failure', str(error))
        finally:
            self.disconnect()


class CropDialog:
    """Choose source coordinates before normalization; no resized-pixel crop."""
    def __init__(self, parent, photo, initial_box, callback):
        self.window = tk.Toplevel(parent)
        self.window.title('Crop one digit · drag a rectangle')
        self.window.configure(bg=BG)
        self.window.transient(parent)
        self.source = photo
        self.callback = callback
        self.box = initial_box
        tk.Label(self.window, text='Drag around ONE complete digit. Leave a small border; exclude other writing.',
                 bg=BG, fg=INK, font=('DejaVu Sans', 11), padx=16, pady=12).pack()
        thumb=photo.copy();thumb.thumbnail((760,620),Image.Resampling.LANCZOS)
        self.scale=thumb.width/photo.width
        self.offset=((780-thumb.width)//2,(640-thumb.height)//2)
        self.photo=ImageTk.PhotoImage(thumb)
        self.canvas=tk.Canvas(self.window,width=780,height=640,bg='#25354b',highlightthickness=0,cursor='crosshair')
        self.canvas.pack(padx=14)
        self.canvas.create_image(*self.offset,image=self.photo,anchor='nw')
        self.rectangle=None;self.start_point=None
        if initial_box:
            self.draw(initial_box)
        self.canvas.bind('<ButtonPress-1>',self.begin)
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<ButtonRelease-1>',self.drag)
        controls=ttk.Frame(self.window,padding=14);controls.pack(fill='x')
        ttk.Button(controls,text='Cancel',command=self.window.destroy).pack(side='right')
        ttk.Button(controls,text='Use selected area',style='Accent.TButton',command=self.apply).pack(side='right',padx=8)
        self.window.wait_visibility()
        self.window.grab_set()

    def coordinates(self,event):
        x=(event.x-self.offset[0])/self.scale;y=(event.y-self.offset[1])/self.scale
        return max(0,min(self.source.width,round(x))),max(0,min(self.source.height,round(y)))

    def begin(self,event):
        self.start_point=self.coordinates(event)

    def drag(self,event):
        if self.start_point is None:
            return
        x0,y0=self.start_point;x1,y1=self.coordinates(event)
        self.box=(min(x0,x1),min(y0,y1),max(x0,x1),max(y0,y1))
        self.draw(self.box)

    def draw(self,box):
        if self.rectangle is not None:
            self.canvas.delete(self.rectangle)
        x0,y0,x1,y1=box;ox,oy=self.offset;s=self.scale
        self.rectangle=self.canvas.create_rectangle(ox+x0*s,oy+y0*s,ox+x1*s,oy+y1*s,outline='#60a5fa',width=3)

    def apply(self):
        if not self.box or self.box[2]-self.box[0]<4 or self.box[3]-self.box[1]<4:
            messagebox.showinfo('Select a digit','Drag a rectangle around one complete digit.',parent=self.window)
            return
        self.callback(self.box)
        self.window.destroy()


class App:
    def __init__(self, root, quartus_root=None, image_path=None):
        self.root = root
        root.title('MNIST FPGA Lab · DE2-115')
        root.geometry('1320x980')
        root.minsize(1250, 850)
        root.configure(bg=BG)
        self.jobs, self.messages = queue.Queue(), queue.Queue()
        self.worker = BoardWorker(self.jobs, self.messages, quartus_root)
        self.connected = self.busy = False
        self.image = self.path = self.upload_info = None
        self.source = None
        self.crop_box = None
        self.preprocess_info = {}
        self._prepare_after_id = None
        self.results = {}
        self.current_run = None
        self.last_report = None
        self.polarity = tk.StringVar(value='Auto background')
        self.center = tk.BooleanVar(value=True)
        self.enhance = tk.BooleanVar(value=True)
        self.deskew = tk.BooleanVar(value=True)
        self.cleanup = tk.IntVar(value=18)
        self.stroke = tk.StringVar(value='Normal')
        self.preprocess_text = tk.StringVar(value='Select one digit. Photos are cleaned and centred automatically.')
        self.state_text = tk.StringVar(value='Connect the board to begin')
        self.file_text = tk.StringVar(value='No image selected')
        self.upload_text = tk.StringVar(value='No image stored in this GUI session')
        self.speed_text = tk.StringVar(value='—')
        self.detail_text = tk.StringVar(value='Upload once. Run with board keys or the controls below.')
        self.connection_text = tk.StringVar(value='DISCONNECTED')
        self._layout()
        self.worker.start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(50, self._messages)
        if image_path:
            self.load_image(Path(image_path))
        self._controls()

    def _layout(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background=BG)
        style.configure('TButton', font=('DejaVu Sans', 10), padding=(12, 9))
        style.configure('Accent.TButton', background=BLUE, foreground='white')
        style.map('Accent.TButton', background=[('active', '#1d4ed8'), ('disabled', '#b8c5d8')])
        style.configure('Treeview', rowheight=43, font=('DejaVu Sans', 10), background='white', fieldbackground='white')
        style.configure('Treeview.Heading', font=('DejaVu Sans', 9, 'bold'), padding=9)
        header = tk.Frame(self.root, bg=NAVY, padx=24, pady=16)
        header.pack(fill='x')
        tk.Label(header, text='MNIST / FPGA LAB', bg=NAVY, fg='white', font=('DejaVu Sans', 19, 'bold')).pack(side='left')
        tk.Label(header, text='DE2-115  ·  RISC-V + CNN  ·  50 MHz', bg=NAVY, fg='#c8d7ea', font=('DejaVu Sans', 10)).pack(side='right')
        toolbar = ttk.Frame(self.root, padding=(20, 12))
        toolbar.pack(fill='x')
        self.program_button = ttk.Button(toolbar, text='Program FPGA', command=lambda: self.start('program'))
        self.program_button.pack(side='left', padx=(0, 8))
        self.connect_button = ttk.Button(toolbar, text='Connect', command=lambda: self.start('connect'))
        self.connect_button.pack(side='left', padx=(0, 8))
        self.disconnect_button = ttk.Button(toolbar, text='Disconnect', command=lambda: self.start('disconnect'))
        self.disconnect_button.pack(side='left')
        tk.Label(toolbar, textvariable=self.connection_text, bg=BG, fg=MUTED, font=('DejaVu Sans', 10, 'bold')).pack(side='right')
        body = ttk.Frame(self.root, padding=(20, 0, 20, 12))
        body.pack(fill='both', expand=True)
        body.columnconfigure(0, weight=0)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)
        left_holder = tk.Frame(body, bg='white')
        left_holder.grid(row=0, column=0, sticky='nsew', padx=(0, 16))
        upload_panel = tk.Frame(left_holder, bg='white', padx=18, pady=8)
        upload_panel.pack(side='bottom', fill='x')
        scroll_shell = tk.Frame(left_holder, bg='white')
        scroll_shell.pack(fill='both', expand=True)
        scroll = tk.Canvas(scroll_shell, width=555, height=560, bg='white', highlightthickness=0)
        scrollbar = ttk.Scrollbar(scroll_shell, orient='vertical', command=scroll.yview)
        scrollbar.pack(side='right', fill='y')
        scroll.pack(side='left', fill='both', expand=True)
        scroll.configure(yscrollcommand=scrollbar.set)
        left = tk.Frame(scroll, bg='white', padx=18, pady=16)
        inner = scroll.create_window((0, 0), window=left, anchor='nw')
        left.bind('<Configure>', lambda event: scroll.configure(scrollregion=scroll.bbox('all')))
        scroll.bind('<Configure>', lambda event: scroll.itemconfigure(inner, width=event.width))
        tk.Label(left, text='01   SELECT & UPLOAD', bg='white', fg=MUTED, font=('DejaVu Sans', 10, 'bold')).pack(anchor='w')
        previews = tk.Frame(left, bg='white')
        previews.pack(pady=(12, 6))
        tk.Label(previews, text='ORIGINAL PHOTO · click to crop', bg='white', fg=MUTED, font=('DejaVu Sans', 9)).grid(row=0, column=0, pady=5)
        tk.Label(previews, text='EXACT FPGA INPUT · 28 × 28', bg='white', fg=MUTED, font=('DejaVu Sans', 9)).grid(row=0, column=1, pady=5)
        self.source_canvas = tk.Canvas(previews, width=280, height=280, bg='#e5ebf3', highlightthickness=0, cursor='crosshair')
        self.source_canvas.grid(row=1, column=0, padx=(0, 12))
        self.source_canvas.bind('<Button-1>', lambda event: self.open_crop())
        self.preview = tk.Canvas(previews, width=224, height=224, bg='#0c1523', highlightthickness=0)
        self.preview.grid(row=1, column=1)
        self.preview.create_text(112, 112, text='Choose a digit image', fill='#b4c6dc', font=('DejaVu Sans', 10))
        tk.Label(left, text='The model uses 28 × 28 pixels. The photo view retains the original detail.', bg='white', fg=MUTED, font=('DejaVu Sans', 9)).pack()
        tk.Label(left, textvariable=self.file_text, wraplength=510, bg='white', fg=INK, font=('DejaVu Sans', 9)).pack(pady=7)
        file_buttons = tk.Frame(left, bg='white'); file_buttons.pack(fill='x')
        self.choose_button = ttk.Button(file_buttons, text='Choose image…', command=self.choose)
        self.choose_button.pack(side='left', expand=True, fill='x', padx=(0, 6))
        self.crop_button = ttk.Button(file_buttons, text='Crop photo…', command=self.open_crop)
        self.crop_button.pack(side='left', expand=True, fill='x', padx=(0, 6))
        self.reset_crop_button = ttk.Button(file_buttons, text='Reset crop', command=self.reset_crop)
        self.reset_crop_button.pack(side='left', expand=True, fill='x')
        self.polarity_box = ttk.Combobox(left, textvariable=self.polarity, state='readonly',
                                        values=['Auto background', 'Dark ink on white', 'Light ink on dark'])
        self.polarity_box.pack(fill='x', pady=(9, 6))
        self.polarity_box.bind('<<ComboboxSelected>>', lambda event: self.prepare())
        options = tk.Frame(left, bg='white'); options.pack(fill='x')
        self.center_box = tk.Checkbutton(options, text='Centre digit', variable=self.center,
                                        command=self.prepare, bg='white', fg=INK, activebackground='white')
        self.center_box.pack(side='left')
        self.enhance_box = tk.Checkbutton(options, text='Clean shadows / paper lines', variable=self.enhance,
                                         command=self.prepare, bg='white', fg=INK, activebackground='white')
        self.enhance_box.pack(side='left', padx=12)
        self.deskew_box = tk.Checkbutton(options, text='Straighten slant', variable=self.deskew,
                                        command=self.prepare, bg='white', fg=INK, activebackground='white')
        self.deskew_box.pack(side='left')
        tuning = tk.Frame(left, bg='white'); tuning.pack(fill='x', pady=5)
        tk.Label(tuning, text='Ink cleanup', bg='white', fg=MUTED, font=('DejaVu Sans', 9)).pack(side='left')
        self.cleanup_scale = tk.Scale(tuning, from_=0, to=45, orient='horizontal', variable=self.cleanup,
                                      length=180, bg='white', highlightthickness=0, command=lambda value: self.schedule_prepare())
        self.cleanup_scale.pack(side='left', padx=(6, 12))
        tk.Label(tuning, text='Stroke', bg='white', fg=MUTED, font=('DejaVu Sans', 9)).pack(side='left')
        self.stroke_box = ttk.Combobox(tuning, textvariable=self.stroke, state='readonly', width=10, values=['Normal','Thicker','Thinner'])
        self.stroke_box.pack(side='left', padx=6)
        self.stroke_box.bind('<<ComboboxSelected>>', lambda event: self.prepare())
        tk.Label(left, textvariable=self.preprocess_text, wraplength=510, justify='left', bg='white', fg='#9a5a18', font=('DejaVu Sans', 9)).pack(anchor='w', pady=3)
        self.upload_button = ttk.Button(upload_panel, text='Upload to FPGA', style='Accent.TButton', command=self.upload)
        self.upload_button.pack(fill='x', pady=(10, 8))
        self.progress = ttk.Progressbar(upload_panel, mode='determinate', maximum=100)
        self.progress.pack(fill='x')
        tk.Label(upload_panel, textvariable=self.upload_text, wraplength=510, justify='left', bg='white', fg=MUTED, font=('DejaVu Sans', 9)).pack(anchor='w', pady=9)
        right = tk.Frame(body, bg='white', padx=20, pady=16)
        right.grid(row=0, column=1, sticky='nsew')
        tk.Label(right, text='02   RUN ON THE FPGA', bg='white', fg=MUTED, font=('DejaVu Sans', 10, 'bold')).pack(anchor='w')
        tk.Label(right, text='KEY0 → CPU     KEY1 → Accelerator     KEY2 → Both',
                 bg='#eaf1ff', fg='#234b86', padx=10, pady=12, font=('DejaVu Sans', 10)).pack(fill='x', pady=(12, 7))
        tk.Label(right, text='Keep this window connected while using the board buttons.',
                 bg='white', fg=MUTED, font=('DejaVu Sans', 9)).pack(anchor='w')
        buttons = tk.Frame(right, bg='white')
        buttons.pack(fill='x', pady=12)
        self.run_buttons = []
        for text, mode in [('Run CPU', 'cpu'), ('Run accelerator', 'accel'), ('Run both', 'both')]:
            button = ttk.Button(buttons, text=text, command=lambda m=mode: self.start('run', m),
                                style='Accent.TButton' if mode == 'both' else 'TButton')
            button.pack(side='left', expand=True, fill='x', padx=(0, 6))
            self.run_buttons.append(button)
        tk.Label(right, text='03   MEASURED RESULTS', bg='white', fg=MUTED, font=('DejaVu Sans', 10, 'bold')).pack(anchor='w', pady=(8, 10))
        columns = ('prediction', 'cycles', 'compute', 'core')
        self.table = ttk.Treeview(right, columns=columns, height=2, selectmode='none')
        self.table.heading('#0', text='Execution')
        self.table.column('#0', width=113, minwidth=95, stretch=False)
        for column, title, width in zip(columns, ['Digit', 'Clocks', 'Compute ms', 'Core ms'], [55, 103, 105, 90]):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, minwidth=width-10, anchor='center')
        self.table.insert('', 'end', iid='cpu', text='RISC-V CPU', values=('—', '—', '—', '—'))
        self.table.insert('', 'end', iid='accel', text='Accelerator', values=('—', '—', '—', '—'))
        self.table.pack(fill='x')
        speed = tk.Frame(right, bg='#eef7f3', padx=16, pady=12)
        speed.pack(fill='x', pady=(14, 8))
        tk.Label(speed, text='COMPUTE SPEEDUP', bg='#eef7f3', fg='#356a55', font=('DejaVu Sans', 9, 'bold')).pack(anchor='w')
        tk.Label(speed, textvariable=self.speed_text, bg='#eef7f3', fg='#126348', font=('DejaVu Sans', 25, 'bold')).pack(anchor='w')
        tk.Label(right, text='CPU / CPU-controlled acceleration. Upload and result transfer excluded.\nCore ms excludes CPU copy/control overhead.',
                 bg='white', fg=MUTED, justify='left', font=('DejaVu Sans', 9)).pack(anchor='w')
        tk.Label(right, textvariable=self.detail_text, bg='white', fg=INK, wraplength=570, justify='left', font=('DejaVu Sans', 10)).pack(anchor='w', pady=12)
        self.save_button = ttk.Button(right, text='Save result JSON…', command=self.save_report)
        self.save_button.pack(anchor='w')
        footer = ttk.Frame(self.root, padding=(20, 0, 20, 14))
        footer.pack(fill='x')
        tk.Label(footer, textvariable=self.state_text, bg=BG, fg=INK, anchor='w', font=('DejaVu Sans', 10, 'bold')).pack(fill='x', pady=(0, 6))
        self.log = scrolledtext.ScrolledText(footer, height=3, font=('DejaVu Sans Mono', 9), bg='#e5ebf3', fg=INK, relief='flat', state='disabled')
        self.log.pack(fill='x')

    def log_line(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', time.strftime('%H:%M:%S')+'  '+text+'\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def _controls(self):
        idle = not self.busy
        for button in (self.program_button, self.connect_button):
            button.configure(state='normal' if idle and not self.connected else 'disabled')
        self.disconnect_button.configure(state='normal' if self.connected and idle else 'disabled')
        self.choose_button.configure(state='normal' if idle else 'disabled')
        self.crop_button.configure(state='normal' if idle and self.source else 'disabled')
        self.reset_crop_button.configure(state='normal' if idle and self.crop_box else 'disabled')
        self.center_box.configure(state='normal' if idle else 'disabled')
        self.enhance_box.configure(state='normal' if idle else 'disabled')
        self.deskew_box.configure(state='normal' if idle else 'disabled')
        self.cleanup_scale.configure(state='normal' if idle else 'disabled')
        self.stroke_box.configure(state='readonly' if idle else 'disabled')
        self.polarity_box.configure(state='readonly' if idle else 'disabled')
        self.upload_button.configure(state='normal' if idle and self.connected and self.image is not None else 'disabled')
        for button in self.run_buttons:
            button.configure(state='normal' if idle and self.connected and self.upload_info else 'disabled')
        self.save_button.configure(state='normal' if self.last_report else 'disabled')

    def choose(self):
        name = filedialog.askopenfilename(title='Select one handwritten digit', filetypes=[('Images', '*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff'), ('All files', '*')])
        if name:
            self.load_image(Path(name))

    def load_image(self, path):
        try:
            self.source = load_photo(path)
        except Exception as error:
            messagebox.showerror('Image could not be opened', str(error)); return
        self.path = path
        self.crop_box = None
        photo = self.source.size != (28, 28)
        self.center.set(photo); self.enhance.set(photo); self.deskew.set(photo)
        self.cleanup.set(18); self.stroke.set('Normal'); self.polarity.set('Auto background')
        self.file_text.set(f'{image_label(path)} · {self.source.width} × {self.source.height}')
        self.prepare()

    def schedule_prepare(self):
        if self._prepare_after_id is not None:
            self.root.after_cancel(self._prepare_after_id)
        self._prepare_after_id = self.root.after(180, self.prepare)

    def render_source(self):
        thumb = self.source.copy(); thumb.thumbnail((280, 280), Image.Resampling.LANCZOS)
        self.source_photo = ImageTk.PhotoImage(thumb)
        ox, oy = (280-thumb.width)//2, (280-thumb.height)//2
        self.source_canvas.delete('all')
        self.source_canvas.create_image(ox, oy, image=self.source_photo, anchor='nw')
        if self.crop_box:
            scale = thumb.width/self.source.width
            x0,y0,x1,y1=self.crop_box
            self.source_canvas.create_rectangle(ox+x0*scale, oy+y0*scale, ox+x1*scale, oy+y1*scale, outline='#2563eb', width=2)

    def open_crop(self):
        if self.source is not None and not self.busy:
            CropDialog(self.root, self.source, self.crop_box, self.set_crop)

    def set_crop(self, box):
        self.crop_box=box; self.center.set(True); self.enhance.set(True); self.prepare()

    def reset_crop(self):
        self.crop_box=None; self.prepare()

    def prepare(self):
        self._prepare_after_id = None
        if not self.path:
            return
        self.render_source()
        try:
            polarity = {'Auto background': 'auto', 'Dark ink on white': 'dark', 'Light ink on dark': 'light'}[self.polarity.get()]
            image, info = prepare_image(self.path, polarity, self.center.get(), crop_box=self.crop_box,
                                       enhance=self.enhance.get(), cleanup=self.cleanup.get(),
                                       stroke=self.stroke.get().lower(), deskew=self.deskew.get(), return_details=True)
            self.image = image; self.preprocess_info=info
            self.photo = ImageTk.PhotoImage(image.resize((224, 224), Image.Resampling.NEAREST))
            self.preview.delete('all'); self.preview.create_image(112, 112, image=self.photo)
            self.preprocess_text.set(' '.join(info['warnings']) or 'Ready: one centred digit. Inspect its shape before uploading.')
            if self.upload_info:
                self.upload_text.set(f"FPGA still contains {image_label(self.upload_info['image'])}. Upload to replace it with this preview.")
            self._controls()
        except Exception as error:
            self.image = None
            self.preview.delete('all'); self.preview.create_text(112, 112, text='Select a clearer crop', fill='#b4c6dc')
            self.preprocess_text.set(str(error)); self._controls()

    def start(self, name, value=None):
        self.busy = True
        self.state_text.set({'connect': 'Connecting to GUI firmware…', 'program': 'Programming the FPGA, then connecting…',
                             'disconnect': 'Disconnecting…', 'run': 'Run requested; waiting for the FPGA…'}[name])
        self._controls()
        self.jobs.put((name, value))

    def upload(self):
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        directory = ROOT/'outputs'
        directory.mkdir(exist_ok=True)
        transmitted = directory/f'gui_input_{stamp}.png'
        self.image.save(transmitted)
        value = dict(pixels=self.image.tobytes(), metadata=dict(image=str(self.path),
                     transmitted_image=str(transmitted), preprocessing=dict(self.preprocess_info)))
        self.busy = True; self.progress['value'] = 0
        self.state_text.set('Uploading 784 pixels; inference will wait for a button press…')
        self._controls(); self.jobs.put(('upload', value))

    def _clear_results(self):
        self.results = {}; self.current_run = None; self.last_report = None
        self.speed_text.set('—')
        for mode in ('cpu', 'accel'):
            self.table.item(mode, values=('—', '—', '—', '—'))

    def event(self, event):
        kind = event['event']
        if kind == 'error':
            self.busy = False; self.state_text.set(event['message']); self.log_line(event['message'])
            return
        if self.upload_info is None or event['generation'] != self.upload_info['generation']:
            self.log_line('Received an event for an image outside this GUI session; upload your image first.')
            return
        if kind == 'start':
            self.busy = True; self.current_run = dict(event)
            for code, mode in ((1, 'cpu'), (2, 'accel')):
                if event['modes'] & code:
                    self.results.pop(mode, None)
                    self.table.item(mode, values=('…', '…', '…', '…'))
            self.speed_text.set('—')
            self.state_text.set(f"Running { {1:'CPU', 2:'accelerator', 3:'both paths'}[event['modes']] } · triggered by {event['trigger']}")
            self.log_line(f"Run {event['run_id']} started by {event['trigger']} for FPGA image #{event['generation']}.")
        elif kind == 'result':
            self.results[event['mode']] = event
            core = f"{event['accelerator_core_ms']:.4f}" if event['mode']=='accel' else '—'
            self.table.item(event['mode'], values=(event['prediction'], f"{event['cycles']:,}", f"{event['compute_ms']:.4f}", core))
            self.log_line(f"{event['mode']}: digit {event['prediction']}, {event['cycles']:,} clocks, {event['compute_ms']:.4f} ms.")
        elif kind == 'complete':
            self.busy = False
            required = [mode for code, mode in ((1,'cpu'), (2,'accel')) if event['modes'] & code]
            if any(mode not in self.results or self.results[mode]['run_id'] != event['run_id'] for mode in required):
                raise RuntimeError('Completion arrived without all results for this run')
            matched = None
            ratio = None
            if 'cpu' in self.results and 'accel' in self.results:
                matched = self.results['cpu']['prediction'] == self.results['accel']['prediction']
                ratio = self.results['cpu']['cycles']/self.results['accel']['cycles']
                self.speed_text.set(f'{ratio:.2f}×' if matched else 'MISMATCH')
            self.state_text.set('CPU and accelerator disagree — preserve the result' if matched is False else 'Complete · ready for another board-button press')
            self.detail_text.set(f"FPGA image: {image_label(self.upload_info['image'])} · image #{event['generation']}\n"
                                 f"Upload: {self.upload_info['upload_ms']:.1f} ms · checksum: 0x{self.upload_info['checksum']:04X}\n"
                                 f"Run #{event['run_id']} · {self.current_run.get('trigger', 'FPGA') if self.current_run else 'FPGA'} · results saved automatically")
            self.last_report = dict(timestamp_utc=datetime.now(timezone.utc).isoformat(), board='DE2-115', clock_hz=50_000_000,
                                    upload=self.upload_info, latest_run=self.current_run,
                                    results=list(self.results.values()), predictions_match=matched, compute_speedup=ratio,
                                    timing_scope='Compute excludes JTAG image transfer and result packets; accelerator includes CPU copy/control. Latest mode results share this uploaded image; run IDs identify separate runs.')
            (ROOT/'outputs/gui_results.json').write_text(json.dumps(self.last_report, indent=2)+'\n')

    def _messages(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == 'progress': self.progress['value'] = value*100
                elif kind == 'log': self.log_line(value)
                elif kind == 'connected':
                    self.connected = True; self.busy = False; self.upload_info = None
                    self._clear_results(); self.connection_text.set('CONNECTED · GUI FIRMWARE v3')
                    self.state_text.set('Connected. Choose an image and upload it to the FPGA.')
                    self.log_line('Connected to protocol v3. Physical KEY0 / KEY1 / KEY2 controls are available.')
                elif kind in ('disconnected', 'failure'):
                    self.connected = self.busy = False; self.upload_info = None
                    self.connection_text.set('DISCONNECTED')
                    self.state_text.set('Disconnected' if kind=='disconnected' else 'Connection stopped — see details below')
                    if kind == 'failure':
                        self.log_line(value); messagebox.showerror('FPGA connection', value)
                elif kind == 'uploaded':
                    self.busy = False; self.upload_info = value; self._clear_results()
                    self.upload_text.set(f"Stored on FPGA: {image_label(value['image'])}\nImage #{value['generation']} · {value['upload_ms']:.1f} ms\nChecksum verified: 0x{value['checksum']:04X}")
                    self.detail_text.set('Image is ready. Press KEY0, KEY1 or KEY2 on the board.\nHEX0 shows the latest prediction. Timings are shown here.')
                    self.state_text.set('Image uploaded. Waiting for a board button or a GUI run command.')
                    self.log_line('Upload verified. No inference has started.')
                elif kind == 'event': self.event(value)
                self._controls()
        except queue.Empty:
            pass
        except Exception as error:
            self.log_line(str(error)); self.busy = False
            self.jobs.put(('disconnect', None))
        self.root.after(50, self._messages)

    def save_report(self):
        name = filedialog.asksaveasfilename(title='Save FPGA measurement', defaultextension='.json', initialfile='fpga_measurement.json', filetypes=[('JSON', '*.json')])
        if name:
            Path(name).write_text(json.dumps(self.last_report, indent=2)+'\n')
            self.log_line(f'Saved measurement to {name}')

    def close(self):
        if self.busy and not messagebox.askyesno('Close during an operation?', 'An FPGA operation is active. Closing now may require reprogramming before the next upload. Close anyway?'):
            return
        self.worker.stopping.set()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quartus-root', type=Path)
    parser.add_argument('--image', type=Path)
    parser.add_argument('--smoke-test', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    root = tk.Tk()
    app = App(root, args.quartus_root, args.image)
    if args.smoke_test:
        root.after(800, app.close)
    root.mainloop()


if __name__ == '__main__':
    main()

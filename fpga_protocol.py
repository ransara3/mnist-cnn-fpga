"""Version-3 GUI protocol; one thread owns a persistent JTAG connection."""
import binascii
import struct
import time
from pathlib import Path
from image_input import prepare_image
from jtag_client import JTAGClient
from quartus_runtime import configure_quartus

CLOCK_HZ = 50_000_000
SYNC = b'\xa5\x5a'
MODES = {1: 'cpu', 2: 'accel', 3: 'both'}


class ProtocolError(RuntimeError):
    pass


def encode_frame(kind, payload):
    body = kind.encode('ascii') + bytes([len(payload)]) + payload
    return SYNC + body + struct.pack('<H', binascii.crc_hqx(body, 0xffff))


def decode_frame(frame):
    if len(frame) < 6 or frame[:2] != SYNC or len(frame) != frame[3] + 6:
        raise ProtocolError('Invalid event frame length or header')
    body = frame[2:-2]
    if binascii.crc_hqx(body, 0xffff) != int.from_bytes(frame[-2:], 'little'):
        raise ProtocolError('Event CRC failed; reconnect and upload again')
    kind, payload = chr(frame[2]), frame[4:-2]
    if kind == 'S' and len(payload) == 10:
        generation, modes, trigger, run_id = struct.unpack('<IBBI', payload)
        if modes not in MODES or trigger not in (0, 1):
            raise ProtocolError('Invalid start event')
        return dict(event='start', generation=generation, modes=modes, run_id=run_id,
                    trigger='board button' if trigger else 'GUI')
    if kind == 'F' and len(payload) == 20:
        generation, run_id, mode, prediction, cycles, core, checksum = struct.unpack('<IIBBIIH', payload)
        if mode not in (1, 2) or prediction > 9 or not cycles:
            raise ProtocolError('Invalid inference result')
        if (mode == 1 and core) or (mode == 2 and not 0 < core < cycles):
            raise ProtocolError('Invalid accelerator timing')
        return dict(event='result', generation=generation, run_id=run_id,
                    mode=MODES[mode], prediction=prediction, cycles=cycles,
                    compute_ms=cycles / 50_000, accelerator_core_cycles=core,
                    accelerator_core_ms=core / 50_000, checksum=checksum)
    if kind == 'E' and len(payload) == 9:
        generation, run_id, modes = struct.unpack('<IIB', payload)
        if modes not in MODES:
            raise ProtocolError('Invalid completion event')
        return dict(event='complete', generation=generation, run_id=run_id, modes=modes)
    if kind == 'X' and len(payload) == 5:
        generation, code = struct.unpack('<IB', payload)
        return dict(event='error', generation=generation, code=code,
                    message={1: 'Upload an image before running', 2: 'Invalid execution mode'}.get(code, 'FPGA error'))
    raise ProtocolError(f'Unknown event type/length: {kind!r}/{len(payload)}')




class BoardClient:
    def __init__(self, link, on_event=lambda event: None, timeout=5.0, dll_handle=None):
        self.link = link
        self.client = JTAGClient(link)
        self.on_event = on_event
        self.timeout = timeout
        self.dll_handle = dll_handle
        self.generation = None
        self.checksum = None

    @classmethod
    def open(cls, on_event=lambda event: None, quartus_root=None):
        _, _, handle = configure_quartus(quartus_root)
        try:
            import intel_jtag_uart
            link = intel_jtag_uart.intel_jtag_uart()
            instance = cls(link, on_event, dll_handle=handle)
            deadline = time.monotonic() + .3
            while time.monotonic() < deadline:
                link.read()
                time.sleep(.01)
            instance.client.write_all(b'P')
            instance._expect(b'K')
            instance.client.write_all(b'V')
            instance._expect(b'V')
            version = instance.client.read_exact(1, timeout=3)[0]
            if version != 3:
                raise ProtocolError(f'Firmware version {version} is unsupported; program the GUI build')
            return instance
        except BaseException as error:
            if 'link' in locals():
                link.close()
            if handle is not None:
                handle.close()
            if isinstance(error, (SystemExit, TimeoutError)):
                raise ProtocolError('Cannot initialize GUI firmware. Program the new FPGA build and reconnect.') from error
            raise

    def _deliver(self, raw):
        event = decode_frame(raw)
        if event['event'] != 'error' and self.generation is not None and event['generation'] != self.generation:
            raise ProtocolError('Result belongs to a different image. Reconnect and upload again.')
        if event['event'] == 'result' and self.checksum is not None and event['checksum'] != self.checksum:
            raise ProtocolError('Result image checksum mismatch')
        self.on_event(event)

    def _read_frame_after_sync(self):
        if self.client.read_exact(1, timeout=self.timeout) != b'\x5a':
            raise ProtocolError('Invalid event sync')
        header = self.client.read_exact(2, timeout=self.timeout)
        if header[1] > 32:
            raise ProtocolError('Event payload exceeds supported size')
        raw = SYNC + header + self.client.read_exact(header[1]+2, timeout=self.timeout)
        self._deliver(raw)

    def _expect(self, token):
        while True:
            actual = self.client.read_exact(1, timeout=self.timeout)
            if actual == SYNC[:1]:
                self._read_frame_after_sync()
            elif actual == token:
                return
            else:
                raise ProtocolError(f'Expected {token!r}, received {actual!r}; reprogram after a partial upload')

    def upload(self, pixels, progress=lambda value: None):
        if len(pixels) != 784:
            raise ValueError('Upload requires exactly 784 grayscale bytes')
        begin = time.perf_counter()
        self.client.write_all(b'U')
        self._expect(b'R')
        for offset in range(0, 784, 32):
            self.client.write_all(pixels[offset:offset+32])
            self._expect(b'A')
            progress(min(offset+32, 784)/784)
        self._expect(b'U')
        checksum, generation = struct.unpack('<HI', self.client.read_exact(6, timeout=self.timeout))
        if checksum != sum(pixels) & 0xffff:
            raise ProtocolError('Uploaded image checksum does not match')
        self.checksum, self.generation = checksum, generation
        return dict(generation=generation, checksum=checksum,
                    upload_ms=(time.perf_counter()-begin)*1000, bytes=784)

    def run(self, mode):
        if self.generation is None:
            raise ProtocolError('Upload an image first')
        code = {'cpu': 1, 'accel': 2, 'both': 3}[mode]
        self.client.write_all(b'G' + bytes([code]))

    def poll(self):
        self.client.pending.extend(self.link.read())
        pending = self.client.pending
        while len(pending) >= 4:
            if pending[:2] != SYNC or pending[3] > 32:
                raise ProtocolError('Unexpected data on JTAG. Close other clients and reprogram.')
            length = pending[3]+6
            if len(pending) < length:
                break
            raw = bytes(pending[:length])
            del pending[:length]
            self._deliver(raw)

    def close(self):
        try:
            self.link.close()
        finally:
            if self.dll_handle is not None:
                self.dll_handle.close()
                self.dll_handle = None

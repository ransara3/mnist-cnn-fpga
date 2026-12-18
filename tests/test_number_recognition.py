import unittest
from PIL import Image, ImageDraw, ImageOps
from number_input import prepare_number
from number_recognition import recognize_number
from fpga_protocol import ProtocolError


class FakeBoard:
    def __init__(self, interrupt=False, missing=False):
        self.on_event = lambda event: None
        self.index = -1
        self.interrupt, self.missing = interrupt, missing

    def upload(self, pixels):
        assert len(pixels) == 784
        self.index += 1
        return dict(generation=self.index, checksum=sum(pixels) & 65535)

    def run(self, mode):
        self.mode = mode

    def poll(self):
        self.on_event(dict(event='start', run_id=self.index,
                           trigger='board button' if self.interrupt else 'GUI'))
        for mode in (['cpu', 'accel'] if self.mode == 'both' else [self.mode]):
            if self.missing:
                continue
            self.on_event(dict(event='result', run_id=self.index, mode=mode,
                               prediction=[0, 0, 7][self.index], compute_ms=1))
        self.on_event(dict(event='complete', run_id=self.index))


class NumberTests(unittest.TestCase):
    def fixture(self):
        photo = Image.new('RGB', (280, 130), 'white')
        draw = ImageDraw.Draw(photo)
        draw.ellipse((25, 25, 65, 105), outline='black', width=7)
        draw.line((110, 25, 110, 105), fill='black', width=7)
        draw.line((160, 25, 205, 25, 180, 105), fill='black', width=7)
        return photo

    def test_segment_order_and_normalization(self):
        _, boxes, digits = prepare_number(self.fixture())
        self.assertEqual(len(digits), 3)
        self.assertEqual(boxes, sorted(boxes))
        for digit in digits:
            self.assertEqual(digit.size, (28, 28))
            self.assertEqual(digit.getpixel((0, 0)), 0)
            self.assertGreater(digit.getextrema()[1], 200)

    def test_light_ink(self):
        _, boxes, _ = prepare_number(ImageOps.invert(self.fixture()))
        self.assertEqual(len(boxes), 3)

    def test_blank_rejected(self):
        with self.assertRaisesRegex(ValueError, 'No ink'):
            prepare_number(Image.new('RGB', (200, 100), 'white'))

    def test_sequence_preserves_zero_and_totals(self):
        client = FakeBoard()
        callback = client.on_event
        report = recognize_number(client, [Image.new('L', (28, 28))]*3, 'both')
        self.assertEqual(report['numbers'], dict(cpu='007', accel='007'))
        self.assertEqual(report['compute_ms'], dict(cpu=3, accel=3))
        self.assertIs(client.on_event, callback)

    def test_interference_and_missing_results_rejected(self):
        for client in (FakeBoard(interrupt=True), FakeBoard(missing=True)):
            callback = client.on_event
            with self.assertRaises(ProtocolError):
                recognize_number(client, [Image.new('L', (28, 28))])
            self.assertIs(client.on_event, callback)


if __name__ == '__main__':
    unittest.main()

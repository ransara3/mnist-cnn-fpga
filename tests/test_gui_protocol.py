import binascii
from pathlib import Path
import struct
import tempfile
import unittest
from PIL import Image, ImageDraw
from fpga_protocol import BoardClient, ProtocolError, decode_frame, encode_frame, prepare_image


class FakeLink:
    def __init__(self):
        self.data = bytearray()
        self.receiving = False
        self.pixels = bytearray()

    def read(self):
        # Force fragmented event/header/ack reads.
        value = bytes(self.data[:3])
        del self.data[:3]
        return value

    def write(self, value):
        if self.receiving:
            self.pixels.extend(value)
            self.data.extend(b'A')
            if len(self.pixels) == 784:
                self.receiving = False
                self.data.extend(b'U'+struct.pack('<HI', sum(self.pixels)&0xffff, 42))
        elif value == b'U':
            self.receiving = True
            self.pixels.clear()
            self.data.extend(b'R')
        return len(value)

    def close(self):
        pass


class GuiProtocolTests(unittest.TestCase):
    def test_known_crc_vector(self):
        self.assertEqual(binascii.crc_hqx(b'123456789', 0xffff), 0x29b1)

    def test_result_and_corruption(self):
        frame = encode_frame('F', struct.pack('<IIBBIIH', 1, 2, 2, 7, 155061, 126760, 123))
        result = decode_frame(frame)
        self.assertEqual(result['prediction'], 7)
        self.assertAlmostEqual(result['compute_ms'], 3.10122)
        damaged = bytearray(frame); damaged[8] ^= 1
        with self.assertRaisesRegex(ProtocolError, 'CRC'):
            decode_frame(damaged)

    def test_fragmented_upload_and_async_event(self):
        link = FakeLink(); events = []
        client = BoardClient(link, events.append, timeout=.2)
        pixels = bytes(range(256))*3+bytes(range(16))
        info = client.upload(pixels)
        self.assertEqual(info['generation'], 42)
        self.assertEqual(link.pixels, pixels)
        self.assertEqual(events, [])
        link.data.extend(encode_frame('S', struct.pack('<IBBI', 42, 3, 1, 9)))
        link.data.extend(encode_frame('F', struct.pack('<IIBBIIH', 42, 9, 1, 7, 5600000, 0, info['checksum'])))
        while link.data: client.poll()
        self.assertEqual([e['event'] for e in events], ['start', 'result'])
        self.assertEqual(events[0]['trigger'], 'board button')

    def test_reject_stale_image_and_checksum(self):
        client = BoardClient(FakeLink()); client.generation = 1; client.checksum = 10
        with self.assertRaisesRegex(ProtocolError, 'different image'):
            client._deliver(encode_frame('E', struct.pack('<IIB', 2, 1, 1)))
        with self.assertRaisesRegex(ProtocolError, 'checksum'):
            client._deliver(encode_frame('F', struct.pack('<IIBBIIH', 1, 1, 1, 7, 123, 0, 11)))

    def test_image_preparation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'digit.png'
            image = Image.new('L', (100, 70), 255)
            ImageDraw.Draw(image).rectangle((60, 10, 65, 50), fill=0)
            image.save(path)
            prepared = prepare_image(path, 'auto', True)
            self.assertEqual(prepared.size, (28, 28))
            self.assertEqual(prepared.getpixel((0, 0)), 0)
            bounds = prepared.point(lambda p: 255 if p>45 else 0).getbbox()
            self.assertEqual(bounds[3]-bounds[1], 20)
            self.assertLessEqual(abs((bounds[0]+bounds[2])/2-14), 1)

    def test_light_mnist_pixels_are_preserved(self):
        path = Path(__file__).resolve().parents[1]/'vectors/digit_7/image.png'
        with Image.open(path) as original:
            self.assertEqual(prepare_image(path, 'auto', False).tobytes(), original.convert('L').tobytes())

    def test_preserves_every_supplied_vector(self):
        directory=Path(__file__).resolve().parents[1]/'vectors'
        for digit in range(10):
            path=directory/f'digit_{digit}'/'image.png'
            with Image.open(path) as original:
                self.assertEqual(prepare_image(path).tobytes(),original.convert('L').tobytes())

    def test_manual_crop_and_photograph_cleanup(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'paper.png'
            photo=Image.new('RGB',(300,300),(215,215,205))
            draw=ImageDraw.Draw(photo)
            for y in range(20,300,25): draw.line((0,y,299,y),fill=(150,190,205),width=1)
            draw.line((140,95,145,205),fill=(25,20,70),width=5)
            draw.ellipse((25,30,60,70),fill=(30,20,70))
            photo.save(path)
            image,info=prepare_image(path,crop_box=(110,80,175,225),return_details=True)
            self.assertTrue(info['enhance'])
            self.assertEqual(info['crop_box'],[110,80,175,225])
            self.assertEqual(image.getpixel((0,0)),0)
            bounds=image.point(lambda p:255 if p>80 else 0).getbbox()
            self.assertLess(bounds[2]-bounds[0],10)
            self.assertGreater(bounds[3]-bounds[1],15)
            self.assertGreater(image.getextrema()[1],200)

    def test_empty_photo_requests_a_clearer_crop(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'blank.png'
            Image.new('RGB',(100,100),'white').save(path)
            with self.assertRaisesRegex(ValueError,'No clear digit'):
                prepare_image(path)

    def test_slant_correction_straightens_a_diagonal_stroke(self):
        def shear(image):
            data=image.tobytes();mass=sum(data)
            cx=sum((i%28)*p for i,p in enumerate(data))/mass
            cy=sum((i//28)*p for i,p in enumerate(data))/mass
            return sum(((i%28)-cx)*((i//28)-cy)*p for i,p in enumerate(data))/sum(((i//28)-cy)**2*p for i,p in enumerate(data))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'slant.png'
            image=Image.new('RGB',(200,240),'white')
            ImageDraw.Draw(image).line((70,45,130,195),fill=(20,15,50),width=10)
            image.save(path)
            before=prepare_image(path,deskew=False)
            after=prepare_image(path,deskew=True)
            self.assertGreater(abs(shear(before)),.2)
            self.assertLess(abs(shear(after)),.08)

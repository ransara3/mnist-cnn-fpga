"""Binary-safe JTAG UART transport, preserved from the working demo."""
import time

class JTAGClient:
    def __init__(self, link):
        self.link = link
        self.pending = bytearray()

    def write_all(self, data, timeout=5.0):
        offset = 0
        deadline = time.monotonic() + timeout

        while offset < len(data):
            if time.monotonic() > deadline:
                raise TimeoutError("JTAG write timed out")

            count = self.link.write(data[offset:])

            # The installed older wrapper returns None.
            # Each request is small and followed by a checked response.
            if count is None:
                return

            if count < 0 or count > len(data) - offset:
                raise RuntimeError(f"Invalid write result: {count}")

            offset += count

            if count == 0:
                time.sleep(0.005)

    def read_exact(self, count, timeout=5.0):
        deadline = time.monotonic() + timeout

        while len(self.pending) < count:
            if time.monotonic() > deadline:
                raise TimeoutError(
                    f"Waiting for {count} bytes; "
                    f"buffer contains {self.pending.hex(' ')}"
                )

            data = self.link.read()

            if data:
                self.pending.extend(data)
            else:
                time.sleep(0.002)

        result = bytes(self.pending[:count])
        del self.pending[:count]
        return result

    def expect(self, expected):
        received = self.read_exact(len(expected))

        if received != expected:
            raise RuntimeError(
                f"Expected {expected!r}, received {received!r}"
            )


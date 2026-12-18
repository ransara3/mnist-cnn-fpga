"""Run a sequence through the existing FPGA, preserving leading zeros."""
import time
from fpga_protocol import ProtocolError


def recognize_number(client, digits, mode='accel', progress=lambda *args: None,
                     timeout=15):
    if mode not in ('cpu', 'accel', 'both'):
        raise ValueError('Choose cpu, accel or both')
    expected = {'cpu', 'accel'} if mode == 'both' else {mode}
    previous_callback = client.on_event
    records = []
    try:
        for index, digit in enumerate(digits):
            events = []
            client.on_event = events.append
            info = client.upload(digit.tobytes())
            events.clear()
            client.run(mode)
            deadline = time.monotonic()+timeout
            run_id, results, complete = None, {}, False
            while not complete:
                client.poll()
                while events:
                    event = events.pop(0)
                    if event['event'] == 'error':
                        raise ProtocolError(event['message'])
                    if event['event'] == 'start':
                        if event['trigger'] != 'GUI' or run_id is not None:
                            raise ProtocolError('Board button interrupted number recognition. Retry without pressing keys.')
                        run_id = event['run_id']
                    elif event['event'] in ('result', 'complete'):
                        if run_id is None or event['run_id'] != run_id:
                            raise ProtocolError('Unexpected FPGA run during number recognition')
                        if event['event'] == 'result':
                            results[event['mode']] = event
                        else:
                            complete = True
                if time.monotonic() > deadline:
                    raise TimeoutError('FPGA did not complete this digit within the timeout')
                if not complete:
                    time.sleep(.01)
            if set(results) != expected:
                raise ProtocolError('Missing or unexpected digit results')
            records.append(dict(index=index, upload=info, results=results))
            progress(index+1, len(digits), records[-1])
    finally:
        client.on_event = previous_callback
    return dict(numbers={m: ''.join(str(r['results'][m]['prediction']) for r in records)
                         for m in sorted(expected)}, digits=records,
                compute_ms={m: sum(r['results'][m]['compute_ms'] for r in records)
                            for m in sorted(expected)})

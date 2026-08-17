import sounddevice as sd

devices = sd.query_devices()
hostapis = sd.query_hostapis()

print("=== ALL INPUT DEVICES ===")
for i, d in enumerate(devices):
    if d['max_input_channels'] > 0:
        api = hostapis[d['hostapi']]['name']
        print(f"  [{i}] {d['name']}")
        print(f"       Channels: {d['max_input_channels']}, API: {api}")

print("\n=== ALL OUTPUT DEVICES ===")
for i, d in enumerate(devices):
    if d['max_output_channels'] > 0:
        api = hostapis[d['hostapi']]['name']
        print(f"  [{i}] {d['name']}")
        print(f"       Channels: {d['max_output_channels']}, API: {api}")

try:
    print(f"\nDefault input: {sd.default.device.input}")
    print(f"Default output: {sd.default.device.output}")
except AttributeError:
    try:
        print(f"\nDefault input: {sd.default.device[0]}")
        print(f"Default output: {sd.default.device[1]}")
    except Exception as e:
        print(f"\nDefault device: {sd.default.device} ({e})")

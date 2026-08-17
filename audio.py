import threading
import time
import traceback
import numpy as np
import sounddevice as sd
from config import SAMPLE_RATE, CHANNELS


def _resample(audio, orig_sr, target_sr):
    if orig_sr == target_sr or len(audio) < 2:
        return audio
    duration = len(audio) / orig_sr
    new_len = max(1, int(duration * target_sr))
    old_idx = np.arange(len(audio))
    new_idx = np.linspace(0, len(audio) - 1, new_len)
    return np.interp(new_idx, old_idx, audio.flatten()).reshape(-1, 1)


class AudioCapture:
    def __init__(self):
        self.audio_buffer = []
        self.buffer_lock = threading.Lock()
        self.is_recording = False
        self._is_recording_lock = threading.Lock()
        self.device = None
        self.last_transcribe_pos = 0
        self._stream = None
        self._capture_gen = 0
        self._capture_lock = threading.Lock()
        self._capture_sr = SAMPLE_RATE

    def list_devices(self):
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        result = []
        for i, dev in enumerate(devices):
            hostapi_name = hostapis[dev['hostapi']]['name']
            if dev['max_input_channels'] > 0:
                result.append({
                    'index': i,
                    'name': f"{dev['name']} ({hostapi_name})",
                    'channels': dev['max_input_channels'],
                    'is_wasapi': 'wasapi' in hostapi_name.lower(),
                    'default_samplerate': dev['default_samplerate']
                })
        return result

    def set_device(self, device_index):
        self.device = device_index

    def start_capture(self):
        with self._capture_lock:
            self._capture_gen += 1
            gen = self._capture_gen
        with self._is_recording_lock:
            self.is_recording = True
        with self.buffer_lock:
            self.audio_buffer = []
            self.last_transcribe_pos = 0
        self._stream_thread = threading.Thread(target=self._capture_loop, args=(gen,), daemon=True)
        self._stream_thread.start()

    def stop_capture(self):
        with self._capture_lock:
            self._capture_gen += 1
        with self._is_recording_lock:
            self.is_recording = False

    def _is_recording_check(self):
        with self._is_recording_lock:
            return self.is_recording

    def _capture_loop(self, gen):
        local_stream = None
        try:
            with self._capture_lock:
                if gen != self._capture_gen:
                    return
            dev_info = sd.query_devices(self.device)
            device_channels = min(dev_info['max_input_channels'], 2)
            device_sr = int(dev_info['default_samplerate'])

            hostapis = sd.query_hostapis()
            hostapi_name = hostapis[dev_info['hostapi']]['name'].lower()
            is_wasapi = 'wasapi' in hostapi_name
            extra_settings = sd.WasapiSettings(exclusive=False) if is_wasapi else None
            print(f"Host API: {hostapi_name}, extra_settings: {extra_settings}")

            if is_wasapi and extra_settings:
                capture_sr = device_sr
            else:
                capture_sr = SAMPLE_RATE

            self._capture_sr = capture_sr
            block_size = int(capture_sr * 0.2)
            read_size = int(capture_sr * 0.2)
            print(f"Starting capture on device: {self.device} ({dev_info['name']}) "
                  f"channels={device_channels} sr={capture_sr}")

            stream_kwargs = dict(
                samplerate=capture_sr,
                channels=device_channels,
                device=self.device,
                dtype='float32',
                blocksize=block_size,
            )
            if extra_settings is not None:
                stream_kwargs['extra_settings'] = extra_settings
            local_stream = sd.InputStream(**stream_kwargs)
            self._stream = local_stream
            local_stream.start()
            print("Audio stream started successfully")

            while self._is_recording_check():
                with self._capture_lock:
                    if gen != self._capture_gen:
                        break
                data, overflowed = local_stream.read(read_size)
                if device_channels > 1:
                    data = np.mean(data, axis=1, keepdims=True)
                with self.buffer_lock:
                    self.audio_buffer.append(data.copy())

        except Exception as e:
            with self._capture_lock:
                if gen == self._capture_gen:
                    tb = traceback.format_exc()
                    print(f"Audio capture error: {e}\n{tb}")
                    with self._is_recording_lock:
                        self.is_recording = False
        finally:
            with self._capture_lock:
                if gen == self._capture_gen:
                    with self._is_recording_lock:
                        self.is_recording = False
            if local_stream:
                try:
                    local_stream.close()
                except Exception:
                    pass
                if self._stream is local_stream:
                    self._stream = None

    def get_new_audio(self, clear_old=True):
        with self.buffer_lock:
            if not self.audio_buffer:
                return np.array([])

            chunks = self.audio_buffer[self.last_transcribe_pos:]
            if not chunks:
                return np.array([])

            audio = np.concatenate(chunks, axis=0)
            if self._capture_sr != SAMPLE_RATE:
                audio = _resample(audio, self._capture_sr, SAMPLE_RATE)
            if clear_old:
                self.audio_buffer = []
                self.last_transcribe_pos = 0
            else:
                self.last_transcribe_pos = len(self.audio_buffer)
            return audio

    def get_volume(self):
        with self.buffer_lock:
            if not self.audio_buffer:
                return 0.0
            last = self.audio_buffer[-1]
            return float(np.abs(last).mean())

    def find_loopback_device(self):
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()

        print("Looking for loopback/Stereo Mix devices...")

        for i, dev in enumerate(devices):
            if dev['max_input_channels'] > 0:
                name_lower = dev['name'].lower()
                if 'stereo mix' in name_lower:
                    print(f"Found Stereo Mix: [{i}] {dev['name']} ({hostapis[dev['hostapi']]['name']})")
                    return i

        for i, dev in enumerate(devices):
            if dev['max_input_channels'] > 0:
                name_lower = dev['name'].lower()
                if 'loopback' in name_lower or 'what u hear' in name_lower:
                    print(f"Found loopback: [{i}] {dev['name']} ({hostapis[dev['hostapi']]['name']})")
                    return i

        wasapi_idx = None
        for i, ha in enumerate(hostapis):
            if 'wasapi' in ha['name'].lower():
                wasapi_idx = i
                break

        if wasapi_idx is not None:
            default_output = None
            try:
                default_output = sd.default.device.output
            except AttributeError:
                try:
                    default_output = sd.default.device[1]
                except Exception:
                    default_output = None
            default_output_info = sd.query_devices(default_output)
            print(f"Default output: {default_output_info['name']}")

            for i, dev in enumerate(devices):
                if dev['hostapi'] == wasapi_idx and dev['max_input_channels'] > 0:
                    if default_output_info['name'].lower() in dev['name'].lower():
                        print(f"Found loopback by name match: {dev['name']}")
                        return i

        print("No loopback device found!")
        return None

    def clear_buffer(self):
        with self.buffer_lock:
            self.audio_buffer = []
            self.last_transcribe_pos = 0

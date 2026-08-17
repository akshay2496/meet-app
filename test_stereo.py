import sounddevice as sd
import numpy as np
import time

print("Testing Stereo Mix device [16]...")
print("Play some audio on your speakers (YouTube, music, etc.)")
print("Recording for 5 seconds...\n")

try:
    stream = sd.InputStream(
        device=16,
        samplerate=16000,
        channels=1,
        dtype='float32',
        blocksize=1600,
    )
    stream.start()
    
    for i in range(10):
        data, overflowed = stream.read(1600)
        vol = float(np.abs(data).mean())
        max_vol = float(np.abs(data).max())
        bars = int(vol * 200)
        bars = max(0, min(20, bars))
        filled = "#" * bars + "-" * (20 - bars)
        print(f"  [{filled}] vol={vol:.4f} max={max_vol:.4f}")
        time.sleep(0.5)
    
    stream.stop()
    stream.close()
    print("\nDone! If you saw bars moving, Stereo Mix works!")
    
except Exception as e:
    print(f"\nError: {e}")
    print("Stereo Mix might be disabled. Try enabling it:")
    print("  Right-click speaker -> Sound settings -> Recording devices")
    print("  Right-click Stereo Mix -> Enable")

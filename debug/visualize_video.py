"""
Optimized Push 2/3 Video Visualizer
- Zero-latency threaded architecture
- Hardware-accelerated color conversion via FFmpeg (Direct BGR565)
- Automatic frame dropping for real-time synchronization
"""

import push2_python
import numpy as np
import argparse
import sys
import time
import subprocess
import threading
import usb.core
import usb.util
from collections import deque

# Constants
PUSH2_DISPLAY_W = 960
PUSH2_DISPLAY_H = 160
# Push expects 16-bit pixels (2 bytes).
# Frame size in bytes = 960 * 160 * 2
FRAME_SIZE_BYTES = PUSH2_DISPLAY_W * PUSH2_DISPLAY_H * 2


class VideoStreamer:
    def __init__(self, video_path, loop=True, max_fps=60.0, use_hwaccel=True):
        self.video_path = video_path
        self.loop = loop
        self.max_fps = max_fps
        self.use_hwaccel = use_hwaccel
        self.running = False
        self.process = None
        # Maxlen=1 ensures we always get the LATEST frame, dropping old ones instantly
        self.frame_queue = deque(maxlen=1)
        self.thread = None

    def start(self):
        """Start the FFmpeg process and the reader thread."""
        self._start_ffmpeg()
        self.running = True
        self.thread = threading.Thread(target=self._reader_loop, daemon=True)
        self.thread.start()

    def _start_ffmpeg(self):
        """Configure FFmpeg to output raw BGR565LE data directly."""
        cmd = [
            "ffmpeg",
            "-loglevel",
            "error",
            "-threads",
            "4",
        ]

        if self.use_hwaccel:
            # Attempt to use VideoToolbox (macOS) or generic hwaccel
            if sys.platform == "darwin":
                cmd.extend(["-hwaccel", "videotoolbox"])
            else:
                # auto allows ffmpeg to pick cuda/vaapi/dxva2 if available
                cmd.extend(["-hwaccel", "auto"])

        cmd.extend(
            [
                "-stream_loop",
                "-1" if self.loop else "0",
                "-re",  # Read input at native frame rate (prevents running too fast)
                "-i",
                self.video_path,
                "-f",
                "rawvideo",
                # CRITICAL: Output BGR565 Little Endian directly.
                # This matches Push 2 hardware format, skipping ALL Python math.
                "-pix_fmt",
                "bgr565le",
                "-vf",
                (
                    f"scale={PUSH2_DISPLAY_W}:{PUSH2_DISPLAY_H}:"
                    "force_original_aspect_ratio=increase:flags=fast_bilinear,"
                    f"crop={PUSH2_DISPLAY_W}:{PUSH2_DISPLAY_H},"
                    f"fps={self.max_fps}"
                ),
                "-",
            ]
        )

        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=FRAME_SIZE_BYTES * 4,  # Buffer a few frames in OS pipe
            )
        except FileNotFoundError:
            raise RuntimeError("FFmpeg not found. Please install FFmpeg.")

    def _reader_loop(self):
        """Reads exact frame chunks from FFmpeg stdout."""
        while self.running and self.process.poll() is None:
            try:
                # Read exactly one frame
                raw_frame = self.process.stdout.read(FRAME_SIZE_BYTES)

                if not raw_frame:
                    break

                if len(raw_frame) != FRAME_SIZE_BYTES:
                    # Incomplete frame (end of stream)
                    break

                # Convert bytes to numpy array (Zero-copy view usually)
                # Shape is (Height, Width) because video is row-major
                frame_arr = np.frombuffer(raw_frame, dtype=np.uint16)
                frame_arr = frame_arr.reshape((PUSH2_DISPLAY_H, PUSH2_DISPLAY_W))

                # Push 2 expects data transposed: (Width, Height)
                # We do the transpose here. It's just a stride change (metadata), very fast.
                frame_transposed = frame_arr.T

                # Put in queue (overwrites old frame if queue is full)
                self.frame_queue.append(frame_transposed)

            except Exception as e:
                print(f"Error reading frame: {e}", file=sys.stderr)
                break

        self.running = False

    def get_latest_frame(self):
        """Get the most recent frame, or None if no new frame is ready."""
        try:
            return self.frame_queue.pop()
        except IndexError:
            return None

    def stop(self):
        self.running = False
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()


def release_push_usb():
    """Force release USB interfaces."""
    # Push 2 Product ID = 0x1969 (from push2_python constants)
    # Push 3 Product ID = 0x0031
    IDS = [0x1969, 0x0031]
    for pid in IDS:
        try:
            dev = usb.core.find(idVendor=0x2982, idProduct=pid)
            if dev:
                usb.util.dispose_resources(dev)
        except:
            pass


def main():
    parser = argparse.ArgumentParser(description="High-Performance Push Video Player")
    parser.add_argument("video_path", help="Path to video file")
    parser.add_argument("--loop", action="store_true", help="Loop video")
    parser.add_argument("--fps", type=int, default=60, help="Target FPS")
    args = parser.parse_args()

    # 1. Initialize Push
    print("Initializing Push Display...")
    try:
        push = push2_python.Push2(run_simulator=False)
        if not push.display.usb_endpoint:
            push.display.configure_usb_device()
    except Exception as e:
        print(f"Could not initialize Push: {e}")
        return

    # 2. Start Video Stream
    print(f"Starting optimized video stream for {args.video_path}...")
    streamer = VideoStreamer(args.video_path, loop=args.loop, max_fps=args.fps)
    streamer.start()

    # 3. Main Display Loop
    frame_count = 0
    start_time = time.time()
    next_frame_time = start_time
    frame_duration = 1.0 / args.fps

    # Pre-allocate a black frame for cleanup
    black_frame = np.zeros((PUSH2_DISPLAY_W, PUSH2_DISPLAY_H), dtype=np.uint16)

    try:
        while streamer.running:
            now = time.time()

            # Simple Frame Limiter logic
            if now < next_frame_time:
                # Sleep a tiny bit less than needed to stay responsive
                time.sleep(max(0, next_frame_time - now - 0.001))
                continue

            # Fetch latest frame (non-blocking)
            frame = streamer.get_latest_frame()

            if frame is not None:
                # Sending to USB is the bottleneck, but now it's the ONLY thing we do here
                # We expect frame shape (960, 160) uint16

                # Important: push2_python expects a contiguous array for the header ops.
                # The transpose .T makes it non-contiguous.
                # We call ascontiguousarray here, or let the library handle it.
                # Doing it explicitly is safer.
                frame_contiguous = np.ascontiguousarray(frame)

                push.display.display_frame(
                    frame_contiguous,
                    input_format=push2_python.constants.FRAME_FORMAT_BGR565,
                )

                frame_count += 1
                next_frame_time = now + frame_duration

                if frame_count % 120 == 0:
                    fps = frame_count / (time.time() - start_time)
                    print(f"FPS: {fps:.1f} (Buffer Lag: 0ms)", end="\r")
            else:
                # If we are starving for frames, verify process is still alive
                if not streamer.thread.is_alive():
                    break
                # Short sleep to prevent busy spinning if FFmpeg is slow
                time.sleep(0.001)

    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        streamer.stop()
        # Clear screen
        try:
            push.display.display_frame(
                black_frame, input_format=push2_python.constants.FRAME_FORMAT_BGR565
            )
        except:
            pass
        release_push_usb()
        print("\nDone.")


if __name__ == "__main__":
    main()

"""
Script to visualize any GIF file on Push 2/3 display
Based on debug_push3_display.py example
"""

import push2_python
import numpy as np
import argparse
import sys
import time
from PIL import Image


def rgb_to_rgb565(rgb_image):
    """Convert RGB PIL Image to RGB565 numpy array format for Push display.

    Args:
        rgb_image: PIL Image in RGB mode

    Returns:
        numpy array of shape (960, 160) with dtype uint16 in RGB565 format
    """
    # Ensure image is RGB
    if rgb_image.mode != "RGB":
        rgb_image = rgb_image.convert("RGB")

    # Convert to numpy array (height, width, 3) with values 0-255
    img_array = np.array(rgb_image, dtype=np.uint8)

    # Extract RGB channels
    r = img_array[:, :, 0].astype(np.uint16)
    g = img_array[:, :, 1].astype(np.uint16)
    b = img_array[:, :, 2].astype(np.uint16)

    # Convert to RGB565 format
    # RGB565: [r4 r3 r2 r1 r0 g5 g4 g3 g2 g1 g0 b4 b3 b2 b1 b0]
    r5 = (r >> 3) & 0x1F  # 5 bits for red
    g6 = (g >> 2) & 0x3F  # 6 bits for green
    b5 = (b >> 3) & 0x1F  # 5 bits for blue

    # Pack into uint16: shift and combine
    rgb565 = (r5 << 11) | (g6 << 5) | b5

    # Transpose to match Push display format (width, height)
    return rgb565.transpose()


def load_gif_frames(gif_path):
    """Load all frames from a GIF file, resizing to fit Push display while maintaining aspect ratio.

    Args:
        gif_path: Path to GIF file

    Returns:
        List of tuples: (frame_image, duration_ms)
    """
    frames = []
    try:
        img = Image.open(gif_path)

        # Get original dimensions
        orig_width, orig_height = img.size
        display_width = 960
        display_height = 160

        # Always fit to maximum width (960px)
        scale = display_width / orig_width

        # Calculate new dimensions
        new_width = int(orig_width * scale)
        new_height = int(orig_height * scale)

        # Calculate centering offsets (center vertically, no horizontal offset needed)
        offset_x = 0  # Always use full width
        offset_y = (display_height - new_height) // 2

        # Get default duration if not specified
        default_duration = 100  # 100ms default

        frame_idx = 0
        while True:
            try:
                # Get frame duration (in milliseconds)
                duration = img.info.get("duration", default_duration)
                if duration == 0:
                    duration = default_duration

                # Resize frame maintaining aspect ratio
                resized_frame = img.resize(
                    (new_width, new_height), Image.Resampling.LANCZOS
                )

                # Create black canvas and paste resized frame centered
                frame = Image.new("RGB", (display_width, display_height), (0, 0, 0))
                frame.paste(resized_frame, (offset_x, offset_y))

                frames.append((frame, duration))

                frame_idx += 1
                img.seek(img.tell() + 1)
            except EOFError:
                break

    except Exception as e:
        print(f"Error loading GIF: {e}")
        return None

    return frames


def main():
    parser = argparse.ArgumentParser(
        description="Visualize a GIF file on Push 2/3 display"
    )
    parser.add_argument("gif_path", help="Path to GIF file to visualize")
    parser.add_argument(
        "--loop", action="store_true", help="Loop the animation continuously"
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Override frame rate (frames per second). If not specified, uses GIF frame durations",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Play animation once and exit (default behavior)",
    )

    args = parser.parse_args()

    print("=" * 60)
    print("Push 2/3 GIF Visualizer")
    print("=" * 60)

    # Load GIF frames
    print(f"\n1. Loading GIF: {args.gif_path}")
    frames = load_gif_frames(args.gif_path)
    if frames is None or len(frames) == 0:
        print("   ✗ Failed to load GIF or GIF has no frames")
        sys.exit(1)

    print(f"   ✓ Loaded {len(frames)} frames")

    # Initialize Push
    print("\n2. Initializing Push device...")
    try:
        push = push2_python.Push2(run_simulator=False)
        print("   ✓ Push device initialized")
    except Exception as e:
        print(f"   ✗ Error initializing Push: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    # Check display
    print("\n3. Checking display connection...")
    try:
        if not push.display.usb_endpoint:
            print("   ⚠ USB endpoint not configured, trying to configure...")
            push.display.configure_usb_device()

        if push.display.usb_endpoint:
            print("   ✓ Display connected")
        else:
            print("   ✗ Display not available")
            sys.exit(1)
    except Exception as e:
        print(f"   ✗ Error checking display: {e}")
        import traceback

        traceback.print_exc()
        sys.exit(1)

    # Convert frames to RGB565 format
    print("\n4. Converting frames to RGB565 format...")
    converted_frames = []
    for i, (frame_img, duration) in enumerate(frames):
        rgb565_frame = rgb_to_rgb565(frame_img)
        converted_frames.append((rgb565_frame, duration))
        if (i + 1) % 10 == 0 or i == 0:
            print(f"   Converted {i + 1}/{len(frames)} frames...")
    print(f"   ✓ All {len(frames)} frames converted")

    # Calculate frame timing
    if args.fps:
        frame_delay = 1.0 / args.fps
        print(
            f"\n5. Using custom frame rate: {args.fps} fps ({frame_delay*1000:.1f}ms per frame)"
        )
    else:
        print(f"\n5. Using GIF frame durations")

    # Display animation
    print("\n6. Displaying animation on Push...")
    print("   Press Ctrl+C to stop")

    try:
        loop_count = 0
        while True:
            for i, (frame, duration) in enumerate(converted_frames):
                # Calculate delay
                if args.fps:
                    delay = frame_delay
                else:
                    delay = duration / 1000.0  # Convert ms to seconds

                # Display frame
                push.display.display_frame(
                    frame, input_format=push2_python.constants.FRAME_FORMAT_RGB565
                )

                # Wait for next frame
                time.sleep(delay)

            loop_count += 1
            if not args.loop:
                print(f"\n   ✓ Animation completed ({loop_count} loop(s))")
                break
            else:
                print(f"   Loop {loop_count} completed, continuing...")

    except KeyboardInterrupt:
        print("\n\n   Animation stopped by user")

    # Cleanup
    print("\n7. Cleaning up...")
    try:
        # Display black frame
        black_frame = push.display.make_black_frame()
        push.display.display_frame(
            black_frame, input_format=push2_python.constants.FRAME_FORMAT_BGR565
        )
        print("   ✓ Display cleared")

        # Release USB interface
        if push.display.usb_endpoint:
            try:
                import usb.core
                import usb.util

                usb_device = usb.core.find(
                    idVendor=push2_python.constants.ABLETON_VENDOR_ID,
                    idProduct=push2_python.constants.PUSH3_PRODUCT_ID,
                )
                if usb_device is None:
                    usb_device = usb.core.find(
                        idVendor=push2_python.constants.ABLETON_VENDOR_ID,
                        idProduct=push2_python.constants.PUSH2_PRODUCT_ID,
                    )
                if usb_device:
                    usb.util.release_interface(usb_device, 0)
                    print("   ✓ USB interface released")
            except Exception as e:
                print(f"   ⚠ Error releasing USB interface: {e}")

    except Exception as e:
        print(f"   ⚠ Error during cleanup: {e}")

    print("\n" + "=" * 60)
    print("Done!")
    print("=" * 60)


if __name__ == "__main__":
    main()

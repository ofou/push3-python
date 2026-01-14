"""
Debug script to diagnose Push 3 display issues

Note: The display uses RGB565 format (uint16 values), which is different from the
COLOR_TABLE format used for LED color palette (pads/buttons). COLOR_TABLE format is:
    COLOR_TABLE = (
        (index, decimal_rgb_value, white),
        ...
    )
where decimal_rgb_value is a single decimal number representing RGB.

This script correctly uses RGB565 format for display testing.
"""

import push2_python
import numpy as np
import usb.core
import usb.util
import logging
import time

# Enable detailed logging
logging.basicConfig(level=logging.DEBUG, format='%(levelname)s: %(message)s')


def decimal_rgb_to_rgb565(decimal_rgb):
    """
    Convert a decimal RGB value (as used in COLOR_TABLE) to RGB565 format.

    COLOR_TABLE uses a single decimal number where:
    - Bits 0-7: Blue (0-255)
    - Bits 8-15: Green (0-255)
    - Bits 16-23: Red (0-255)

    RGB565 format uses 16 bits:
    - Bits 0-4: Blue (0-31, 5 bits)
    - Bits 5-10: Green (0-63, 6 bits)
    - Bits 11-15: Red (0-31, 5 bits)
    """
    # Extract RGB components from decimal value
    r = (decimal_rgb >> 16) & 0xFF
    g = (decimal_rgb >> 8) & 0xFF
    b = decimal_rgb & 0xFF

    # Convert to RGB565 (5-6-5 bits)
    r565 = (r >> 3) & 0x1F  # 5 bits for red
    g565 = (g >> 2) & 0x3F  # 6 bits for green
    b565 = (b >> 3) & 0x1F  # 5 bits for blue

    # Pack into RGB565 format: [r4 r3 r2 r1 r0 g5 g4 g3 g2 g1 g0 b4 b3 b2 b1 b0]
    rgb565 = (r565 << 11) | (g565 << 5) | b565
    return rgb565


def create_frame_from_color_table(color_table, width, height):
    """
    Create a display frame from a COLOR_TABLE format.
    Each color from the table will be displayed as a block on the screen.

    Args:
        color_table: List of tuples (index, decimal_rgb_value, white)
        width: Display width in pixels
        height: Display height in pixels
    """
    frame = np.zeros((width, height), dtype=np.uint16)

    if not color_table:
        return frame

    # Calculate block size for each color
    colors_per_row = int(np.ceil(np.sqrt(len(color_table))))
    block_width = width // colors_per_row
    block_height = height // colors_per_row

    for idx, (color_idx, decimal_rgb, white) in enumerate(color_table):
        rgb565 = decimal_rgb_to_rgb565(decimal_rgb)

        # Calculate position for this color block
        row = idx // colors_per_row
        col = idx % colors_per_row
        x_start = col * block_width
        x_end = min((col + 1) * block_width, width)
        y_start = row * block_height
        y_end = min((row + 1) * block_height, height)

        # Fill the block with this color
        frame[x_start:x_end, y_start:y_end] = rgb565

    return frame


print("=" * 60)
print("Push 3 Display Debugging")
print("=" * 60)

# Check USB device detection
print("\n1. Checking USB device detection...")
try:
    device = usb.core.find(idVendor=0x2982, idProduct=0x1969)
    if device:
        print(f"   ✓ Push 3 found: VID=0x2982, PID=0x1969")
        print(f"   Device: {device}")
    else:
        print("   ✗ Push 3 not found, trying Push 2...")
        device = usb.core.find(idVendor=0x2982, idProduct=0x1967)
        if device:
            print(f"   ✓ Push 2 found: VID=0x2982, PID=0x1967")
        else:
            print("   ✗ No Push device found!")
            exit(1)
except Exception as e:
    print(f"   ✗ Error: {e}")
    exit(1)

# Try to initialize Push
print("\n2. Initializing Push2 object...")
try:
    push = push2_python.Push2(run_simulator=False)
    print("   ✓ Push2 object created")
except Exception as e:
    print(f"   ✗ Error creating Push2: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

# Check display endpoint
print("\n3. Checking display USB endpoint...")
try:
    if push.display.usb_endpoint:
        print(f"   ✓ USB endpoint configured: {push.display.usb_endpoint}")
        print(f"   Endpoint address: 0x{push.display.usb_endpoint.bEndpointAddress:02X}")
    else:
        print("   ⚠ USB endpoint not configured, trying to configure...")
        push.display.configure_usb_device()
        if push.display.usb_endpoint:
            print(f"   ✓ USB endpoint now configured: {push.display.usb_endpoint}")
        else:
            print("   ✗ Failed to configure USB endpoint")
except Exception as e:
    print(f"   ✗ Error checking endpoint: {e}")
    import traceback
    traceback.print_exc()

# Test frame creation
print("\n4. Creating test frame with full color spectrum...")
try:
    width = push2_python.constants.DISPLAY_LINE_PIXELS
    height = push2_python.constants.DISPLAY_N_LINES
    total_pixels = width * height
    
    # Create a frame that sweeps through all possible RGB565 colors (0x0000 to 0xFFFF)
    frame = np.zeros((width, height), dtype=np.uint16)
    
    # Create a gradient that covers the full color spectrum
    # Map each pixel to a unique color value across the full 16-bit range
    for y in range(height):
        for x in range(width):
            # Calculate pixel index
            pixel_idx = y * width + x
            # Map to full color range (0x0000 to 0xFFFF)
            color_value = (pixel_idx * 65536) // total_pixels
            frame[x, y] = color_value
    
    print(f"   ✓ Frame created: shape={frame.shape}, dtype={frame.dtype}")
    print(f"   Frame min={frame.min()}, max={frame.max()}")
    print(f"   Color range: 0x{frame.min():04X} to 0x{frame.max():04X}")
except Exception as e:
    print(f"   ✗ Error creating frame: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

# Test frame preparation
print("\n5. Preparing frame for display...")
try:
    prepared = push.display.prepare_frame(frame.copy(), input_format=push2_python.constants.FRAME_FORMAT_RGB565)
    print(f"   ✓ Frame prepared: {len(prepared)} bytes")
    print(f"   First 32 bytes: {prepared[:32].hex()}")
except Exception as e:
    print(f"   ✗ Error preparing frame: {e}")
    import traceback
    traceback.print_exc()
    exit(1)

# Try sending frame
print("\n6. Attempting to send frame to display...")
try:
    if not push.display.usb_endpoint:
        print("   ⚠ No USB endpoint, trying to configure...")
        push.display.configure_usb_device()

    if push.display.usb_endpoint:
        print("   Sending frame header...")
        header = push2_python.constants.DISPLAY_FRAME_HEADER
        print(f"   Header: {[hex(b) for b in header]}")

        result = push.display.usb_endpoint.write(header, 1000)
        print(f"   ✓ Header sent: {result} bytes written")

        print("   Sending frame data...")
        result = push.display.usb_endpoint.write(prepared, 1000)
        print(f"   ✓ Frame data sent: {result} bytes written")

        print("\n   ✓ Frame sent successfully!")
        print("   Check your Push 3 display - you should see a full color spectrum sweep.")
    else:
        print("   ✗ Cannot send: USB endpoint not available")
except usb.core.USBError as e:
    print(f"   ✗ USB Error: {e}")
    print(f"   Error code: {e.errno}")
    import traceback
    traceback.print_exc()
except Exception as e:
    print(f"   ✗ Error sending frame: {e}")
    import traceback
    traceback.print_exc()

# Alternative: Try using display_frame method and update with full spectrum
print("\n7. Updating display with full spectrum using display_frame method (RGB565)...")
try:
    # Create an updated frame with a different spectrum pattern
    # This time create a more visible gradient pattern
    width = push2_python.constants.DISPLAY_LINE_PIXELS
    height = push2_python.constants.DISPLAY_N_LINES

    frame_updated = np.zeros((width, height), dtype=np.uint16)

    # Create a horizontal gradient that sweeps through all colors
    for x in range(width):
        # Map x position to full color range
        color_value = (x * 65536) // width
        frame_updated[x, :] = color_value

    push.display.display_frame(frame_updated, input_format=push2_python.constants.FRAME_FORMAT_RGB565)
    print("   ✓ display_frame() called successfully with horizontal spectrum gradient")

    # Wait a moment, then show vertical gradient
    time.sleep(1)

    # Create a vertical gradient pattern
    frame_vertical = np.zeros((width, height), dtype=np.uint16)
    for y in range(height):
        # Map y position to full color range
        color_value = (y * 65536) // height
        frame_vertical[:, y] = color_value

    push.display.display_frame(frame_vertical, input_format=push2_python.constants.FRAME_FORMAT_RGB565)
    print("   ✓ Updated with vertical spectrum gradient")

except Exception as e:
    print(f"   ✗ Error in display_frame(): {e}")
    import traceback
    traceback.print_exc()

# Test with full RGB format (float values 0.0-1.0)
print("\n8. Testing with full RGB format (FRAME_FORMAT_RGB)...")
try:
    width = push2_python.constants.DISPLAY_LINE_PIXELS
    height = push2_python.constants.DISPLAY_N_LINES

    # Create frame with full RGB format: shape (width, height, 3) with float values [0.0, 1.0]
    frame_rgb = np.zeros((width, height, 3), dtype=np.float32)

    # Create a test pattern with full RGB colors
    # Horizontal gradient: Red channel varies from 0 to 1
    # Vertical gradient: Green channel varies from 0 to 1
    # Blue channel: Fixed pattern
    for x in range(width):
        for y in range(height):
            # Red: horizontal gradient
            frame_rgb[x, y, 0] = x / width
            # Green: vertical gradient
            frame_rgb[x, y, 1] = y / height
            # Blue: diagonal pattern
            frame_rgb[x, y, 2] = ((x + y) % 256) / 255.0

    print(
        f"   ✓ Full RGB frame created: shape={frame_rgb.shape}, dtype={frame_rgb.dtype}"
    )
    print(
        f"   RGB range: R=[{frame_rgb[:,:,0].min():.3f}, {frame_rgb[:,:,0].max():.3f}], "
        f"G=[{frame_rgb[:,:,1].min():.3f}, {frame_rgb[:,:,1].max():.3f}], "
        f"B=[{frame_rgb[:,:,2].min():.3f}, {frame_rgb[:,:,2].max():.3f}]"
    )

    push.display.display_frame(
        frame_rgb, input_format=push2_python.constants.FRAME_FORMAT_RGB
    )
    print("   ✓ Full RGB frame displayed successfully")
    time.sleep(2)

    # Create another test: pure color blocks
    print("\n   Creating pure color test blocks...")
    frame_colors = np.zeros((width, height, 3), dtype=np.float32)

    # Divide screen into color blocks
    block_width = width // 4
    block_height = height // 4

    colors = [
        (1.0, 0.0, 0.0),  # Red
        (0.0, 1.0, 0.0),  # Green
        (0.0, 0.0, 1.0),  # Blue
        (1.0, 1.0, 0.0),  # Yellow
        (1.0, 0.0, 1.0),  # Magenta
        (0.0, 1.0, 1.0),  # Cyan
        (1.0, 1.0, 1.0),  # White
        (0.5, 0.5, 0.5),  # Gray
        (1.0, 0.5, 0.0),  # Orange
        (0.5, 0.0, 1.0),  # Purple
        (0.0, 0.5, 1.0),  # Light Blue
        (1.0, 0.75, 0.8),  # Pink
        (0.5, 1.0, 0.5),  # Light Green
        (1.0, 1.0, 0.5),  # Light Yellow
        (0.0, 0.0, 0.0),  # Black
        (0.25, 0.25, 0.25),  # Dark Gray
    ]

    for idx, (r, g, b) in enumerate(colors):
        row = idx // 4
        col = idx % 4
        x_start = col * block_width
        x_end = min((col + 1) * block_width, width)
        y_start = row * block_height
        y_end = min((row + 1) * block_height, height)

        frame_colors[x_start:x_end, y_start:y_end, 0] = r
        frame_colors[x_start:x_end, y_start:y_end, 1] = g
        frame_colors[x_start:x_end, y_start:y_end, 2] = b

    push.display.display_frame(
        frame_colors, input_format=push2_python.constants.FRAME_FORMAT_RGB
    )
    print("   ✓ Pure color blocks displayed")
    time.sleep(2)

except Exception as e:
    print(f"   ✗ Error testing full RGB format: {e}")
    import traceback

    traceback.print_exc()

# Optional: Test with COLOR_TABLE format (if you have one)
# Uncomment and provide your COLOR_TABLE to test display with Ableton color palette colors
print("\n9. Optional: Testing with COLOR_TABLE format...")
print("   (Skipping - uncomment and provide COLOR_TABLE to enable this test)")
print("   Format: COLOR_TABLE = ((index, decimal_rgb_value, white), ...)")

# Example COLOR_TABLE (uncomment to use):
COLOR_TABLE = (
    (0, 0x000000, 0),  # Black
    (1, 0xFF4500, 128),  # Orange-red (example)
    (3, 0xFFFF00, 200),  # Yellow (example)
    # Add more colors from Ableton's palette here...
)

# Uncomment below to test with COLOR_TABLE:
try:
    if "COLOR_TABLE" in locals() and COLOR_TABLE:
        width = push2_python.constants.DISPLAY_LINE_PIXELS
        height = push2_python.constants.DISPLAY_N_LINES
        frame_from_table = create_frame_from_color_table(COLOR_TABLE, width, height)
        push.display.display_frame(
            frame_from_table, input_format=push2_python.constants.FRAME_FORMAT_RGB565
        )
        print(f"   ✓ Displayed {len(COLOR_TABLE)} colors from COLOR_TABLE")
        time.sleep(2)
    else:
        print("   ⚠ No COLOR_TABLE provided, skipping this test")
except Exception as e:
    print(f"   ✗ Error testing COLOR_TABLE: {e}")
    import traceback

    traceback.print_exc()

# Cleanup: Release USB interface and close connections
print("\n10. Cleaning up connections...")
try:
    # Release USB interface if it was claimed
    if push.display.usb_endpoint:
        # Get the device from the endpoint
        usb_device = usb.core.find(idVendor=0x2982, idProduct=0x1969)
        if usb_device is None:
            usb_device = usb.core.find(idVendor=0x2982, idProduct=0x1967)
        
        if usb_device:
            try:
                usb.util.release_interface(usb_device, 0)
                print("   ✓ USB interface released")
            except Exception as e:
                print(f"   ⚠ Could not release USB interface: {e}")
    
    # Close MIDI ports if they exist
    if push.midi_in_port:
        try:
            push.midi_in_port.close()
            print("   ✓ MIDI IN port closed")
        except Exception as e:
            print(f"   ⚠ Could not close MIDI IN port: {e}")
    
    if push.midi_out_port:
        try:
            push.midi_out_port.close()
            print("   ✓ MIDI OUT port closed")
        except Exception as e:
            print(f"   ⚠ Could not close MIDI OUT port: {e}")
            
except Exception as e:
    print(f"   ⚠ Error during cleanup: {e}")

print("\n" + "=" * 60)
print("Debugging complete!")
print("=" * 60)

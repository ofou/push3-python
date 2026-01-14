"""
Debug script to diagnose Push 3 display issues
"""
import push2_python
import numpy as np
import usb.core
import usb.util
import logging
import time

# Enable detailed logging
logging.basicConfig(level=logging.DEBUG, format='%(levelname)s: %(message)s')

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
print("\n7. Updating display with full spectrum using display_frame method...")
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

# Cleanup: Release USB interface and close connections
print("\n8. Cleaning up connections...")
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

"""
Push 3 Pad/Button Press Monitor (Cleaned Up)
Debug script to display pad presses with MIDI details, velocity colors, and button/encoder events.
Supports Push 3 User/Live ports with automatic fallback and LED feedback testing.
"""

import push2_python
import mido
import colorsys
import time
import traceback
import argparse
import numpy as np
from typing import Dict, List, Set, Tuple, Optional

# Constants
PAD_NOTES = range(36, 100)
HEARTBEAT_INTERVAL = 10.0
TEST_DELAY = 1.0

# Display constants
PUSH2_DISPLAY_W = 960
PUSH2_DISPLAY_H = 160

print("=" * 60)
print("Push 3 Pad Press Monitor (Cleaned)")
print("=" * 60)


def rgb_to_bgr565(r, g, b):
    """Convert RGB values (0-255) to BGR565 uint16."""
    return ((b >> 3) << 11) | ((g >> 2) << 5) | (r >> 3)


def note_to_key_position(note: int) -> Tuple[bool, int, Optional[int]]:
    """
    Map MIDI note (36-99) to piano key position using standard chromatic layout.
    C2 (note 36) maps to white key index 0.
    Returns: (is_white_key, white_key_index, black_key_offset)
    - is_white_key: True if white key, False if black key
    - white_key_index: Index of white key (0-36 for 37 white keys, C2=0)
    - black_key_offset: For black keys, always 1 (positioned after white key), None for white keys
    """
    if note < 36 or note > 99:
        return None, None, None

    # Pitch classes: 0=C, 1=C#, 2=D, 3=D#, 4=E, 5=F, 6=F#, 7=G, 8=G#, 9=A, 10=A#, 11=B
    pitch_class = note % 12
    white_key_classes = {0, 2, 4, 5, 7, 9, 11}  # C, D, E, F, G, A, B
    is_white = pitch_class in white_key_classes

    if is_white:
        # Count white keys from C2 (note 36) to this note (inclusive)
        # C2 (36) is the first white key (index 0)
        white_count = 0
        for n in range(36, note + 1):
            if n % 12 in white_key_classes:
                white_count += 1
        white_key_index = white_count - 1  # 0-indexed (C2=0, D2=1, E2=2, etc.)
        return True, white_key_index, None
    else:
        # Black key: count white keys before this note
        # Black keys are positioned after the preceding white key
        white_count_before = 0
        for n in range(36, note):
            if n % 12 in white_key_classes:
                white_count_before += 1
        # The black key is positioned after white_key_index
        white_key_index = white_count_before - 1 if white_count_before > 0 else 0
        return False, white_key_index, 1


# Drum rack 4x4 quadrant mapping (per image specification)
# The 8x8 grid is divided into 4 quadrants (Q1-Q4), each is a 4x4 block
# Each quadrant maps to 16 sequential chromatic notes

# Q1 (Brown - bottom-left): C1 to D#2 (notes 36-51)
# Q2 (Green - bottom-right): G#3 to B4 (notes 68-83) - SWAPPED with Q3
# Q3 (Blue - top-left): E2 to G3 (notes 52-67) - SWAPPED with Q2
# Q4 (Purple - top-right): C5 to D#6 (notes 84-99)

# Quadrant layout on 8x8 grid:
#   Q3  Q4
#   Q1  Q2
# Where Q1 = rows 4-7, cols 0-3 (bottom-left)
#       Q2 = rows 4-7, cols 4-7 (bottom-right)
#       Q3 = rows 0-3, cols 0-3 (top-left)
#       Q4 = rows 0-3, cols 4-7 (top-right)

# Q1 mapping (rows 4-7, cols 0-3): notes 36-51
Q1_MAP = [
    [48, 49, 50, 51],  # Row 4 (top of Q1): C2, C#2, D2, D#2
    [44, 45, 46, 47],  # Row 5: G#1, A1, A#1, B1
    [40, 41, 42, 43],  # Row 6: E1, F1, F#1, G1
    [36, 37, 38, 39],  # Row 7 (bottom of Q1): C1, C#1, D1, D#1
]

# Q2 mapping (rows 4-7, cols 4-7): notes 52-67
Q2_MAP = [
    [64, 65, 66, 67],  # Row 4 (top of Q2): E3, F3, F#3, G3
    [60, 61, 62, 63],  # Row 5: C3, C#3, D3, D#3
    [56, 57, 58, 59],  # Row 6: G#2, A2, A#2, B2
    [52, 53, 54, 55],  # Row 7 (bottom of Q2): E2, F2, F#2, G2
]

# Q3 mapping (rows 0-3, cols 0-3): notes 68-83
Q3_MAP = [
    [80, 81, 82, 83],  # Row 0 (top of Q3): G#4, A4, A#4, B4
    [76, 77, 78, 79],  # Row 1: E4, F4, F#4, G4
    [72, 73, 74, 75],  # Row 2: C4, C#4, D4, D#4
    [68, 69, 70, 71],  # Row 3 (bottom of Q3): G#3, A3, A#3, B3
]

# Q4 mapping (rows 0-3, cols 4-7): notes 84-99
Q4_MAP = [
    [96, 97, 98, 99],  # Row 0 (top of Q4): C6, C#6, D6, D#6
    [92, 93, 94, 95],  # Row 1: G#5, A5, A#5, B5
    [88, 89, 90, 91],  # Row 2: E5, F5, F#5, G5
    [84, 85, 86, 87],  # Row 3 (bottom of Q4): C5, C#5, D5, D#5
]


def pad_ij_to_drumrack_note(pad_ij: Tuple[int, int]) -> Optional[int]:
    """
    Map pad coordinates (row, col) to drum rack MIDI note based on quadrant layout.

    The 8x8 grid is divided into 4 quadrants:
    - Q1 (bottom-left, rows 4-7, cols 0-3): notes 36-51
    - Q2 (bottom-right, rows 4-7, cols 4-7): notes 68-83 (swapped with Q3)
    - Q3 (top-left, rows 0-3, cols 0-3): notes 52-67 (swapped with Q2)
    - Q4 (top-right, rows 0-3, cols 4-7): notes 84-99

    pad_ij: (row, col) where row 0=top, row 7=bottom, col 0=left, col 7=right
    Returns MIDI note number (36-99) or None if invalid coordinates.
    """
    r, c = pad_ij
    # Validate coordinates (0-7 for both row and col)
    if not (0 <= r <= 7 and 0 <= c <= 7):
        return None

    # Determine quadrant and map accordingly
    if 4 <= r <= 7 and 0 <= c <= 3:
        # Q1: bottom-left (rows 4-7, cols 0-3) -> notes 36-51
        q_row = r - 4  # Map to Q1_MAP row index (0-3)
        return Q1_MAP[q_row][c]
    elif 4 <= r <= 7 and 4 <= c <= 7:
        # Q2: bottom-right (rows 4-7, cols 4-7) -> notes 68-83 (was Q3)
        q_row = r - 4  # Map to Q3_MAP row index (0-3)
        q_col = c - 4  # Map to Q3_MAP col index (0-3)
        return Q3_MAP[q_row][q_col]
    elif 0 <= r <= 3 and 0 <= c <= 3:
        # Q3: top-left (rows 0-3, cols 0-3) -> notes 52-67 (was Q2)
        # Row 3 (bottom of Q3) maps to Q2_MAP row 3 (notes 52-55)
        # Row 0 (top of Q3) maps to Q2_MAP row 0 (notes 64-67)
        q_row = r  # No inversion needed: row 3 -> map row 3, row 0 -> map row 0
        return Q2_MAP[q_row][c]
    elif 0 <= r <= 3 and 4 <= c <= 7:
        # Q4: top-right (rows 0-3, cols 4-7) -> notes 84-99
        # Row 3 (bottom of Q4) maps to Q4_MAP row 3 (notes 84-87)
        # Row 0 (top of Q4) maps to Q4_MAP row 0 (notes 96-99)
        q_row = r  # No inversion needed: row 3 -> map row 3, row 0 -> map row 0
        q_col = c - 4  # Map to Q4_MAP col index (0-3)
        return Q4_MAP[q_row][q_col]

    return None


def generate_piano_frame(pressed_notes: Set[int]) -> np.ndarray:
    """
    Generate a numpy array representing a piano keyboard in BGR565 format.
    Maps to Push 3 mini standard range: MIDI notes 36-99 (64 keys total).
    Highlights pressed keys in yellow/green.
    """
    WHITE = rgb_to_bgr565(255, 255, 255)
    BLACK = rgb_to_bgr565(0, 0, 0)
    GRAY = rgb_to_bgr565(100, 100, 100)
    BG = rgb_to_bgr565(30, 30, 30)
    PRESSED_WHITE = rgb_to_bgr565(255, 255, 0)  # Yellow for pressed white keys
    PRESSED_BLACK = rgb_to_bgr565(
        200, 255, 0
    )  # Bright yellow-green for pressed black keys

    frame = np.full((PUSH2_DISPLAY_W, PUSH2_DISPLAY_H), BG, dtype=np.uint16)

    # 37 white keys for MIDI 36-99 (C2 to D#7)
    num_white_keys = 37
    white_width = PUSH2_DISPLAY_W // num_white_keys
    total_white_width = num_white_keys * white_width
    padding = (PUSH2_DISPLAY_W - total_white_width) // 2

    black_width = max(8, white_width // 2)
    black_height = PUSH2_DISPLAY_H // 2

    # Draw white keys
    for i in range(num_white_keys):
        x_start = padding + i * white_width
        x_end = x_start + white_width

        # Check if this white key corresponds to any pressed note
        key_pressed = False
        for note in pressed_notes:
            is_white, white_idx, _ = note_to_key_position(note)
            if is_white and white_idx == i:
                key_pressed = True
                break

        color = PRESSED_WHITE if key_pressed else WHITE
        frame[x_start:x_end, :] = color

    # Draw black keys
    # Build a map of all notes to their positions for quick lookup
    note_position_map = {}
    for note in range(36, 100):
        is_white, white_idx, offset = note_to_key_position(note)
        note_position_map[note] = (is_white, white_idx, offset)

    # Build a map of which white keys have black keys after them
    # Key: white_key_index, Value: list of black key notes
    white_to_black = {}
    for note in range(36, 100):
        is_white, white_idx, offset = note_position_map[note]
        if not is_white:
            if white_idx not in white_to_black:
                white_to_black[white_idx] = []
            white_to_black[white_idx].append(note)

    # Draw black keys positioned after each white key that has one
    for white_idx, black_notes in white_to_black.items():
        # Black keys are positioned between white keys
        # For white_idx N, black key appears between white N and white N+1
        # If it's after the last white key (white_idx == num_white_keys - 1), position it after the last white key
        if white_idx < num_white_keys - 1:
            # Between two white keys: position at the junction
            x_junction = padding + (white_idx + 1) * white_width
            x_start = x_junction - (black_width // 2)
            x_end = x_start + black_width
        else:
            # After the last white key (for note 99): position after the last white key at far right
            x_last_white_end = padding + num_white_keys * white_width
            x_start = x_last_white_end - black_width // 2
            x_end = x_start + black_width

        if x_start >= 0 and x_end <= PUSH2_DISPLAY_W:
            # Check if any of these black keys are pressed
            key_pressed = any(note in pressed_notes for note in black_notes)
            color = PRESSED_BLACK if key_pressed else BLACK
            frame[x_start:x_end, 0:black_height] = color

    # Draw borders
    for i in range(num_white_keys + 1):
        x = padding + i * white_width
        if 0 <= x < PUSH2_DISPLAY_W:
            frame[x, :] = GRAY

    return frame


class PushMonitor:
    def __init__(self, layout_mode: str = "chromatic"):
        self.push = None
        self.use_user_port = True
        self.raw_midi_count = 0
        self.unknown_cc_messages: List[Dict] = []
        self.pressed_buttons: Set[str] = set()
        self.pressed_notes: Set[int] = set()  # Track pressed MIDI notes for display
        self.midi_out_port = None  # Track explicitly for cleanup
        self.display_available = False  # Track if display is available
        self.layout_mode = layout_mode  # "chromatic" or "drum"

    def initialize_push(self) -> bool:
        """Initialize Push2 object with User port fallback to Live port."""
        print("\n1. Initializing Push...")
        try:
            self.push = push2_python.Push2(run_simulator=False, use_user_midi_port=True)
            print("   ✓ User port")
            self.use_user_port = True
        except Exception as e:
            error_msg = str(e)
            print(f"   ⚠ User port failed: {error_msg}")
            # Check for specific MIDI initialization errors
            if (
                "MidiInCore" in error_msg
                or "MIDI client" in error_msg
                or "-304" in error_msg
            ):
                print("   💡 This is usually a macOS MIDI system permission issue.")
                print(
                    "      Try: System Settings > Privacy & Security > Microphone/MIDI"
                )
            try:
                self.push = push2_python.Push2(
                    run_simulator=False, use_user_midi_port=False
                )
                print("   ✓ Live port")
                self.use_user_port = False
            except Exception as e2:
                error_msg2 = str(e2)
                print(f"   ✗ Both ports failed:")
                print(f"     User port: {error_msg}")
                print(f"     Live port: {error_msg2}")
                if (
                    "MidiInCore" in error_msg2
                    or "MIDI client" in error_msg2
                    or "-304" in error_msg2
                ):
                    print("\n   💡 MIDI initialization failed. Common causes:")
                    print("      - macOS MIDI permissions not granted")
                    print("      - Another application is using the MIDI system")
                    print("      - MIDI driver issues")
                    print(
                        "      Try restarting your computer or closing other MIDI apps."
                    )
                else:
                    traceback.print_exc()
                return False
        return True

    def list_midi_ports(self):
        """List available MIDI ports for debugging."""
        print("\n2. MIDI Ports:")
        try:
            print("   IN:", [p for p in mido.get_input_names()])
            print("   OUT:", [p for p in mido.get_output_names()])
        except Exception as e:
            print(f"   ⚠ {e}")

    def configure_midi(self) -> bool:
        """Configure MIDI ports with manual OUT fallback."""
        print("\n3. Configuring MIDI...")
        try:
            if not self.push.midi_is_configured():
                self.push.configure_midi()

            if not self.push.midi_in_port:
                return False
            print(f"   ✓ IN: {self.push.midi_in_port.name}")

            if self.push.midi_out_port:
                self.midi_out_port = self.push.midi_out_port
                print(f"   ✓ OUT: {self.midi_out_port.name}")
            else:
                self._open_manual_out_port()
                if self.midi_out_port:
                    self.push.midi_out_port = self.midi_out_port

            return True
        except Exception as e:
            print(f"   ✗ {e}")
            return self.push.midi_in_port is not None

    def _open_manual_out_port(self):
        """Manually open User or Live OUT port."""
        for port_name in mido.get_output_names():
            if "User Port" in port_name or "Live Port" in port_name:
                try:
                    self.midi_out_port = mido.open_output(port_name)
                    print(f"   ✓ Manual OUT: {port_name}")
                    return
                except Exception:
                    pass

    def set_midi_mode(self):
        """Set Push to Dual MIDI mode for LED compatibility."""
        print("\n4. Setting MIDI Mode...")
        if not self.midi_out_port:
            print("   ⚠ No OUT - set manually to User Mode")
            return
        try:
            sysex = mido.Message.from_bytes(
                [0xF0, 0x00, 0x21, 0x1D, 0x01, 0x01, 0x0A, 0x02, 0xF7]
            )
            self.push.send_midi_to_push(sysex)
            print("   ✓ Dual mode")
            time.sleep(0.5)
        except Exception as e:
            print(f"   ⚠ {e}")

    def setup_velocity_colors(self):
        """Setup 127 velocity-based color palette."""
        print("\n5. Velocity Colors...")
        if not self.midi_out_port:
            print("   ⚠ No OUT")
            return

        def velocity_to_rgb(v: int) -> List[int]:
            h = (v / 127.0) * 0.85
            s, v_bright = 1.0, 0.3 + (v / 127.0) * 0.7
            return [int(c * 255) for c in colorsys.hsv_to_rgb(h, s, v_bright)]

        for v in range(1, 128):
            try:
                self.push.set_color_palette_entry(
                    v, f"vel_{v}", rgb=velocity_to_rgb(v), allow_overwrite=True
                )
            except:
                pass
        try:
            self.push.reapply_color_palette()
            print("   ✓ Done")
        except Exception as e:
            print(f"   ⚠ {e}")

    def setup_raw_midi_handler(self):
        """Intercept all MIDI messages for immediate LED feedback and logging."""
        print("\n6. Raw MIDI Handler...")

        def on_raw_midi(msg):
            self.raw_midi_count += 1
            timestamp = time.strftime("%H:%M:%S.%f")[:-3]

            if msg.type == "control_change":
                cc, val = msg.control, msg.value
                self._handle_cc(timestamp, cc, val, msg)
            elif msg.type in ("note_on", "note_off"):
                self._handle_note(timestamp, msg.note, msg.velocity, msg.type)

        original = self.push.on_midi_message
        self.push.on_midi_message = lambda msg: (on_raw_midi(msg), original(msg))
        if self.push.midi_in_port:
            self.push.midi_in_port.callback = self.push.on_midi_message
        print("   ✓ Enabled")

    def _handle_cc(self, timestamp: str, cc: int, val: int, msg):
        if val == 127 and self.midi_out_port:
            self._light_cc(cc, immediate=True)
        elif val == 0 and self.midi_out_port:
            self._light_cc(cc, 0)

        if cc == 88 and val in (1, 65):
            print(
                f"[{timestamp}] 🔄 Jog Wheel {'CW' if val == 65 else 'CCW'} (CC88 v{val})"
            )
            return

        if cc not in self.push.buttons.button_map and val in (0, 127):
            action = "PRESSED" if val == 127 else "RELEASED"
            print(f"[{timestamp}] ⚠ UNKNOWN CC{cc:3d} {action}")
            self.unknown_cc_messages.append(
                {"cc": cc, "value": val, "timestamp": timestamp}
            )
            btn_name = f"Unknown_CC_{cc}"
            if val == 127:
                self.push.trigger_action("on_button_pressed", btn_name)
            else:
                self.push.trigger_action("on_button_released", btn_name)

    def _handle_note(self, timestamp: str, note: int, vel: int, msg_type: str):
        if note in self.push.encoders.encoder_touch_map:
            enc = self.push.encoders.encoder_touch_map[note]["Name"]
            action = "touched" if msg_type == "note_on" and vel > 0 else "released"
            print(f"[{timestamp}] 🎛️ {enc} {action} (note{note})")
        elif note == 13:
            action = "touched" if msg_type == "note_on" and vel > 0 else "released"
            print(f"[{timestamp}] 🎛️ D-Pad Center {action} (note13)")

    def _light_cc(self, cc: int, value: Optional[int] = None, immediate: bool = False):
        """Send LED CC value (green or black)."""
        try:
            if value is None:
                value = (
                    self.push.get_rgb_color("green")
                    if cc in self.push.buttons.button_map
                    else 126
                )
            msg = mido.Message("control_change", control=cc, value=value, channel=0)
            self.midi_out_port.send(msg)
        except:
            pass

    def configure_display(self) -> bool:
        """Configure Push display for piano visualization."""
        print("\n6b. Configuring Display...")
        try:
            if not self.push.display.usb_endpoint:
                print("   Configuring USB endpoint...")
                self.push.display.configure_usb_device()

            if self.push.display.usb_endpoint:
                self.display_available = True
                print("   ✓ Display connected")
                # Display initial piano frame
                self.update_piano_display()
                return True
            else:
                print("   ⚠ Display not available")
                self.display_available = False
                return False
        except Exception as e:
            print(f"   ⚠ Display configuration error: {e}")
            self.display_available = False
            return False

    def update_piano_display(self):
        """Update display with currently pressed notes. Always shows piano visualization."""
        if not self.display_available:
            return

        try:
            # Always show piano visualization (never the drum rack grid)
            # In drum rack mode, the MIDI notes are already correct for piano display
            # The drum rack layout affects pad organization, but notes map directly to piano
            frame = generate_piano_frame(self.pressed_notes)

            frame_contiguous = np.ascontiguousarray(frame)
            self.push.display.display_frame(
                frame_contiguous,
                input_format=push2_python.constants.FRAME_FORMAT_BGR565,
            )
        except Exception as e:
            # Silently fail if display update fails
            pass

    def register_handlers(self):
        """Register clean event handlers."""
        print("\n7. Event Handlers...")

        @push2_python.on_pad_pressed()
        def on_pad_press(push, pad_n, pad_ij, vel):
            row, col = pad_ij
            pos = f"R{row+1}C{col+1}"
            pct = (vel / 127.0) * 100
            ts = time.strftime("%H:%M:%S.%f")[:-3]

            # Map pad coordinates to note based on layout mode
            if self.layout_mode == "drum":
                mapped = pad_ij_to_drumrack_note(pad_ij)
                note_to_display = mapped if mapped is not None else pad_n
                print(
                    f"[{ts}] Pad: raw note{pad_n} [{pos}] -> drum note{note_to_display} v{vel} ({pct:.1f}%)"
                )
            else:
                note_to_display = pad_n
                print(f"[{ts}] Pad: note{pad_n} [{pos}] v{vel} ({pct:.1f}%)")

            self.pressed_notes.add(note_to_display)
            self.update_piano_display()

            if self.midi_out_port:
                try:
                    push.pads.set_pad_color(pad_ij, f"vel_{max(1, vel)}")
                except:
                    push.pads.set_pad_color(
                        pad_ij, ["green", "yellow", "orange", "red"][min(3, vel // 32)]
                    )

        @push2_python.on_pad_released()
        def on_pad_release(push, pad_n, pad_ij, vel):
            ts = time.strftime("%H:%M:%S.%f")[:-3]
            row, col = pad_ij
            pos = f"R{row+1}C{col+1}"
            pct = (vel / 127.0) * 100

            # Map pad coordinates to note based on layout mode
            if self.layout_mode == "drum":
                mapped = pad_ij_to_drumrack_note(pad_ij)
                note_to_remove = mapped if mapped is not None else pad_n
                print(
                    f"[{ts}] Pad Rel: raw note{pad_n} [{pos}] -> drum note{note_to_remove} rv{vel} ({pct:.1f}%)"
                )
            else:
                note_to_remove = pad_n
                print(f"[{ts}] Pad Rel: note{pad_n} [{pos}] rv{vel} ({pct:.1f}%)")

            self.pressed_notes.discard(note_to_remove)
            self.update_piano_display()

            if self.midi_out_port:
                push.pads.set_pad_color(pad_ij, "black")

        @push2_python.on_encoder_rotated()
        def on_enc_rot(push, name, inc):
            dir_str = "CW" if inc > 0 else "CCW"
            ts = time.strftime("%H:%M:%S.%f")[:-3]
            print(f"[{ts}] Enc {name:<20} {dir_str} +{inc}")

        @push2_python.on_encoder_touched()
        def on_enc_touch(push, name):
            ts = time.strftime("%H:%M:%S.%f")[:-3]
            print(f"[{ts}] Enc Touch {name}")

        @push2_python.on_encoder_released()
        def on_enc_rel(push, name):
            ts = time.strftime("%H:%M:%S.%f")[:-3]
            print(f"[{ts}] Enc Rel {name}")

        def print_button_info(ts: str, name: str, pressed: bool):
            is_unk = name.startswith("Unknown_CC_")
            if is_unk:
                cc = int(name[10:])
                print(f"[{ts}] Btn {name} (CC{cc}) {'Pressed' if pressed else 'Rel'}")
                return
            btn_n = self.push.buttons.button_name_to_button_n(name)
            info = self.push.buttons.button_map.get(btn_n, {})
            color = info.get("Color", False)
            print(
                f"[{ts}] Btn {name:<20} CC{btn_n if btn_n else 'N/A'} {'P' if pressed else 'R'} Color:{color}"
            )

        @push2_python.on_button_pressed()
        def on_btn_press(push, name):
            ts = time.strftime("%H:%M:%S.%f")[:-3]
            print_button_info(ts, name, True)
            self.pressed_buttons.add(name)

            if self.midi_out_port and not name.startswith("Unknown_CC_"):
                try:
                    btn_n = self.push.buttons.button_name_to_button_n(name)
                    col = (
                        "green"
                        if self.push.buttons.button_map[btn_n].get("Color")
                        else "white"
                    )
                    self.push.buttons.set_button_color(name, col)
                    self._light_cc(btn_n)
                except:
                    pass

        @push2_python.on_button_released()
        def on_btn_rel(push, name):
            ts = time.strftime("%H:%M:%S.%f")[:-3]
            print_button_info(ts, name, False)
            if self.midi_out_port and not name.startswith("Unknown_CC_"):
                try:
                    self.push.buttons.set_button_color(name, "black")
                    btn_n = self.push.buttons.button_name_to_button_n(name)
                    self._light_cc(btn_n, 0)
                except:
                    pass

        print("   ✓ Registered")

    def test_leds(self):
        """Test pad/button LEDs."""
        if not self.midi_out_port:
            print("\n⚠ No OUT - skipping LED tests")
            return
        print("\n8. LED Tests...")
        try:
            # Pad test
            self.push.pads.set_pad_color((0, 0), "green")
            time.sleep(TEST_DELAY / 2)
            self.push.pads.set_pad_color((0, 0), "black")
            print("   ✓ Pad test")

            # Button tests
            for btn, col in [("Play", "red"), ("Record", "green")]:
                self.push.buttons.set_button_color(btn, col)
                time.sleep(TEST_DELAY / 2)
                self.push.buttons.set_button_color(btn, "black")

            # All buttons
            for name in self.push.buttons.available_names:
                try:
                    self.push.buttons.set_button_color(name, "green")
                except:
                    pass
            time.sleep(2)
            for name in self.push.buttons.available_names:
                try:
                    self.push.buttons.set_button_color(name, "black")
                except:
                    pass
            print("   ✓ Button tests")
        except Exception as e:
            print(f"   ⚠ {e}")

    def run(self):
        """Main monitoring loop."""
        if not self.initialize_push():
            print("\n✗ Cannot continue without Push initialization. Exiting.")
            return
        self.list_midi_ports()
        if not self.configure_midi():
            print("✗ No MIDI IN - exit")
            return
        self.set_midi_mode()
        self.setup_velocity_colors()
        self.setup_raw_midi_handler()
        self.register_handlers()
        self.configure_display()  # Configure display for piano visualization
        self.test_leds()

        print("\nReady! Press pads/buttons/encoders. Ctrl+C to exit.\n" + "-" * 60)
        last_heartbeat = time.time()
        try:
            while True:
                time.sleep(0.1)
                if (
                    time.time() - last_heartbeat > HEARTBEAT_INTERVAL
                    and self.raw_midi_count == 0
                ):
                    print(f"[{time.strftime('%H:%M:%S')}] Waiting for MIDI...")
                    last_heartbeat = time.time()
        except KeyboardInterrupt:
            self.cleanup()

    def cleanup(self):
        """Graceful cleanup."""
        print("\n\n9. Cleanup...")
        print(f"   Raw MIDI: {self.raw_midi_count}")

        if self.unknown_cc_messages:
            print(f"   Unknown CCs ({len(self.unknown_cc_messages)}):")
            ccs = {}
            for m in self.unknown_cc_messages:
                ccs.setdefault(m["cc"], set()).add(m["value"])
            for cc, vals in sorted(ccs.items()):
                print(f"     CC{cc}: {vals}")

        never = set(self.push.buttons.available_names) - self.pressed_buttons
        if never:
            print(
                f"   Never pressed ({len(never)}): {[f'{b}(CC{self.push.buttons.button_name_to_button_n(b)})' for b in sorted(never)]}"
            )
        else:
            print("   ✓ All buttons tested")

        # Clear display
        if self.display_available:
            try:
                black_frame = np.zeros(
                    (PUSH2_DISPLAY_W, PUSH2_DISPLAY_H), dtype=np.uint16
                )
                self.push.display.display_frame(
                    black_frame,
                    input_format=push2_python.constants.FRAME_FORMAT_BGR565,
                )
            except:
                pass

        # Turn off everything
        for i in range(8):
            for j in range(8):
                try:
                    self.push.pads.set_pad_color((i, j), "black")
                except:
                    pass
        for name in self.push.buttons.available_names:
            try:
                self.push.buttons.set_button_color(name, "black")
            except:
                pass

        # Close ports
        for port in (self.push.midi_in_port, self.midi_out_port):
            if port and not port.closed:
                port.close()
        self.push.stop_active_sensing_thread()
        print("✓ Done!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Push 3 Pad/Button Press Monitor with Display Visualization"
    )
    parser.add_argument(
        "--drumrack",
        action="store_true",
        help="Use drum rack layout (4x4 grid) instead of chromatic piano layout",
    )
    args = parser.parse_args()

    layout_mode = "drum" if args.drumrack else "chromatic"
    if layout_mode == "drum":
        print("📐 Using drum rack layout (4x4 grid)")
    else:
        print("📐 Using chromatic piano layout")

    monitor = PushMonitor(layout_mode=layout_mode)
    monitor.run()

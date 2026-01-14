"""åå
Enhanced Push 3 Pad Color Spectrum Test Suite
Tests all 128 MIDI velocity values (colors) across all 64 pads
"""

import push2_python
import mido
import time
import logging
from typing import List, Tuple, Optional
from enum import Enum

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class TestPattern(Enum):
    """Available test patterns for pad colors"""

    HORIZONTAL_GRADIENT = "horizontal_gradient"
    VERTICAL_GRADIENT = "vertical_gradient"
    DIAGONAL_GRADIENT = "diagonal_gradient"
    RADIAL_GRADIENT = "radial_gradient"
    FULL_SPECTRUM_SEQUENTIAL = "full_spectrum_sequential"
    FULL_SPECTRUM_SIMULTANEOUS = "full_spectrum_simultaneous"
    INDIVIDUAL_PAD_TEST = "individual_pad_test"
    CHECKERBOARD = "checkerboard"
    RANDOM = "random"


class Push3PadTester:
    """Comprehensive testing suite for Push 3 pad colors"""

    # Pad mapping: MIDI notes 36-99 (8x8 grid)
    PAD_START = 36
    PAD_END = 99
    GRID_SIZE = 8
    NUM_PADS = 64
    NUM_COLORS = 128  # MIDI velocity range 0-127

    def __init__(self, customize_palette=True):
        """Initialize Push 3 connection

        Args:
            customize_palette: If True, sets color index 127 to white (RGB) so velocity 127 produces white
        """
        self.push = None
        self.connect()
        if customize_palette and self.push:
            self.setup_white_palette()

    def connect(self) -> bool:
        """Connect to Push 3 device"""
        logger.info("Connecting to Push 3...")
        try:
            self.push = push2_python.Push2(run_simulator=False)
            logger.info("✓ Successfully connected to Push 3")
            return True
        except Exception as e:
            logger.error(f"✗ Failed to connect: {e}")
            return False

    def setup_white_palette(self) -> None:
        """Customize color palette so velocity 127 produces white"""
        logger.info("Setting up color palette: Index 127 = white...")
        try:
            self.push.set_color_palette_entry(
                127, "white", rgb=[255, 255, 255], allow_overwrite=True
            )
            self.push.reapply_color_palette()
            logger.info("✓ Palette customized: Velocity 127 now produces white")
        except Exception as e:
            logger.warning(f"⚠ Could not customize palette: {e}")
            logger.warning("  Using velocity 122 for white instead (default palette)")

    def get_pad_note(self, row: int, col: int) -> int:
        """
        Convert grid position to MIDI note number
        Push 3 uses TOP-LEFT origin (same as Push 2):
        Row 0 = top (S1), Row 7 = bottom (S8)
        Col 0 = left (T1), Col 7 = right (T8)
        Top-left (0,0) maps to note 92
        """
        # Correct formula matching Push 2/3 specification:
        # Formula: 92 - row * 8 + col
        # For (0,0): 92 - 0 + 0 = 92 (top-left) ✓
        # For (0,7): 92 - 0 + 7 = 99 (top-right) ✓
        # For (7,0): 92 - 56 + 0 = 36 (bottom-left) ✓
        # For (7,7): 92 - 56 + 7 = 43 (bottom-right) ✓
        return 92 - row * 8 + col

    def set_pad_color(self, row: int, col: int, color: int) -> None:
        """Set a single pad to a specific color"""
        if not (0 <= row < self.GRID_SIZE and 0 <= col < self.GRID_SIZE):
            logger.warning(f"Invalid pad position: ({row}, {col})")
            return

        if not (0 <= color < self.NUM_COLORS):
            logger.warning(f"Invalid color value: {color}")
            return

        pad_note = self.get_pad_note(row, col)
        msg = mido.Message("note_on", note=pad_note, velocity=color, channel=0)
        self.push.send_midi_to_push(msg)

    def set_all_pads(self, color: int) -> None:
        """Set all pads to the same color"""
        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                self.set_pad_color(row, col, color)

    def clear_all_pads(self) -> None:
        """Turn off all pads (set to color 0)"""
        logger.info("Clearing all pads...")
        self.set_all_pads(0)

    def test_horizontal_gradient(self, duration: float = 2.0) -> None:
        """Test horizontal color gradient (left to right)"""
        logger.info("Testing horizontal gradient...")
        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                # Map column position to color (0-127)
                color = (col * (self.NUM_COLORS - 1)) // (self.GRID_SIZE - 1)
                self.set_pad_color(row, col, color)
        time.sleep(duration)

    def test_vertical_gradient(self, duration: float = 2.0) -> None:
        """Test vertical color gradient (bottom to top)"""
        logger.info("Testing vertical gradient...")
        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                # Map row position to color (0-127)
                color = (row * (self.NUM_COLORS - 1)) // (self.GRID_SIZE - 1)
                self.set_pad_color(row, col, color)
        time.sleep(duration)

    def test_diagonal_gradient(self, duration: float = 2.0) -> None:
        """Test diagonal color gradient"""
        logger.info("Testing diagonal gradient...")
        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                # Map diagonal position to color
                pad_idx = row * self.GRID_SIZE + col
                color = (pad_idx * (self.NUM_COLORS - 1)) // (self.NUM_PADS - 1)
                self.set_pad_color(row, col, color)
        time.sleep(duration)

    def test_radial_gradient(self, duration: float = 2.0) -> None:
        """Test radial color gradient from center"""
        logger.info("Testing radial gradient...")
        center = self.GRID_SIZE / 2.0 - 0.5
        max_distance = ((center**2) * 2) ** 0.5

        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                # Calculate distance from center
                distance = ((row - center) ** 2 + (col - center) ** 2) ** 0.5
                # Map distance to color
                color = int((distance / max_distance) * (self.NUM_COLORS - 1))
                self.set_pad_color(row, col, color)
        time.sleep(duration)

    def test_full_spectrum_sequential(self, delay: float = 0.03) -> None:
        """Cycle through all 128 colors on all pads simultaneously"""
        logger.info("Testing full spectrum sequential (0-127)...")
        for color in range(self.NUM_COLORS):
            self.set_all_pads(color)
            if color % 16 == 0:
                logger.info(f"  Color: {color}/{self.NUM_COLORS - 1}")
            time.sleep(delay)

    def test_full_spectrum_wave(self, cycles: int = 2, delay: float = 0.02) -> None:
        """Create a color wave effect across pads"""
        logger.info(f"Testing color wave effect ({cycles} cycles)...")
        for cycle in range(cycles * self.NUM_COLORS):
            for row in range(self.GRID_SIZE):
                for col in range(self.GRID_SIZE):
                    pad_idx = row * self.GRID_SIZE + col
                    color = (cycle + pad_idx * 2) % self.NUM_COLORS
                    self.set_pad_color(row, col, color)
            time.sleep(delay)

    def test_individual_pads(self, test_color: int = 64, delay: float = 0.1) -> None:
        """Test each pad individually with a specific color"""
        logger.info(f"Testing individual pads with color {test_color}...")
        self.clear_all_pads()

        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                pad_note = self.get_pad_note(row, col)
                logger.info(f"  Testing pad ({row},{col}) - Note {pad_note}")
                self.set_pad_color(row, col, test_color)
                time.sleep(delay)
                self.set_pad_color(row, col, 0)

    def test_checkerboard(
        self, color1: int = 0, color2: int = 127, duration: float = 2.0
    ) -> None:
        """Test checkerboard pattern with two colors"""
        logger.info(f"Testing checkerboard pattern (colors {color1}, {color2})...")
        for row in range(self.GRID_SIZE):
            for col in range(self.GRID_SIZE):
                color = color1 if (row + col) % 2 == 0 else color2
                self.set_pad_color(row, col, color)
        time.sleep(duration)

    def test_color_range(
        self, start_color: int, end_color: int, delay: float = 0.05
    ) -> None:
        """Test a specific range of colors"""
        logger.info(f"Testing color range {start_color}-{end_color}...")
        for color in range(start_color, end_color + 1):
            self.set_all_pads(color)
            logger.info(f"  Color: {color}")
            time.sleep(delay)

    def test_all_colors_mapped(self, delay: float = 0.5) -> None:
        """Display each color on a unique pad (128 colors / 64 pads = 2 passes)"""
        logger.info("Testing all 128 colors mapped to pads (2 passes)...")

        # Pass 1: Colors 0-63
        logger.info("  Pass 1: Colors 0-63")
        for pad_idx in range(self.NUM_PADS):
            row = pad_idx // self.GRID_SIZE
            col = pad_idx % self.GRID_SIZE
            self.set_pad_color(row, col, pad_idx)
        time.sleep(delay)

        # Pass 2: Colors 64-127
        logger.info("  Pass 2: Colors 64-127")
        for pad_idx in range(self.NUM_PADS):
            row = pad_idx // self.GRID_SIZE
            col = pad_idx % self.GRID_SIZE
            self.set_pad_color(row, col, pad_idx + 64)
        time.sleep(delay)

    def run_comprehensive_test(self) -> None:
        """Run all test patterns sequentially"""
        logger.info("=" * 70)
        logger.info("STARTING COMPREHENSIVE PAD COLOR TEST SUITE")
        logger.info("=" * 70)

        try:
            # Test 1: Horizontal gradient
            logger.info("\n[1/10] Horizontal Gradient")
            self.test_horizontal_gradient(duration=2.0)

            # Test 2: Vertical gradient
            logger.info("\n[2/10] Vertical Gradient")
            self.test_vertical_gradient(duration=2.0)

            # Test 3: Diagonal gradient
            logger.info("\n[3/10] Diagonal Gradient")
            self.test_diagonal_gradient(duration=2.0)

            # Test 4: Radial gradient
            logger.info("\n[4/10] Radial Gradient")
            self.test_radial_gradient(duration=2.0)

            # Test 5: Checkerboard
            logger.info("\n[5/10] Checkerboard Pattern")
            self.test_checkerboard(color1=0, color2=127, duration=2.0)

            # Test 6: Full spectrum sequential
            logger.info("\n[6/10] Full Spectrum Sequential")
            self.test_full_spectrum_sequential(delay=0.03)

            # Test 7: Color wave
            logger.info("\n[7/10] Color Wave Effect")
            self.test_full_spectrum_wave(cycles=2, delay=0.02)

            # Test 8: All colors mapped (2 passes)
            logger.info("\n[8/10] All 128 Colors Mapped")
            self.test_all_colors_mapped(delay=3.0)

            # Test 9: Test specific color ranges
            logger.info("\n[9/10] Testing Color Ranges")
            self.test_color_range(0, 31, delay=0.08)
            time.sleep(0.5)
            self.test_color_range(32, 63, delay=0.08)
            time.sleep(0.5)
            self.test_color_range(64, 95, delay=0.08)
            time.sleep(0.5)
            self.test_color_range(96, 127, delay=0.08)

            # Test 10: Individual pad test (optional - can be slow)
            # Uncomment if you want to test each pad individually
            # logger.info("\n[10/10] Individual Pad Test")
            # self.test_individual_pads(test_color=64, delay=0.1)

            logger.info("\n[10/10] Final Display - Unique Color Per Pad")
            self.test_diagonal_gradient(duration=3.0)

        except KeyboardInterrupt:
            logger.warning("\nTest interrupted by user")
        except Exception as e:
            logger.error(f"Test error: {e}")
            import traceback

            traceback.print_exc()
        finally:
            # Cleanup
            self.cleanup()

    def cleanup(self) -> None:
        """Clean up and close connections"""
        logger.info("\nCleaning up...")
        try:
            self.clear_all_pads()

            if self.push:
                if hasattr(self.push, "midi_in_port") and self.push.midi_in_port:
                    self.push.midi_in_port.close()
                    logger.info("✓ MIDI IN port closed")

                if hasattr(self.push, "midi_out_port") and self.push.midi_out_port:
                    self.push.midi_out_port.close()
                    logger.info("✓ MIDI OUT port closed")

            logger.info("✓ Cleanup complete")
        except Exception as e:
            logger.warning(f"Cleanup error: {e}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.cleanup()


def main():
    """Main entry point"""
    print("\\n" + "=" * 70)
    print("Push 3 Pad Color Spectrum Test Suite")
    print("=" * 70 + "\\n")

    with Push3PadTester() as tester:
        tester.run_comprehensive_test()

    print("\\n" + "=" * 70)
    print("All tests complete!")
    print("=" * 70)


if __name__ == "__main__":
    main()

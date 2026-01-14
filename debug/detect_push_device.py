"""
Script to detect connected Push devices and their USB IDs
"""
import usb.core
import usb.util

ABLETON_VENDOR_ID = 0x2982

print("Scanning for Ableton devices...")
print(f"Vendor ID: 0x{ABLETON_VENDOR_ID:04X}")

devices = usb.core.find(find_all=True, idVendor=ABLETON_VENDOR_ID)

found_devices = []
for device in devices:
    try:
        product_id = device.idProduct
        product_name = usb.util.get_string(device, device.iProduct) if device.iProduct else "Unknown"
        manufacturer = usb.util.get_string(device, device.iManufacturer) if device.iManufacturer else "Unknown"
        
        # Try to determine device type
        device_type = "Unknown"
        if product_id == 0x1967:
            device_type = "Push 2"
        elif product_id == 0x1968 or product_id == 0x1969:
            device_type = "Push 3 (possible)"
        else:
            device_type = f"Unknown Push device (ID: 0x{product_id:04X})"
        
        found_devices.append({
            'vendor_id': ABLETON_VENDOR_ID,
            'product_id': product_id,
            'product_name': product_name,
            'manufacturer': manufacturer,
            'device_type': device_type
        })
        
        print(f"\nFound device:")
        print(f"  Type: {device_type}")
        print(f"  Vendor ID: 0x{ABLETON_VENDOR_ID:04X}")
        print(f"  Product ID: 0x{product_id:04X}")
        print(f"  Product Name: {product_name}")
        print(f"  Manufacturer: {manufacturer}")
        
    except Exception as e:
        print(f"Error reading device: {e}")

if not found_devices:
    print("\nNo Ableton devices found!")
    print("Make sure your Push is connected and powered on.")
    print("\nTrying to list all USB devices...")
    try:
        all_devices = usb.core.find(find_all=True)
        print(f"Total USB devices found: {len(list(all_devices))}")
    except:
        print("Could not enumerate USB devices")

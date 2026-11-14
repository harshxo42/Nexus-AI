import struct
import zlib
import os

def create_png(width, height, r, g, b, output_path):
    # PNG signature
    png_sig = b'\x89PNG\r\n\x1a\n'
    
    # IHDR chunk
    ihdr_data = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    ihdr_crc = struct.pack('>I', zlib.crc32(b'IHDR' + ihdr_data) & 0xffffffff)
    ihdr = struct.pack('>I', len(ihdr_data)) + b'IHDR' + ihdr_data + ihdr_crc
    
    # IDAT chunk
    raw_data = bytearray()
    for y in range(height):
        raw_data.append(0) # Filter type 0 (None)
        for x in range(width):
            # Draw a subtle gradient or circle
            dx = x - width / 2
            dy = y - height / 2
            dist = (dx * dx + dy * dy) ** 0.5
            if dist <= width * 0.45:
                # Inside circle: electric blue/indigo
                factor = 1.0 - (dist / (width * 0.45)) * 0.3
                raw_data.extend([int(r * factor), int(g * factor), int(b * factor)])
            else:
                # Dark background
                raw_data.extend([11, 15, 25])
                
    compressed_data = zlib.compress(bytes(raw_data))
    idat_crc = struct.pack('>I', zlib.crc32(b'IDAT' + compressed_data) & 0xffffffff)
    idat = struct.pack('>I', len(compressed_data)) + b'IDAT' + compressed_data + idat_crc
    
    # IEND chunk
    iend_crc = struct.pack('>I', zlib.crc32(b'IEND') & 0xffffffff)
    iend = struct.pack('>I', 0) + b'IEND' + iend_crc
    
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'wb') as f:
        f.write(png_sig + ihdr + idat + iend)

if __name__ == '__main__':
    base_dir = os.path.join(os.path.dirname(__file__), 'public', 'icons')
    create_png(16, 16, 0, 102, 255, os.path.join(base_dir, 'icon-16.png'))
    create_png(48, 48, 0, 102, 255, os.path.join(base_dir, 'icon-48.png'))
    create_png(128, 128, 0, 102, 255, os.path.join(base_dir, 'icon-128.png'))
    print("Nexus AI icons generated successfully.")

with open(r'templates\Index.html', 'rb') as f:
    raw = f.read()

lines = raw.split(b'\n')
for i, line in enumerate(lines):
    decoded = line.decode('utf-8', errors='replace')
    suspects = [ch for ch in decoded if ord(ch) > 127 and ord(ch) < 1000]
    if suspects:
        print(f'Line {i+1}: {repr(decoded[:150])}')
        print('  chars:', [hex(ord(c)) for c in suspects])

import resvg_py, glob, re
for f in glob.glob('render/*.svg'):
    s = open(f, encoding='utf8').read()
    s = re.sub(r'width="([\d.]+)mm" height="([\d.]+)mm"',
               lambda m: 'width="%d" height="%d"' % (float(m[1]) * 8, float(m[2]) * 8), s, 1)
    open(f[:-4] + '.png', 'wb').write(bytes(resvg_py.svg_to_bytes(svg_string=s)))

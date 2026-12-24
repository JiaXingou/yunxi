"""Front-view tailoring measurements for Yunxi's own 月白 GLBs.

python proportions.py m male.glb or python proportions.py f female.glb
Only for the in-game exporter (untransformed, tightly packed data in metres).
The manual width guides were used for fitting. They are not test-set scores.
"""
import argparse
import json
from pathlib import Path
import struct

import numpy as np

# Crown position, standing height, then (sheet row, approximate half-span) in
# the original sheet's pixels. Front view, female hands together. Sampled by
# eye, including gauze. Exclude facial identity, the floor and rear train.
GUIDES = {
    'm': (78, 795, [
        (239,95),(255,100),(270,115),(287,100),(307,111),(341,127),
        (370,129),(392,140),(422,145),(453,158),(471,148),(495,146),
        (517,154),(538,144),(575,136),(611,139),(639,145),(670,137),
        (701,138),(731,147),(746,150),(765,123),(790,129)]),
    'f': (50, 791, [
        (201,76),(216,78),(229,99),(249,88),(272,108),(291,118),
        (309,106),(328,114),(349,120),(373,126),(397,120),(424,131),
        (439,137),(454,127),(476,138),(495,130),(519,119),(550,133),
        (581,137),(603,142),(624,146),(644,140),(666,134),(694,133),
        (718,149),(731,151),(752,100),(777,114),(798,150),(814,148)])
}


def vertices(file):
    buf = Path(file).read_bytes()
    magic, version, length, size, kind = struct.unpack_from('<4sIII4s', buf)
    if (magic, version, length, kind) != (b'glTF', 2, len(buf), b'JSON'):
        raise ValueError('Expected a GLB 2.0 export')
    doc = json.loads(buf[20:20+size])
    if any({'translation','rotation','scale','matrix'} & n.keys() for n in doc['nodes']):
        raise ValueError('Expected untransformed meshes from the game')
    arrays = []
    for mesh in doc['meshes']:
        for part in mesh['primitives']:
            acc = doc['accessors'][part['attributes']['POSITION']]
            view = doc['bufferViews'][acc['bufferView']]
            if acc['componentType'] != 5126 or acc['type'] != 'VEC3' or view.get('byteStride',12) != 12:
                raise ValueError('Expected packed position vectors')
            offset = 28+size+view.get('byteOffset',0)+acc.get('byteOffset',0)
            arrays.append(np.frombuffer(buf,'<f4',3*acc['count'],offset).reshape(-1,3))
    return np.concatenate(arrays)


def measure(file, sex):
    top, height, guide = GUIDES[sex]
    x,y,_ = vertices(file).T
    scale = height / (y.max()-y.min())
    projected = (y.max()-y)*scale+top
    for row, target in guide:
        band = x[np.abs(projected-row)<3.9]
        width = (band.max()-band.min())*scale*.5
        yield row, target, width


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sex',choices=['m','f'])
    parser.add_argument('file',type=Path)
    args = parser.parse_args()
    rows = list(measure(args.file,args.sex))
    for y,goal,value in rows:
        print(f'y={y:3}  guide={goal:3}  model={value:6.2f}  delta={value-goal:+6.2f}')
    avg = sum(abs(goal-value) for _,goal,value in rows)/len(rows)
    print(f'{args.sex}  {len(rows)} rows  mean absolute half-width error {avg:.2f} px')

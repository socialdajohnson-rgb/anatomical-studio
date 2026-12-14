"""Extract only strictly validated AS-003 color data, never model code."""
import json,re,hashlib,sys
from pathlib import Path
def extract(raw):
    def unique(items):
        if len(items)!=len(dict(items)): raise ValueError("Duplicate key")
        return dict(items)
    text=raw.partition('\n> ')[2].split('\n\n[ Prompt:')[0].strip()
    if not text.startswith((Path(__file__).resolve().parents[1]/'tasks/AS-003.txt').read_text().strip()): raise ValueError('CLI input mismatch')
    colors=json.loads(text.split('\n',1)[1],object_pairs_hook=unique)
    if set(colors)!={'Left','Right','Top'} or len(set(colors.values()))!=3: raise ValueError('Expected three distinct colors')
    for name,hexcode in colors.items():
        if not re.fullmatch('#[A-F0-9]{6}',hexcode): raise ValueError('Bad color')
        r,g,b=bytes.fromhex(hexcode[1:])
        if not {'Left':g>r and b>r,'Right':r>g>b,'Top':b>r>g}[name]: raise ValueError('Unexpected color family')
        def luma(srgb):
            return sum(a*((v/255+.055)/1.055)**2.4 for a,v in zip((.2126,.7152,.0722),srgb))
        if (luma((r,g,b))+.05)/(luma((16,35,49))+.05)<4.5: raise ValueError("Insufficient contrast")
    return colors

if __name__=='__main__':
    source=Path(sys.argv[1])
    raw=source.read_bytes()
    receipt=json.loads(source.with_name('receipt.json').read_text())
    if receipt['task']!='AS-003' or receipt['status']!='review' or hashlib.sha256(raw).hexdigest()!=receipt['response_sha256']: raise ValueError('Receipt mismatch')
    print(json.dumps(extract(raw.decode()),indent=2))

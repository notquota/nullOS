# Called only on an offline RAW export (not a live VDI). No in-place mode.
import hashlib,base64
def migrate(raw,target,iso):
    check(raw.is_file() and not raw.is_symlink() and raw.suffix.lower() in ('.raw','.img'),
          "Expected a regular, offline RAW file")
    check(not target.exists() and not target.is_symlink() and target.suffix.lower()=='.vdi',
          "Choose a new .vdi path")
    size=raw.stat().st_size
    check(FS<size<=128*1024*MIB and not size%MIB,"Unsupported disk size")
    check(iso.is_file() and iso.stat().st_size==ISO_LENGTH,"Missing or wrong ISO")
    image=iso.read_bytes()
    check(hashlib.sha256(image).hexdigest()==ISO_HASH,"Wrong ISO for this release")
    with raw.open("rb") as src, tempfile.TemporaryDirectory(dir=target.parent) as wd:
        check(read_at(src,FS,8)==b"NULLFS01","Not a NullFS disk at 64 MiB")
        check(read_at(src,33*512,8)!=b"NULVDI11","Already A/B. Use ast update.")
        copy=Path(wd)/'offline.img'
        h=hashlib.sha256()
        with copy.open('xb') as f:
            f.write(base64.b64decode(PREFIX,validate=True))
            f.seek(16*MIB)
            f.write(base64.b64decode(HEADER,validate=True))
            f.write(image)
            f.seek(FS);src.seek(FS)
            for _ in range((size-FS)//MIB):
                data=src.read(MIB)
                check(len(data)==MIB,"Short disk read")
                h.update(data)
                if data==bytes(MIB):f.seek(MIB,1)
                else:f.write(data)
            f.truncate(size);f.flush();os.fsync(f.fileno())
        check(prepare_disk(copy)==size,"NullFS validation failed")
        after=hashlib.sha256()
        with copy.open('rb') as f:
            f.seek(FS)
            for block in iter(lambda:f.read(MIB),b''):after.update(block)
        check(after.digest()==h.digest(),"NullFS bytes changed")
        print("[ OK ] NullFS unchanged:",h.hexdigest())
        convert_to_vdi(copy,target,size)
if __name__=="__main__":
    if len(sys.argv)!=3:sys.exit("Usage: NullDisk-11.py offline.raw NEW.vdi")
    migrate(Path(sys.argv[1]),Path(sys.argv[2]),Path(__file__).with_name("NullOS-11.0.iso"))

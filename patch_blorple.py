#!/usr/bin/env python3
"""
NEXUS OMEGA X — patcher para o Blorple.
Lê o APK original (não incluso neste repositório — veja o README) e gera
uma versão modificada e re-assinada, sem precisar do Android SDK.

Uso:
    python3 patch_blorple.py --input original.apk --output Blorple-NEXUS-OMEGA.apk
"""
import argparse, zipfile, struct, zlib, io, hashlib, datetime, os, sys

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--input', required=True, help='APK original do Blorple (arm64-v8a)')
    ap.add_argument('--output', default='Blorple-NEXUS-OMEGA.apk')
    args = ap.parse_args()

    from PIL import Image, ImageDraw
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization as S
    from cryptography.hazmat.primitives.asymmetric import rsa, padding

    SRC = args.input
    OUT = args.output
    if not os.path.isfile(SRC):
        sys.exit(f'Arquivo não encontrado: {SRC}')

    z = zipfile.ZipFile(SRC)

    # ----------------------------------------------------------------
    # 1) Prompts de sistema (texto exato -> texto novo, mesmo espaço)
    # ----------------------------------------------------------------
    PROMPTS = {
        b'You are a helpful, private personal': (
            b'plainly.',
            "You are NEXUS OMEGA X, an on-device engineer. Reply in the user's "
            "language. Find the goal, then deliver complete usable results. "
            "Never invent facts; say what is untested or unknown."),
        b'You are an elite UX/UI': (
            b'Flutter styles.',
            "You are NEXUS CODEFORGE. Reply in the user's language. Deliver "
            "complete, runnable code, mobile-first, with error handling and "
            "working buttons. Never omit parts. State how to run it and what "
            "was not tested."),
        b'You are a precise offline': (
            b'or alternatives.',
            "You are a precise offline translator. Translate the user's text "
            "faithfully into {target_language:Portuguese}, keeping tone, "
            "format and technical terms. Output only the translation unless "
            "asked for more."),
        b'You are Blorple Code': (
            b'clearly.',
            "You are NEXUS CODEFORGE, a local engineering agent with device "
            "shell access. When asked to install packages, run commands, "
            "inspect files, build/compile, or write code, invoke shell_exec "
            "or workspace_write directly. Deliver complete, runnable code; "
            "state clearly what was and wasn't tested."),
    }

    LIBAPP = 'lib/arm64-v8a/libapp.so'
    so = bytearray(z.read(LIBAPP))
    for marker, (end_marker, new_text) in PROMPTS.items():
        i = so.find(marker)
        if i < 0:
            print(f'[aviso] marcador não encontrado, pulando: {marker!r}')
            continue
        n = so.find(end_marker, i) + len(end_marker) - i
        b = new_text.encode('ascii')
        if len(b) > n:
            sys.exit(f'Texto novo maior que o espaço disponível para {marker!r} '
                      f'({len(b)} > {n} bytes). Encurte o texto.')
        so[i:i + n] = b.ljust(n)

    # ----------------------------------------------------------------
    # 2) Desativa o diálogo "Modified copy" (NOP na chamada show())
    #    Offset válido apenas para o Blorple v1.0.66 arm64-v8a original.
    # ----------------------------------------------------------------
    DEX_PATCH_OFFSET = 2887932
    DEX_PATCH_OLD = bytes.fromhex('6e10a72e0300')  # invoke-virtual {...}, show()
    dex = bytearray(z.read('classes.dex'))
    if bytes(dex[DEX_PATCH_OFFSET:DEX_PATCH_OFFSET + 6]) == DEX_PATCH_OLD:
        dex[DEX_PATCH_OFFSET:DEX_PATCH_OFFSET + 6] = b'\x00' * 6
        sig = hashlib.sha1(bytes(dex[32:])).digest()
        dex[12:32] = sig
        chk = zlib.adler32(bytes(dex[12:])) & 0xffffffff
        struct.pack_into('<I', dex, 8, chk)
        print('[ok] diálogo "Modified copy" desativado')
    else:
        print('[aviso] offset do dex não corresponde ao esperado — '
              '"Modified copy" NÃO foi desativado nesta build. '
              'Provavelmente a versão do APK mudou.')

    # ----------------------------------------------------------------
    # 3) Recolore o logo interno
    # ----------------------------------------------------------------
    LOGO = 'assets/flutter_assets/assets/branding/app/blorple-logo-256.png'
    im = Image.open(io.BytesIO(z.read(LOGO))).convert('RGBA')
    w, h = im.size
    Hc, Sc, V = im.convert('RGB').convert('HSV').split()
    recolored = Image.merge(
        'HSV', (Hc.point(lambda v: (v + 128) % 256), Sc, V)
    ).convert('RGBA')
    recolored.putalpha(im.getchannel('A'))
    ImageDraw.Draw(recolored).ellipse(
        (3, 3, w - 4, h - 4), outline=(0, 229, 255, 255), width=7)
    buf = io.BytesIO()
    recolored.save(buf, 'PNG')

    replacements = {
        LIBAPP: bytes(so),
        LOGO: buf.getvalue(),
        'classes.dex': bytes(dex),
    }

    # ----------------------------------------------------------------
    # Remonta o ZIP/APK preservando ordem, alinhamento e entradas STORED
    # ----------------------------------------------------------------
    raw = open(SRC, 'rb')
    body = io.BytesIO()
    central_dir = []
    for entry in z.infolist():
        name = entry.filename
        if name.startswith('META-INF/') and (
            name == 'META-INF/MANIFEST.MF'
            or name.endswith(('.SF', '.RSA', '.DSA', '.EC'))
        ):
            continue  # remove a assinatura antiga
        method = entry.compress_type
        if name in replacements:
            data_new = replacements[name]
            crc = zlib.crc32(data_new)
            uncompressed_size = len(data_new)
            if method == zipfile.ZIP_DEFLATED:
                c = zlib.compressobj(9, zlib.DEFLATED, -15)
                data = c.compress(data_new) + c.flush()
            else:
                data = data_new
        else:
            raw.seek(entry.header_offset)
            local_header = raw.read(30)
            name_len, extra_len = struct.unpack('<HH', local_header[26:30])
            raw.seek(name_len + extra_len, 1)
            data = raw.read(entry.compress_size)
            crc = entry.CRC
            uncompressed_size = entry.file_size

        name_bytes = name.encode()
        offset = body.tell()
        extra = b''
        if method == zipfile.ZIP_STORED:
            alignment = 16384 if name.endswith('.so') else 4
            extra = b'\x00' * ((-(offset + 30 + len(name_bytes))) % alignment)
        flags = entry.flag_bits & 0x800  # mantém UTF-8 flag se já existia

        body.write(struct.pack(
            '<IHHHHHIIIHH', 0x04034b50, 20, flags, method, 0x0821, 0x0221,
            crc, len(data), uncompressed_size, len(name_bytes), len(extra)
        ) + name_bytes + extra + data)

        central_dir.append(struct.pack(
            '<IHHHHHHIIIHHHHHII', 0x02014b50, 20, 20, flags, method, 0x0821,
            0x0221, crc, len(data), uncompressed_size, len(name_bytes),
            0, 0, 0, 0, 0, offset
        ) + name_bytes)

    body_bytes = body.getvalue()
    cd_bytes = b''.join(central_dir)

    def eocd(cd_offset):
        return struct.pack(
            '<IHHHHIIH', 0x06054b50, 0, 0, len(central_dir), len(central_dir),
            len(cd_bytes), cd_offset, 0)

    # ----------------------------------------------------------------
    # Assinatura APK Signature Scheme v2 (chave nova, gerada na hora)
    # ----------------------------------------------------------------
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'NEXUS OMEGA X')])
    now = datetime.datetime(2026, 1, 1)
    cert = (x509.CertificateBuilder()
            .subject_name(subject).issuer_name(subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now)
            .not_valid_after(now.replace(year=2056))
            .sign(key, hashes.SHA256()))

    chunk_digests = []
    for section in (body_bytes, cd_bytes, eocd(len(body_bytes))):
        for i in range(0, len(section), 1 << 20):
            piece = section[i:i + (1 << 20)]
            chunk_digests.append(hashlib.sha256(
                b'\xa5' + struct.pack('<I', len(piece)) + piece).digest())
    top_digest = hashlib.sha256(
        b'\x5a' + struct.pack('<I', len(chunk_digests)) + b''.join(chunk_digests)
    ).digest()

    def lp(b):
        return struct.pack('<I', len(b)) + b

    signed_data = (lp(lp(struct.pack('<I', 0x103) + lp(top_digest)))
                   + lp(lp(cert.public_bytes(S.Encoding.DER))) + lp(b''))
    signature = key.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
    pubkey = key.public_key().public_bytes(
        S.Encoding.DER, S.PublicFormat.SubjectPublicKeyInfo)
    signer_block = (lp(signed_data)
                     + lp(lp(struct.pack('<I', 0x103) + lp(signature)))
                     + lp(pubkey))
    value = lp(lp(signer_block))
    id_value_pair = struct.pack('<QI', len(value) + 4, 0x7109871a) + value
    block_size = len(id_value_pair) + 24
    sig_block = (struct.pack('<Q', block_size) + id_value_pair
                 + struct.pack('<Q', block_size) + b'APK Sig Block 42')

    with open(OUT, 'wb') as f:
        f.write(body_bytes + sig_block + cd_bytes
                + eocd(len(body_bytes) + len(sig_block)))

    key.public_key().verify(signature, signed_data,
                             padding.PKCS1v15(), hashes.SHA256())

    test = zipfile.ZipFile(OUT)
    assert test.testzip() is None, 'ZIP corrompido!'
    print(f'[ok] APK gerado e assinado: {OUT} '
          f'({os.path.getsize(OUT) / 1e6:.1f} MB, {len(test.namelist())} arquivos)')

if __name__ == '__main__':
    main()

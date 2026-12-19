"""Encode AOT3 archive entries without a compiled crypto dependency.

The AOT3 Mod Loader and Game State read these entries with AES-256-CBC and a
small tail transform.  The runtime embeds a Python without cryptography, so
this module keeps the encrypting half next to the converter.  It is tested
against the previously used cryptography implementation before release.
"""


def _tables():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= (q << 1) & 0xFF
        q ^= (q << 2) & 0xFF
        q ^= (q << 4) & 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q
        for n in (1, 2, 3, 4):
            x ^= ((q << n) | (q >> (8 - n))) & 0xFF
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    return sbox


SBOX = _tables()


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


MUL = {n: [_mul(a, n) for a in range(256)] for n in (2, 3)}


def expand_key(key):
    if len(key) != 32:
        raise ValueError("AES-256 needs a 32 byte key")
    w = [list(key[i:i + 4]) for i in range(0, 32, 4)]
    rcon = 1
    for i in range(8, 60):
        t = list(w[i - 1])
        if i % 8 == 0:
            t = t[1:] + t[:1]
            t = [SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        elif i % 8 == 4:
            t = [SBOX[b] for b in t]
        w.append([a ^ b for a, b in zip(w[i - 8], t)])
    return [sum(w[4 * r:4 * r + 4], []) for r in range(15)]


def encrypt_block(block, rks):
    s = [b ^ k for b, k in zip(block, rks[0])]
    for rnd in range(1, 15):
        s = [SBOX[b] for b in s]
        t = [0] * 16
        for r in range(4):
            for c in range(4):
                t[r + 4 * c] = s[r + 4 * ((c + r) % 4)]
        if rnd != 14:
            m2, m3 = MUL[2], MUL[3]
            out = []
            for c in range(4):
                a0, a1, a2, a3 = t[4 * c:4 * c + 4]
                out += [m2[a0] ^ m3[a1] ^ a2 ^ a3,
                        a0 ^ m2[a1] ^ m3[a2] ^ a3,
                        a0 ^ a1 ^ m2[a2] ^ m3[a3],
                        m3[a0] ^ a1 ^ a2 ^ m2[a3]]
            t = out
        s = [a ^ b for a, b in zip(t, rks[rnd])]
    return bytes(s)


def cbc_encrypt(data, key, iv):
    """AES-256-CBC of whole 16 byte blocks (the trailing partial block is left)."""
    rks = expand_key(key)
    out, prev = bytearray(), bytes(iv)
    for i in range(0, len(data) // 16 * 16, 16):
        block = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        prev = encrypt_block(block, rks)
        out += prev
    return bytes(out)


def encrypt_entry(plain, crypto):
    """The stored archive entry bytes for plaintext. crypto is (key, iv, tail)."""
    key, iv, tail = crypto
    split = len(plain) & ~15
    out = bytearray(cbc_encrypt(plain[:split], key, iv))
    last = out[-16:] if split else iv
    previous = last[0]
    for i, char in enumerate(plain[split:]):
        previous = char ^ tail[(previous % 19) * 16 + i] ^ last[i]
        out.append(previous)
    return bytes(out)

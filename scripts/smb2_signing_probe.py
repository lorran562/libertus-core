#!/usr/bin/env python3
"""
smb2_signing_probe.py — lê o bit de signing direto do SMB2 NEGOTIATE Response.

Existe porque `nmap --script smb2-security-mode` responde a pergunta em uma linha
("Message signing enabled but not required"), mas esconde o mecanismo:
o veredito vem de DOIS bits do campo SecurityMode (offset 2 do corpo da resposta),
lidos por `smb2.lua negotiate_v2()`. Este script fala o mesmo protocolo em ~80
linhas de stdlib, sem NSE, sem dependência — útil quando não há nmap no alvo/pivô
(webshell, container sem nmap, Python puro) e para provar o que o NSE faz.

Uso:
    python3 smb2_signing_probe.py 172.28.77.12
    python3 smb2_signing_probe.py 172.28.77.12 445
    python3 smb2_signing_probe.py --self-test

Só faz NEGOTIATE (sem autenticar, sem sessão, sem tocar em share) — é um
handshake de leitura. Ainda assim: só rode em alvo autorizado.

Referência: MS-SMB2 2.2.3 (request) / 2.2.4 (response) / 3.3.5.4 (server handling).
"""
import socket
import struct
import sys

DIALECTS = [0x0202, 0x0210, 0x0300, 0x0302, 0x0311]
DIALECT_NAMES = {0x0202: "2.0.2", 0x0210: "2.1", 0x0300: "3.0",
                 0x0302: "3.0.2", 0x0311: "3.1.1"}
# MS-SMB2 2.2.4 SecurityMode
SIGNING_ENABLED = 0x0001
SIGNING_REQUIRED = 0x0002
STATUS_NAMES = {
    0x00000000: "STATUS_SUCCESS",
    0xC0000002: "STATUS_NOT_IMPLEMENTED",
    0xC00000BB: "STATUS_NOT_SUPPORTED",
    0xC0000022: "STATUS_ACCESS_DENIED",
    0xC000000D: "STATUS_INVALID_PARAMETER",
}


def build_negotiate(security_mode=0x0001, include_311_contexts=True):
    """SMB2 NEGOTIATE Request (2.2.3). Cliente default: SIGNING_ENABLED=1.

    Nota do spec: o servidor DEVE ignorar o bit ENABLED vindo do cliente
    (só o bit REQUIRED do cliente liga Connection.ShouldSign). O que interessa
    para relay é o SecurityMode da RESPOSTA (config do servidor).
    """
    dialects = list(DIALECTS)
    header = (b"\xfeSMB" + struct.pack("<H", 64) + struct.pack("<H", 1)
              + struct.pack("<I", 0) + struct.pack("<H", 0)
              + struct.pack("<H", 1) + struct.pack("<I", 0)
              + struct.pack("<I", 0) + struct.pack("<Q", 0)
              + struct.pack("<I", 0) + struct.pack("<I", 0)
              + struct.pack("<Q", 0) + b"\x00" * 16)
    assert len(header) == 64

    is_311 = 0x0311 in dialects
    # fixed part até ClientGuid: StructureSize(2) DialectCount(2) SecurityMode(2)
    # Reserved(2) Capabilities(4) ClientGuid(16) = 28 bytes
    fixed = struct.pack("<HHHHI", 36, len(dialects), security_mode, 0, 0)
    fixed += b"1234567890123456"  # ClientGuid
    dialects_blob = b"".join(struct.pack("<H", d) for d in dialects)

    if is_311 and include_311_contexts:
        # 3.1.1 exige negotiate contexts. nmap smb2.lua manda 2:
        # ENCRYPTION_CAPABILITIES (0x0002) e PREAUTH_INTEGRITY_CAPABILITIES (0x0001).
        # Depois dos dialects: 4 bytes offset + 2 count + 2 reserved, então
        # o offset NÃO pode ser escrito antes de saber o tamanho do bloco.
        so_far = 64 + len(fixed) + 8 + len(dialects_blob)
        pad = (8 - so_far % 8) % 8
        ctx_offset = so_far + pad

        enc_data = struct.pack("<HHH", 2, 0x0002, 0x0001)  # AES-GCM, AES-CCM
        ctx = struct.pack("<HHI", 0x0002, len(enc_data), 0) + enc_data
        ctx += b"\x00" * ((8 - (ctx_offset + len(ctx)) % 8) % 8)
        pre_data = struct.pack("<HHH", 1, 32, 0x0001) + b"\x00" * 32
        ctx += struct.pack("<HHI", 0x0001, len(pre_data), 0) + pre_data

        body = fixed + struct.pack("<IHH", ctx_offset, 2, 0)
        body += dialects_blob + b"\x00" * pad + ctx
    else:
        body = fixed + struct.pack("<Q", 0)  # ClientStartTime
        body += dialects_blob

    return header + body


def parse_negotiate_response(pkt):
    """Devolve dict com dialect, security_mode, status e bits decodificados."""
    if len(pkt) < 64 + 2:
        return {"error": "resposta curta (%d bytes)" % len(pkt)}
    if pkt[:4] != b"\xfeSMB":
        return {"error": "não é SMB2 (protocol id %r) — servidor SMB1-only ou lixo" % pkt[:4]}
    status = struct.unpack_from("<I", pkt, 8)[0]
    command = struct.unpack_from("<H", pkt, 12)[0]
    if command != 0:
        return {"error": "command inesperado %d (esperava NEGOTIATE=0)" % command}
    if status != 0:
        return {"status": status, "status_name": STATUS_NAMES.get(status, hex(status)),
                "error": "servidor recusou NEGOTIATE: %s" % STATUS_NAMES.get(status, hex(status))}
    structure_size, sec_mode, dialect, ctx_count = struct.unpack_from("<HHHH", pkt, 64)
    if structure_size != 65:
        return {"error": "StructureSize=%d (esperado 65)" % structure_size}
    caps = struct.unpack_from("<I", pkt, 64 + 8 + 16)[0]
    return {
        "status": 0,
        "security_mode": sec_mode,
        "dialect": dialect,
        "dialect_name": DIALECT_NAMES.get(dialect, hex(dialect)),
        "capabilities": caps,
        "negotiate_context_count": ctx_count,
    }


def verdict(security_mode):
    """Mesma decisão do smb2-security-mode.nse, mas nomeada pelo ângulo de relay."""
    en = bool(security_mode & SIGNING_ENABLED)
    req = bool(security_mode & SIGNING_REQUIRED)
    if en and req:
        return "signing REQUIRED — relay SMB para este servidor falha (servidor rejeita pacote não assinado)"
    if en and not req:
        return "signing ENABLED mas NÃO required — relayável (cliente e servidor aceitam sessão sem assinar)"
    if not en and not req:
        return "signing DESLIGADO — relayável (mais fácil ainda: nem negocia signing)"
    return "signing REQUIRED com enabled=0 (estado inválido pelo spec; tratar como required)"


def probe(host, port=445, timeout=4.0, **kw):
    req = build_negotiate(**kw)
    with socket.create_connection((host, port), timeout=timeout) as s:
        s.sendall(struct.pack(">I", len(req)) + req)
        hdr = s.recv(4)
        if len(hdr) < 4:
            return {"error": "conexão fechada antes de responder"}
        n = struct.unpack(">I", hdr)[0]
        buf = b""
        while len(buf) < n:
            chunk = s.recv(n - len(buf))
            if not chunk:
                break
            buf += chunk
    res = parse_negotiate_response(buf)
    if "security_mode" in res:
        res["verdict"] = verdict(res["security_mode"])
    return res


def self_test():
    ok = True
    for bits, expected in [(0, "DESLIGADO"), (1, "ENABLED"), (2, "REQUIRED"),
                           (3, "REQUIRED")]:
        v = verdict(bits)
        got = ("DESLIGADO" if "DESLIGADO" in v else
               "REQUIRED" if "REQUIRED" in v else "ENABLED")
        print("verdict(0x%02x) -> %s" % (bits, v))
        ok &= got == expected
    # roundtrip do parser com um pacote sintético (não é medção de servidor real)
    fake = bytearray(64 + 64)
    fake[0:4] = b"\xfeSMB"
    struct.pack_into("<I", fake, 8, 0)
    struct.pack_into("<H", fake, 12, 0)
    struct.pack_into("<HHHH", fake, 64, 65, 0x0001, 0x0311, 2)
    parsed = parse_negotiate_response(bytes(fake))
    print("parse sintético:", parsed)
    ok &= parsed.get("security_mode") == 1 and parsed.get("dialect_name") == "3.1.1"
    print("self-test:", "OK" if ok else "FALHOU")
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if args[0] == "--self-test":
        return self_test()
    host = args[0]
    port = int(args[1]) if len(args) > 1 else 445
    try:
        res = probe(host, port)
    except Exception as e:  # noqa: BLE001
        print("erro: %s" % e)
        return 2
    if "error" in res:
        print("%s:%d -> %s" % (host, port, res["error"]))
        return 1
    print("%s:%d -> dialect %s | SecurityMode=0x%04x (enabled=%d required=%d) | ctx=%s | caps=0x%08x"
          % (host, port, res["dialect_name"], res["security_mode"],
             res["security_mode"] & 1, (res["security_mode"] >> 1) & 1,
             res.get("negotiate_context_count"), res["capabilities"]))
    print("veredito: %s" % res["verdict"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

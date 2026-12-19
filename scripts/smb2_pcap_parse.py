#!/usr/bin/env python3
"""
Le um pcap e imprime a sequencia SMB/SMB2 por fluxo TCP: comando, status e bit
de assinatura do header. Feito para ler os pcaps do lab de relay (scripts/lab/
relay_probe.sh), sem depender de tshark/scapy.

Uso:
    python3 scripts/smb2_pcap_parse.py lab/pcap/relay_modern.pcap
    python3 scripts/smb2_pcap_parse.py lab/pcap/*.pcap --only-flows
"""
import argparse
import socket
import struct
import sys

SMB2_CMDS = {
    0: "NEGOTIATE", 1: "SESSION_SETUP", 2: "LOGOFF", 3: "TREE_CONNECT",
    4: "TREE_DISCONNECT", 5: "CREATE", 6: "CLOSE", 7: "FLUSH", 8: "READ",
    9: "WRITE", 10: "LOCK", 11: "IOCTL", 12: "CANCEL", 13: "ECHO",
    14: "QUERY_DIRECTORY", 15: "CHANGE_NOTIFY", 16: "QUERY_INFO",
    17: "SET_INFO", 18: "OPLOCK_BREAK",
}
SMB1_CMDS = {
    0x72: "NEGOTIATE", 0x73: "SESSION_SETUP_ANDX", 0x74: "LOGOFF_ANDX",
    0x75: "TREE_CONNECT_ANDX", 0x71: "TREE_DISCONNECT", 0xA2: "NT_CREATE_ANDX",
    0x2F: "ECHO", 0x32: "TRANS2", 0x25: "TRANS", 0x32: "TRANS2",
}
NTSTATUS = {
    0x00000000: "STATUS_SUCCESS",
    0xC0000016: "STATUS_MORE_PROCESSING_REQUIRED",
    0xC0000022: "STATUS_ACCESS_DENIED",
    0xC000006D: "STATUS_LOGON_FAILURE",
    0xC00000CC: "STATUS_BAD_NETWORK_NAME",
    0xC00000BB: "STATUS_NOT_SUPPORTED",
    0xC0000120: "STATUS_CANCELLED",
    0x80000006: "STATUS_NO_MORE_FILES",
}
FLAG_SIGNED = 0x00000008
FLAG_RELATED = 0x00000004


def cstr(b: bytes) -> str:
    return b.split(b"\x00")[0].decode("latin-1", "replace")


def parse_pcap(path: str):
    data = open(path, "rb").read()
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian, ns = "<", False
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian, ns = ">", False
    elif magic == b"\x4d\x3c\xb2\xa1":
        endian, ns = "<", True
    else:
        raise SystemExit(f"formato de pcap nao reconhecido: {magic!r}")
    linktype = struct.unpack(endian + "I", data[20:24])[0]
    off = 24
    while off + 16 <= len(data):
        ts, tus, incl, orig = struct.unpack(endian + "IIII", data[off:off + 16])
        off += 16
        pkt = data[off:off + incl]
        off += incl
        if linktype == 1:  # Ethernet
            if len(pkt) < 14:
                continue
            eth_type = struct.unpack("!H", pkt[12:14])[0]
            p = pkt[14:]
            if eth_type == 0x8100:  # VLAN
                p = pkt[18:]
                eth_type = struct.unpack("!H", pkt[16:18])[0]
            if eth_type != 0x0800:
                continue
        elif linktype == 101:  # raw IP
            p = pkt
        else:
            continue
        if len(p) < 20 or (p[0] >> 4) != 4:
            continue
        ihl = (p[0] & 0xF) * 4
        proto = p[9]
        if proto != 6:
            continue
        tot_len = struct.unpack("!H", p[2:4])[0]
        src = socket.inet_ntoa(p[12:16])
        dst = socket.inet_ntoa(p[16:20])
        tcp = p[ihl:tot_len]
        if len(tcp) < 20:
            continue
        sport, dport, seq = struct.unpack("!HHI", tcp[:8])
        doff = (tcp[12] >> 4) * 4
        flags = tcp[13]
        payload = tcp[doff:]
        yield dict(src=src, dst=dst, sport=sport, dport=dport, seq=seq,
                   flags=flags, payload=payload)


def reassemble(pkts):
    """Devolve {(src,sport,dst,dport): bytes} — stream unidirecional."""
    streams = {}
    for pk in pkts:
        key = (pk["src"], pk["sport"], pk["dst"], pk["dport"])
        streams.setdefault(key, []).append(pk)
    out = {}
    for key, plist in streams.items():
        plist.sort(key=lambda x: x["seq"])
        buf = bytearray()
        next_seq = None
        for pk in plist:
            if not pk["payload"]:
                continue
            if next_seq is None:
                next_seq = pk["seq"]
            if pk["seq"] > next_seq:  # buraco: nao tenta remendar
                buf += b"\x00" * (pk["seq"] - next_seq)
                next_seq = pk["seq"]
            if pk["seq"] < next_seq:  # retransmissao/overlap
                skip = next_seq - pk["seq"]
                if skip >= len(pk["payload"]):
                    continue
                pk_payload = pk["payload"][skip:]
            else:
                pk_payload = pk["payload"]
            buf += pk_payload
            next_seq += len(pk_payload)
        out[key] = bytes(buf)
    return out


def frames_smb(stream: bytes):
    """Corta o stream em frames NetBIOS (4 bytes BE de tamanho)."""
    off = 0
    while off + 4 <= len(stream):
        ln = struct.unpack("!I", stream[off:off + 4])[0]
        if ln == 0 or ln > 0x100000:
            break
        body = stream[off + 4:off + 4 + ln]
        if len(body) < ln:
            break
        yield body
        off += 4 + ln


def describe(body: bytes, src: str, sport: int, dst: str, dport: int) -> str:
    if body[:4] == b"\xfeSMB":
        if len(body) < 64:
            return "SMB2 curto"
        status = struct.unpack("<I", body[8:12])[0]
        cmd = struct.unpack("<H", body[12:14])[0]
        flags = struct.unpack("<I", body[16:20])[0]
        mid = struct.unpack("<Q", body[24:32])[0]
        tid = struct.unpack("<I", body[36:40])[0]
        sid = struct.unpack("<Q", body[40:48])[0]
        name = SMB2_CMDS.get(cmd, f"CMD{cmd}")
        resp = "RESP" if (status != 0 or not (flags & FLAG_SIGNED) or name != "NEGOTIATE") else "REQ"
        st = NTSTATUS.get(status, f"0x{status:08x}")
        sign = "SIGNED" if flags & FLAG_SIGNED else "unsigned"
        return (f"{src}:{sport} -> {dst}:{dport}  SMB2 {name:<14} status={st:<28} "
                f"{sign} mid={mid} tid={tid} sid={sid}")
    if body[:4] == b"\xffSMB":
        cmd = body[4]
        status = struct.unpack("<I", body[5:9])[0]
        flags = body[9]
        flags2 = struct.unpack("<H", body[10:12])[0]
        uid = struct.unpack("<H", body[28:30])[0]
        tid = struct.unpack("<H", body[24:26])[0]
        st = NTSTATUS.get(status, f"0x{status:08x}")
        sign = "SIGNED" if flags2 & 0x0004 else "unsigned"
        return (f"{src}:{sport} -> {dst}:{dport}  SMB1 {SMB1_CMDS.get(cmd, hex(cmd)):<14} "
                f"status={st:<28} {sign} tid={tid} uid={uid}")
    return f"{src}:{sport} -> {dst}:{dport}  (nao-SMB {len(body)}B)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pcaps", nargs="+")
    ap.add_argument("--only-flows", action="store_true", help="so lista os fluxos TCP")
    args = ap.parse_args()
    for path in args.pcaps:
        print(f"=== {path} ===")
        pkts = list(parse_pcap(path))
        streams = reassemble(pkts)
        for key, stream in streams.items():
            src, sport, dst, dport = key
            if args.only_flows:
                print(f"  fluxo {src}:{sport} -> {dst}:{dport}  {len(stream)} bytes")
                continue
            for body in frames_smb(stream):
                print("  " + describe(body, src, sport, dst, dport))
    return 0


if __name__ == "__main__":
    sys.exit(main())

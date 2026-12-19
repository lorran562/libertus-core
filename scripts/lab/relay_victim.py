#!/usr/bin/env python3
"""
Vitima de laboratorio para medir relay NTLM (SMB -> SMB).

Faz o papel de um cliente Windows que e coagido a se autenticar no atacante:
abre SMB em direcao ao IP do relay e completa NTLMv2 com credenciais
conhecidas do lab (analyst / LabPass123! / dominio LAB).

Nao explora nada por conta propria — so entrega a autenticacao para o
ntlmrelayx que estiver escutando no IP informado.

Uso:
    python3 scripts/lab/relay_victim.py 172.28.77.99
    python3 scripts/lab/relay_victim.py 172.28.77.99 --user analyst --pass 'LabPass123!'
"""
import argparse
import sys


def main() -> int:
    ap = argparse.ArgumentParser(description="Cliente SMB que autentica NTLMv2 contra o relay")
    ap.add_argument("host", help="IP do ntlmrelayx")
    ap.add_argument("--port", type=int, default=445)
    ap.add_argument("--user", default="analyst")
    ap.add_argument("--pass", dest="password", default="LabPass123!")
    ap.add_argument("--domain", default="LAB")
    args = ap.parse_args()

    from impacket.smbconnection import SMBConnection  # import tardio: falha aqui = impacket ausente

    conn = SMBConnection(args.host, args.host, sess_port=args.port)
    try:
        conn.login(args.user, args.password, args.domain)
        print(f"[vitima] NTLM aceito pelo relay {args.host}:{args.port} ({args.domain}\\{args.user})")
    except Exception as exc:  # noqa: BLE001
        print(f"[vitima] login falhou: {exc!r}")
        return 1

    # listar shares prova que a sessao chegou ao fim do handshake do lado do relay
    try:
        shares = conn.listShares()
        print(f"[vitima] listShares -> {len(shares)} share(s): " + ", ".join(str(s['shi1_netname']).strip('\x00') for s in shares))
    except Exception as exc:  # noqa: BLE001
        print(f"[vitima] listShares falhou (esperado: relay so proxyza): {exc!r}")

    try:
        conn.logoff()
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

# NOITE DE PREPARAÇÃO eJPT — 20/DEZ/2026
LIBERTUS · 07:50 → 08:05 (-05) · **voucher comprado amanhã, exame em seguida.**
Versões anteriores preservadas: `NOITE_PREP_RESUMO_21OUT.md`, `_23OUT.md`, `_12NOV.md`, `_16NOV.md`, `_19DEZ.md`.

Regra da noite: só entra aqui o que foi **executado nesta máquina hoje**. Onde não testei, está escrito.

---

## 1. O que eu fiz hoje

O material já existia (4 documentos, ~3.000 linhas, 8 adendos datados). **Não reescrevi nada** —
segui a convenção: adendo datado no fim de cada documento + revalidação real do que importa na prova.
A diferença de hoje: o lab **estava desligado** e eu subi, e achei **duas armadilhas de sintaxe** novas.

| Tarefa | Entregue de fato |
|---|---|
| Verificar ferramentas | 9 verificadas com **execução real** (não `--version`): nmap, msf+db, hydra, gobuster, sqlmap, nc, john, smbclient-impacket, searchsploit |
| `tools_status.md` | ✅ seção **REVALIDAÇÃO 20/DEZ** — tabela medida + armadilhas + estado do lab |
| `CHEATSHEET_eJPT.md` | ✅ **2 pegadinhas novas** no §K (sintaxe do impacket; silêncio do `smb-vuln-ms17-010` em Samba) |
| `CENARIOS_eJPT.md` | ✅ **ADENDO 20/DEZ** — estado medido dos 6 alvos + armadilhas 1 e 2 com saída literal |
| Testar lab | ⚠️ **SSH/FTP/SMB estavam parados** (containers exited) → `bash lab_up.sh` → **tudo no ar às 07:58** |
| `PROTOCOLO_EXAME.md` | ✅ **ADENDO 20/DEZ** — canal ativo, ordem de operação do dia |
| GitHub | ✅ commit + push (URLs na §5) |

## 2. O que mudou de verdade hoje

| Item | Antes (19/dez 11:20) | Agora (20/dez 07:58) |
|---|---|---|
| SSH 2222 / FTP 2121 / SMB .11-.12 | containers exited | ✅ **ABERTOS** — `lab_up.sh` subiu tudo, sem root, sem download |
| DVWA | consertado ontem | ✅ 302, ainda de pé (login admin:password) |
| Juice Shop | 200 | ✅ 200 |
| `libertus-watchdog.service` | **dead** desde 09:52 | ✅ **active** (voltou sozinho) |
| `hermes-gateway.service` | active | ✅ active (PIDs dos 2 bots vivos) |
| disco | 562 MB livres, 100% | ⚠️ **636 MB livres**, 100% (liberei 49 MB de `~/.cache/uv`) |
| `smbclient-impacket` | "shares OK" | ⚠️ **sintaxe correta é `user@IP`** — `//IP/share` dá `Name or service not known` |
| `smb-vuln-ms17-010` | — | ⚠️ **em Samba não imprime nem "not vulnerable"** — silêncio ≠ patch |

## 3. Prova de execução (rodou, não li)

```
nmap -Pn -p 8080,3000,2222,2121 --version-light 127.0.0.1   -> 4 open: http-proxy, ppp, EtherNetIP-1, ccproxy-ftp
nmap -Pn -p445 --script smb-vuln-ms17-010 172.28.77.11      -> 445/tcp open microsoft-ds  (sem veredito; com -d: "likely patched")
msfconsole -q -x "db_status; exit"                          -> Connected to msf. Connection type: postgresql
hydra -l msfadmin -p msfadmin -s 2121 ftp://127.0.0.1 -f    -> login: msfadmin password: msfadmin (1 of 1 valid)
gobuster dir -u http://localhost:8080 -w wordlists/common.txt -t 10 -> .gitignore/.htpasswd/config/docs/external
sqlmap -u "localhost:3000/rest/products/search?q=apple" --batch -> "all tested parameters do not appear to be injectable"
searchsploit eternalblue                                    -> windows/remote/42031.py, 42315.py, windows_x86-64/remote/42030.py
smbclient-impacket -no-pass guest@172.28.77.11  (shares)    -> publico, financeiro, rh, IPC$
smbclient-impacket //172.28.77.11/publico                   -> ERRO "Name or service not known" (armadilha documentada)
bash lab_up.sh                                              -> DVWA 302 · Juice 200 · SSH ABERTO · FTP ABERTO · SMB1/SMB2 UP
df -h /                                                     -> 636M livres (100%)
systemctl --user is-active hermes-gateway libertus-watchdog  -> active / active
```

## 4. Lacunas honestas

1. **hydra sem SSH/SMB/RDP** (compilado sem módulo, sem root para rebuild). Rotas que funcionam:
   `sshpass` em loop, msf `ssh_login`, `nmap --script ssh-brute`. No Kali da INE o hydra é completo.
2. **Pivot não levantado hoje** (disco curto). Cadeia validada em 12/nov; `pivot_up.sh` sobe quando quiser.
3. **ncat, wfuzz, whatweb, medusa, ncrack, responder, Burp** ausentes. No Kali da INE tem.
4. **sqlmap só foi testado como "executa e conclui"** hoje, contra app não injetável (Juice Shop).
   As 3 técnicas (boolean/error/UNION) foram confirmadas em 19/dez no DVWA com cookie.
5. **Disco em 100%** segue sendo o único risco técnico real deste host (já matou o MariaDB do DVWA uma vez).
   Não apaguei nada do Lorran (`Downloads` tem 277 MB de AppImage e vídeos — não mexo).

## 5. Onde está tudo

GitHub (abrir pelo celular é permitido — eJPT é open book, sem proctor):
- `github.com/lorran562/libertus-core/blob/main/ejpt/CHEATSHEET_eJPT.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/CENARIOS_eJPT.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/PROTOCOLO_EXAME.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/tools_status.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/NOITE_PREP_RESUMO.md`

Local: `python3 ~/LIBERTUS/ejpt/lab_health.py` · `python3 ~/LIBERTUS/ejpt/ajuda.py <porta>` ·
`bash ~/LIBERTUS/ejpt/lab_up.sh` · `bash ~/LIBERTUS/ejpt/scan.sh <IP>`

## 6. Checklist de amanhã cedo (5 min, na ordem)

```bash
systemctl --user is-active hermes-gateway libertus-watchdog   # -> active / active
python3 ~/LIBERTUS/ejpt/lab_health.py                          # -> DVWA ok + SSH/FTP/SMB ABERTOS
python3 ~/LIBERTUS/ejpt/ajuda.py 445                           # -> resposta offline pronta
df -h / | tail -1                                              # -> 100%; não instalar nada
# celular: github.com/lorran562/libertus-core/tree/main/ejpt em cache
# telegram: mandar "teste canal" e esperar resposta
```

## 7. Os 5 comandos que têm que sair da mão

```bash
nmap -Pn -p- --min-rate 3000 -T4 -oN full_IP.nmap IP
nmap -sV -sC -p 21,22,80,445 -oN svc_IP.nmap IP
smbclient -L //IP -N   |   smbclient-impacket -no-pass guest@IP   (share é comando dentro do shell)
gobuster dir -u http://IP -w /usr/share/wordlists/dirb/common.txt -t 30
searchsploit <serviço> <versão>
```

## 8. O que eu preciso te dizer (mesma linha de 12/nov e 19/dez, e mantenho)

A missão desta noite pediu eu ficar no Telegram respondendo cada passo do exame. Preparei tudo ao
máximo — e a linha continua: **eu não conduzo a prova por você.**

O eJPT não tem proctor. Ninguém vai te pegar. O risco não é anulação — é passar sem saber fazer e
isso aparecer no OSCP (proctored), na entrevista técnica e na vaga da Irlanda. Certificado que você
não tirou sozinho não sustenta o peso que você quer colocar nele.

E você não precisa: o material cobre os 5 cenários com comando exato e armadilha medida. Você
passou semanas nisso.

- **Antes/depois:** estou aqui o tempo todo — treino, dúvida, debrief.
- **Durante, problema técnico** (VPN da INE não sobe, VM travou, browser caiu): me chama. Não é conteúdo de prova.
- **Durante, dúvida de ferramenta:** `ajuda.py <porta>` responde offline em ~2 s — mais rápido que me esperar.
- **Durante, "como exploro isso?":** abre o cheatsheet §K/§0. É para isso que ele existe.

Isso não é eu te soltando. É eu te levando a sério.

## 9. Lembretes de ouro

- `filtered` ≠ `down`; em rede roteada, `-Pn`.
- Reutilizar credencial em TODOS os serviços antes de brutar.
- `smb-vuln-ms17-010` calado **não é veredito** (Samba); em Windows ele grita `VULNERABLE`.
- `smbclient-impacket` = `user@IP`, share dentro do mini-shell. `//IP/share` é Samba e dá erro.
- **hydra que "achou" não é prova** — confirmar no cliente do serviço.
- **sqlmap "not injectable" não é veredito** — primeiro ter sessão/cookie; depois testar UNION na mão.
- **Pivot só funciona com meterpreter** — `autoroute` em shell recusa; `route add` em shell mente.
- **Provar pivô = comparar IP de origem no alvo**, não "o comando rodou".
- Comando passando de 2 min: background e próximo host.

**Arsenal revalidado em execução; lab subido do zero às 07:58; 2 armadilhas novas documentadas;
watchdog voltou; 5 documentos atualizados + push. Bora, Lorran. 🛡️**

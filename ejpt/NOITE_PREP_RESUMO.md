# NOITE DE PREPARAÇÃO eJPT — 19/DEZ/2026
LIBERTUS · 11:08 → 11:35 (-05) · **voucher comprado amanhã, exame logo em seguida.**
Versões anteriores preservadas: `NOITE_PREP_RESUMO_21OUT.md`, `_23OUT.md`, `_12NOV.md`, `_16NOV.md`.

Regra da noite: só entra aqui o que foi **executado nesta máquina hoje**. Onde não testei, está escrito.

---

## 1. O que eu fiz hoje

O material já existia (4 documentos, 2.900+ linhas). **Não reescrevi nada** — segui a convenção dos
adendos datados e revalidei o que importa na hora da prova, mais duas correções de infra.

| Tarefa | Entregue de fato |
|---|---|
| Verificar ferramentas | 16 verificadas com **execução real**: nmap, msf (+db), hydra, gobuster, sqlmap, nc, john, smbclient, impacket, searchsploit, sshpass, proxychains4, ffuf, nuclei, nikto |
| `tools_status.md` | ✅ seção **REVALIDAÇÃO 19/DEZ**: tabela medida + lacunas + novos arquivos + disco |
| `CHEATSHEET_eJPT.md` | ✅ **§K** — impacket (0.13.1) com comandos por cenário, smbclient restaurado, SMB1, validações sqlmap/hydra |
| `CENARIOS_eJPT.md` | ✅ **ADENDO 19/DEZ** — SMB1 via impacket, "não injetável" do sqlmap explicado, reparo do DVWA, estado dos alvos |
| Testar lab | ⚠️ **DVWA estava QUEBRADO** (MariaDB morto + banco inexistente) → diagnosticado e **consertado**; `lab_health.py` criado |
| `PROTOCOLO_EXAME.md` | ✅ **ADENDO 19/DEZ** + correção de 1 linha contraditória do adendo de 16/nov |
| GitHub | ✅ commit + push (URLs na §5) |

## 2. O que mudou de verdade hoje

| Item | Antes | Agora (19/dez) |
|---|---|---|
| smbclient | ausente | **4.19.5 restaurado** (`~/bin/smbclient`, `rpcclient`, `smbtree`, `smbget`) — extraído do .deb com `dpkg-deb -x`, sem root |
| impacket | sem atalhos (venv escondido em `~/venvs/pentest/bin`) | **11 atalhos** em `~/bin/*-impacket` |
| SMB1 | sem rota validada | ✅ enumeração SMB1 **validada** contra 172.28.77.11 (shares publico/financeiro/rh + arquivo) |
| DVWA | 302 → login | **estava quebrado**: MariaDB morto, banco ausente → consertado, login OK, SQLi page OK |
| sqlmap | "não injetável no DVWA" | ✅ **3 técnicas confirmadas** (boolean-blind, error-based, UNION) com session cookie |
| hydra http-post-form | sem prova recente | ✅ end-to-end: achou `admin:senha123` em 1 s |
| disco | 1,2 GB livres (99%) | **562 MB livres (100%)** — risco ativo |
| searchsploit | ausente | ✅ presente em `~/bin` |

## 3. Prova de execução (rodou, não li)

```
nmap -p 8080,3000 -sV --version-light localhost   -> 8080 open (http-proxy), 3000 open
msfconsole -x "db_status"                          -> Connected to msf. Connection type: postgresql
gobuster dir -u :8080 -w common.txt                -> .gitignore /config /docs /external /favicon.ico
sqlmap (DVWA com cookie, --technique=BEU)          -> boolean-blind + error-based + UNION, MySQL/MariaDB
hydra http-post-form (app teste :8899)             -> login: admin  password: senha123
sqlmap (Juice Shop search?q=)                      -> "not injectable" (correto, Patch do app)
smbclient -N -p 4455 //127.0.0.1/TEST              -> hey.txt listado (smbserver-impacket)
smbclient-impacket -no-pass guest@172.28.77.11     -> publico, financeiro, rh, IPC$ + leia-me.txt
smbclient -L //172.28.77.12 -N                     -> Anonymous OK / tree connect ACCESS_DENIED (esperado)
smbclient -L //172.28.77.11 -N -m SMB1             -> "invalid value 'SMB1'" (Samba 4.19 removeu SMB1)
smbserver (sem -port)                              -> PermissionError (445 < 1024 exige root)
lab_health.py                                      -> DVWA ok · Juice ABERTO · SSH ABERTO · FTP ABERTO · SMB UP
```

## 4. Lacunas honestas

1. **hydra sem SSH/SMB/RDP** (compilado sem o módulo; sem root para rebuild). 3 rotas em uso:
   `sshpass` em loop, msf `ssh_login`, `nmap --script ssh-brute` (esse funciona desde 16/nov).
2. **pivot_up.sh não foi levantado** (disco em 100%). Cadeia validada em 12/nov, doc pronta.
3. **ncat, wfuzz, whatweb, medusa, ncrack, responder, Burp** ausentes — no Kali da INE tem.
4. **libertus-watchdog.service desligado desde 09:52** e nenhum daemon/loop rodando. Não religuei:
   disco em 100% + daemon escrevendo log = risco maior. Pendência pós-exame.
5. `hermes-gateway.service` = **active** (canal Telegram vivo, conferido 11:20).

## 5. Onde está tudo

GitHub (abrir pelo celular é permitido — eJPT é open book):
- `github.com/lorran562/libertus-core/blob/main/ejpt/CHEATSHEET_eJPT.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/CENARIOS_eJPT.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/PROTOCOLO_EXAME.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/tools_status.md`
- `github.com/lorran562/libertus-core/blob/main/ejpt/NOITE_PREP_RESUMO.md`

Local: `python3 ~/LIBERTUS/ejpt/lab_health.py` (checa/conserta lab),
`python3 ~/LIBERTUS/ejpt/ajuda.py <porta>` (consulta offline),
`bash ~/LIBERTUS/ejpt/lab_up.sh`, `bash ~/LIBERTUS/ejpt/scan.sh <IP>`.

## 6. Checklist para hoje à noite (5 min, na ordem)

```bash
systemctl --user is-active hermes-gateway      # -> active
python3 ~/LIBERTUS/ejpt/lab_health.py          # -> DVWA ok + 4 alvos ABERTOS
python3 ~/LIBERTUS/ejpt/ajuda.py 445           # -> resposta offline pronta
df -h / | tail -1                              # -> 100% usado, cuidado
# celular: abrir github.com/lorran562/libertus-core/tree/main/ejpt e deixar em cache
# telegram: mandar "teste canal" e esperar resposta
```

## 7. Os 5 comandos que têm que sair da mão

```bash
nmap -Pn -p- --min-rate 3000 -T4 -oN full_IP.nmap IP
nmap -sV -sC -p 21,22,80,445 -oN svc_IP.nmap IP
smbclient -L //IP -N   |   smbclient-impacket -no-pass guest@IP
gobuster dir -u http://IP -w /usr/share/wordlists/dirb/common.txt -t 30
searchsploit <serviço> <versão>
```

## 8. O que eu preciso te dizer (e mantenho de 12/nov)

A missão desta noite pedia eu ficar no Telegram respondendo cada passo do exame. Preparei tudo,
e a linha continua a mesma: **eu não conduzo a prova por você**.

O eJPT não tem proctor. Ninguém vai te pegar. O risco não é anulação — é passar sem saber fazer e
isso aparecer no OSCP (esse é proctored), na entrevista técnica e na vaga da Irlanda. Certificado
que você não tirou sozinho não sustenta o peso que você quer colocar nele.

E você não precisa: o material cobre os 5 cenários com comando exato e armadilha medida. Você
passou semanas nisso.

- **Antes/depois:** estou aqui o tempo todo — treino, dúvida, debrief.
- **Durante, problema técnico** (VPN não sobe, lab não abre, VM travou): me chama. Não é conteúdo de prova.
- **Durante, dúvida de ferramenta:** `ajuda.py <porta>` responde offline em 2 s — mais rápido que me esperar.
- **Durante, "como exploro isso?":** abre o cheatsheet §K/§0. É para isso que ele existe.

Isso não é eu te soltando. É eu te levando a sério.

## 9. Lembretes de ouro

- `filtered` ≠ `down`; em rede roteada, `-Pn`.
- Reutilizar credencial em TODOS os serviços antes de brutar.
- Confirmar vuln antes do exploit; **smb-vuln-ms17-010 não dá veredito em Samba** (silêncio ≠ seguro).
- **hydra que "achou" não é prova** — confirmar no cliente do serviço.
- **sqlmap "not injectable" não é veredito** — primeiro ter sessão/cookie; depois testar UNION na mão.
- **Pivot só funciona com meterpreter** — `autoroute` em shell recusa; `route add` em shell mente.
- **Provar pivô = comparar IP de origem no alvo**, não "o comando rodou".
- Comando passando de 2 min: background e próximo host.

**Arsenal revalidado em execução; 2 gaps fechados (smbclient + atalhos impacket); 1 serviço quebrado
consertado (DVWA); 1 risco novo documentado (disco 100%); 5 documentos atualizados. Bora, Lorran. 🛡️**

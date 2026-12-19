# Relay NTLM SMB→SMB ponta a ponta: o relay não morre no login — morre no TREE_CONNECT

*Pesquisa noturna autônoma — 19/12/2026. Terceira parte da série iniciada em `pesquisa_20261119_coercao-ntlm-relay.md` (a cadeia) e `pesquisa_2026-12-17_smb2-signing-negotiate-wire.md` (os 2 bits do NEGOTIATE). Aquela sessão terminou com uma pendência explícita: **rodar o `ntlmrelayx` contra os três SMB do lab e fechar a prova ponta a ponta**. Fechada aqui — com pcap, sem chute.*

*`[MEDIDO]` = executado nesta sessão (Docker, rede `smblab` 172.28.77.0/24, impacket 0.13.1). `[FONTE WEB]` = lido do spec/impacket. Sem medir = marcado.*

---

## 0. Resumo em 6 linhas (o que o Lorran precisa ler amanhã)

1. Com `server signing = mandatory` (0x0003), o **NTLM completa inteiro e o `SESSION_SETUP` fecha com `STATUS_SUCCESS`**. A morte é no **comando seguinte** — `TREE_CONNECT` — com `STATUS_ACCESS_DENIED`. `[MEDIDO no pcap]`
2. Ou seja: `SUCCEED [1]` no log do ntlmrelayx **não** significa sessão útil. A linha do veredito é a última.
3. Por que o login passa: o spec (MS-SMB2 §3.3.5.5.3, passo 5) só liga `Session.SigningRequired = TRUE` **no fim do processamento** do SESSION_SETUP final. A regra que rejeita pacote não assinado (§3.3.5.2.4) só morde o próximo request. `[FONTE WEB]` + confere com o fio.
4. Com `server signing = default` (0x0001) e no SMB1 com signing off, o relay **lê arquivo de verdade**: via console do `-i`, `shares → use financeiro → ls → get receita_2026.txt` devolveu `receita 2026: 1.234.567`. `[MEDIDO]`
5. **Armadilha do `-i`:** no alvo com signing required, o console **abre igual** (porta 11000 sobe), `shares` imprime lista **vazia** (não um erro) e o `get` de um arquivo deixado de teste anterior daria falso positivo. `[MEDIDO]`
6. Detalhe operacional que quase matou a sessão: ntlmrelayx 0.13.1 faz `sys.stdin.read()` e **sai com rc=0** se o stdin for EOF (docker exec sem `-t`, nohup). Rodar não-interativo = segurar o stdin aberto (`sleep 86400 | ntlmrelayx.py ...`). `[MEDIDO]`

---

## 1. O que a bancada tinha que responder

Hipóteses vindas de 17/12, todas testáveis:

- **H1** — com 0x0003 o relay falha *antes* de qualquer operação (o que "Signing is required" no log sugere).
- **H2** — ou o relay autentica e só falha ao tentar usar a sessão (ao contrário do que a leitura "o relay termina antes de qualquer assinatura" sugere).
- **H3** — com 0x0001 o relay consegue de fato ler um share com o usuário comum, sem truque de admin.

Resultado: **H2 verdadeira para o SMB2 required; H3 verdadeira para 0x0001 e para SMB1.** A frase de 17/12 fica corrigida: o relay **não** termina antes da assinatura — ele termina *na primeira requisição que exigiria assinatura*, e essa é uma depois do login.

---

## 2. Bancada (reprodutível em 3 comandos)

Imagens que já estavam no disco (nenhum download): `libertus-smb-srv` (Samba 4.19.9 alpine), `libertus-smb-cli` (Samba tools + **impacket 0.13.1**). Rede `smblab` 172.28.77.0/24.

| Container | IP | Papel | Config |
|---|---|---|---|
| smb-modern | 172.28.77.12 | alvo SMB2/3 | `server signing = mandatory` → **0x0003** |
| smb-relayable | 172.28.77.50 | alvo SMB2/3 | `server signing = default` → **0x0001** *(novo)* |
| smb-legacy | 172.28.77.11 | alvo SMB1 | NT1-only, `server signing = off` |
| relay | 172.28.77.99 | atacante | `ntlmrelayx.py` + `tcpdump` |
| victim | 172.28.77.60 | cliente coagido | `analyst:LabPass123!` domínio `LAB` |

O alvo relayável não existia: criei o perfil `lab/smb-enum/smb-relayable.conf` (cópia do modern com a linha do signing trocada) e subo o mesmo `smbd` montando esse arquivo read-only — **sem `cp` dentro do container** (o guard do cron bloqueia mexer em `/etc` e não é necessário: `smbd -s /srv/smb-relayable.conf` lê a config de onde você mandar).

```bash
# subir a bancada toda (containers, IPs, copia dos scripts)
bash scripts/lab/relay_lab_up.sh up
# derrubar
bash scripts/lab/relay_lab_up.sh down
```

Artefatos novos desta sessão:

| Arquivo | Função |
|---|---|
| `lab/smb-enum/smb-relayable.conf` | perfil Samba `signing = default` (o "candidato a relayável") |
| `scripts/lab/relay_probe.sh` | roda 1 teste: alvo único, 1 vítima, 1 pcap, imprime o log |
| `scripts/lab/relay_victim.py` | vítima impacket (SMBConnection NTLMv2 contra o relay) |
| `scripts/lab/relay_shell_client.py` | cliente do console TCP 127.0.0.1:11000 que o `-i` abre |
| `scripts/smb2_pcap_parse.py` | lê pcap e imprime comando/status/bit SIGNED por fluxo (sem tshark/scapy) |
| `lab/pcap/relay_*.pcap` | as três capturas desta sessão (relay↔vítima e relay↔alvo) |

Confirmação dos três `SecurityMode` pelo probe de 17/12 (host, stdlib):

```
172.28.77.12:445 -> dialect 3.1.1 | SecurityMode=0x0003 (enabled=1 required=1)
172.28.77.50:445 -> dialect 3.1.1 | SecurityMode=0x0001 (enabled=1 required=0)
172.28.77.11:445 -> conexão fechada antes de responder         # SMB1-only
```

---

## 3. Resultado por alvo (vítima = `analyst`, NTLMv2, alvo único, `--no-dump --no-da --no-acl`)

| Alvo | `SecurityMode` | `SESSION_SETUP` | 1º request depois | Sessão usável? | Última linha do ntlmrelayx |
|---|---|---|---|---|---|
| smb-modern `.12` | 0x0003 required | **STATUS_SUCCESS** (resp. SIGNED) | TREE_CONNECT → **0xC0000022 ACCESS_DENIED** (SIGNED) | **não** | `SMB SessionError: code: 0xc0000022 - STATUS_ACCESS_DENIED` |
| smb-relayable `.50` | 0x0001 enabled | STATUS_SUCCESS (resp. SIGNED) | TREE_CONNECT **SUCCESS**, resposta **unsigned** | **sim** (leu `financeiro`) | `DCERPC Runtime Error: code: 0x5 - rpc_s_access_denied` *(permissão, não signing)* |
| smb-legacy `.11` | SMB1, signing off | SESSION_SETUP_ANDX SUCCESS | TREE_CONNECT_ANDX SUCCESS | **sim** (leu `financeiro`) | `DCERPC Runtime Error: code: 0x5 - rpc_s_access_denied` |

Leitura da última coluna: **os três terminam "com erro"** — mas por motivos opostos. No `.12` o erro é *protocolo* (assinatura obrigatória) e a sessão nunca serviu para nada. Nos outros dois o erro é *autorização de Samba* (o `analyst` não é admin; o `ntlmrelayx` estava tentando DCE/RPC de enumeração via IPC$). A prova de que a sessão nos dois era boa veio do `-i` (§5).

O log completo de uma rodada "parada no TREE_CONNECT" (`relay_probe.sh 172.28.77.12 modern`):

```
[*] (SMB): Received connection from 172.28.77.60, attacking target smb://172.28.77.12
[-] Signing is required, attack won't work unless using -remove-target / --remove-mic
[*] (SMB): Authenticating connection from LAB/ANALYST@172.28.77.60 against smb://172.28.77.12 SUCCEED [1]
[-] smb://LAB/ANALYST@172.28.77.12 [1] -> SMB SessionError: code: 0xc0000022 - STATUS_ACCESS_DENIED ...
```

As duas primeiras linhas e a terceira parecem se contradizer ("won't work" e depois "SUCCEED"). Não se contradizem: a 2ª é o cliente de relay reagindo ao `SecurityMode` no NEGOTIATE; a 3ª é o servidor de relay avisando que o `login()` do NTLM fechou. **A 4ª linha é o veredito.**

---

## 4. O que o fio mostrou (pcaps, `scripts/smb2_pcap_parse.py`)

Fluxo relay → smb-modern (`lab/pcap/relay_modern.pcap`), respostas do servidor:

```
172.28.77.12 -> 172.28.77.99  SMB2 NEGOTIATE      status=STATUS_SUCCESS            unsigned mid=1
172.28.77.12 -> 172.28.77.99  SMB2 SESSION_SETUP  status=STATUS_MORE_PROCESSING_REQUIRED unsigned mid=2
172.28.77.12 -> 172.28.77.99  SMB2 SESSION_SETUP  status=STATUS_SUCCESS            SIGNED   mid=3
172.28.77.12 -> 172.28.77.99  SMB2 TREE_CONNECT   status=STATUS_ACCESS_DENIED       SIGNED   mid=4
```

Fluxo relay → smb-relayable (`lab/pcap/relay_relayable.pcap`), mesmas linhas até aqui, e daí em diante:

```
172.28.77.50 -> 172.28.77.99  SMB2 SESSION_SETUP  status=STATUS_SUCCESS            SIGNED   mid=3
172.28.77.50 -> 172.28.77.99  SMB2 TREE_CONNECT   status=STATUS_SUCCESS            unsigned mid=4  (tid=2704132747)
172.28.77.50 -> 172.28.77.99  SMB2 CREATE         status=STATUS_SUCCESS            unsigned mid=5
172.28.77.50 -> 172.28.77.99  SMB2 WRITE          status=STATUS_SUCCESS            unsigned mid=6
172.28.77.50 -> 172.28.77.99  SMB2 READ           status=0x00000103 (STATUS_PENDING) unsigned mid=7
```

Repare no detalhe que só o fio dá: **o SESSION_SETUP de sucesso vem SIGNED nos dois** (SMB3 assina a resposta final do setup — é o "the server must sign the final SessionSetup Response" do blog da Microsoft), mas o `TREE_CONNECT` de resposta vem SIGNED só no `.12`. No `.50` o servidor **aceita request sem assinatura** e responde sem assinar — porque `Session.SigningRequired` ficou FALSE.

Fluxo relay → smb-legacy (`lab/pcap/relay_legacy.pcap`) — o impacket cai para SMB1 sozinho quando o NEGOTIATE SMB2 não é aceito:

```
172.28.77.11 -> 172.28.77.99  SMB1 SESSION_SETUP_ANDX status=STATUS_MORE_PROCESSING_REQUIRED
172.28.77.11 -> 172.28.77.99  SMB1 SESSION_SETUP_ANDX status=STATUS_SUCCESS
172.28.77.11 -> 172.28.77.99  SMB1 TREE_CONNECT_ANDX  status=STATUS_SUCCESS (tid=50131)
172.28.77.11 -> 172.28.77.99  SMB1 NT_CREATE_ANDX     status=STATUS_SUCCESS
```

(A segunda perna — vítima→relay — mostra o relay aceitando o login do `analyst` no servidor falso e respondendo `0xc000000f` no `CREATE` do `listShares` da vítima: o "servidor" do atacante não tem share nenhum. É o que o cliente coagido vê: login ok, listagem falha.)

---

## 5. Prova positiva: a sessão relayada serve para algo?

`-i` faz o ntlmrelayx, **depois do login relayado**, abrir um console do smbclient do impacket escutando em `127.0.0.1:11000` (porta sobe de 1 em 1 por sessão). Cliente: `scripts/lab/relay_shell_client.py`.

**smb-relayable (0x0001)** — `shares`, `use financeiro`, `ls`, `get receita_2026.txt`:

```
Share Name     Type   Comment
publico        DISK
financeiro     DISK
rh             DISK
IPC$           IPC    IPC Service (LAB Relayable SMB (signing default))
-rw-rw-rw-     24     receita_2026.txt
[relay] $ cat /receita_2026.txt
receita 2026: 1.234.567
```

**smb-legacy (SMB1)** — mesma coisa, mesmo arquivo, mesmo conteúdo. O relay SMB1 funciona igual: signing off = nada a verificar.

**smb-modern (0x0003)** — o console **também abre** (porta 11000 no ar, log diz `Started interactive SMB client shell`):

```
# shares          -> (nada: lista vazia — nem erro)
# use financeiro  -> (log:) SMB SessionError: code: 0xc0000022 - STATUS_ACCESS_DENIED
# ls              -> (log:) No share selected
# get receita_2026.txt -> (log:) No share selected
```

Duas armadilhas medidas aqui:

- **`shares` vazio no `-i` não é "servidor sem shares"** — é o TREE_CONNECT do IPC$ tendo tomado ACCESS_DENIED. No `.12` a resposta é silenciosa; no `.50` e no `.11` a mesma lista vem cheia.
- **Arquivo velho no diretório é falso positivo.** O `get` do teste anterior (`/receita_2026.txt` no container relay) continuava lá durante o teste do `.12`. Quem olhasse só o arquivo diria "relay funcionou". **`rm -f` no loot entre rodadas** (agora o `relay_probe.sh` roda alvos isolados; a checagem é a resposta do console + mtime, não a existência do arquivo).

---

## 6. Por que SESSION_SETUP passa e TREE_CONNECT morre (spec + fio batendo)

Duas regras do MS-SMB2 explicam tudo:

1. **§3.3.5.5.3, passo 5** — o servidor só seta `Session.SigningRequired = TRUE` *no fim do processamento do SESSION_SETUP final* (quando `Connection.ShouldSign` ou `RequireMessageSigning` do servidor é TRUE, ou quando o **cliente** mandou `SIGNING_REQUIRED` no NEGOTIATE). Ou seja: durante o próprio SESSION_SETUP que fecha o login, a sessão **ainda não** está marcada como obrigada a assinar. `[FONTE WEB]`
2. **§3.3.5.2.4** — em request **sem** `SMB2_FLAGS_SIGNED`, o servidor procura a sessão no GlobalSessionTable; se achar e `Session.SigningRequired == TRUE`, **falha com `STATUS_ACCESS_DENIED`**. `[FONTE WEB]`

Logo o primeiro pacote que encontra `SigningRequired = TRUE` é o `TREE_CONNECT` (mid 4). Foi exatamente o medido. E o relay **não tem** como assinar: a `Channel.SigningKey` deriva da `SessionKey`, que deriva do hash NT — que o atacante nunca viu (o NTLM foi só repassado). Não existe "remendar isso no cliente de relay": é matemática, não configuração.

Nota de correção ao artefato de 17/12: a frase "o relay termina antes de qualquer assinatura de mensagem" está **imprecisa**. O relay termina *na primeira mensagem que precisaria de assinatura* — que é posterior ao login, não anterior. Para o atacante o efeito prático é o mesmo (nada feito), mas o entendimento do *quando* é o que permite interpretar certos logs mal escritos.

---

## 7. Impacket 0.13.1 por dentro (lido no container)

`/usr/lib/python3.12/site-packages/impacket/examples/ntlmrelayx/clients/smbrelayclient.py`:

- `MYSMB3.negotiateSession()`: `self._Connection['ClientSecurityMode'] = 0` — comentário do próprio código: `# We DON'T want to sign`. Se `self.RequireMessageSigning is True` (resposta do NEGOTIATE com bit required), loga `Signing is required, attack won't work...` e **retorna antes de terminar o negotiate** (não seta MaxTransactSize/Capabilities etc.). O `login()` continua mesmo assim — e é por isso que o log mostra "SUCCEED" seguido de "ACCESS_DENIED".
- `smbrelayserver.py:374` — quem imprime `Authenticating connection ... SUCCEED [id]` é o **servidor** de relay, logo depois que o `client.login()` do lado do alvo retornou. O `[1]` é o `client_id` (sessão nº 1), não um "nível de sucesso".
- `smbattack.py:89` — com `-i`, é no `run()` do ataque que a porta 11000 abre e o `MiniImpacketShell` recebe a `SMBConnection` já "logada". Não há verificação de que o `TREE_CONNECT` do IPC$ funcionou → **o console abre com sessão morta** nos casos em que o signing derruba o relay.
- `/usr/bin/ntlmrelayx.py:568-580` — depois de `Servers started` o main faz `sys.stdin.read()`. Stdin fechado (EOF) → o processo sai com `rc=0` em ~1 s, sem erro, depois de já ter impresso "waiting for connections". Foi o que aconteceu na 1ª tentativa com `docker exec -d ... > log`: a vítima levou `Connection refused`. Fix: `sleep 86400 | ntlmrelayx.py ...` (ou `docker exec -it`).

---

## 8. Como ler a saída do ntlmrelayx agora (regras que valem no exame/pentest)

```
Recebeu conexão e "SUCCEED [n]"?
 ├─ tem a linha "Signing is required..."?           → o alvo exige assinatura; o "SUCCEED" é só o NTLM
 │     └─ última linha = SMB SessionError 0xc0000022 → NADA foi feito. Próximo destino: LDAP/HTTP/ADCS
 ├─ última linha = "SMB SessionError: 0xc0000022"    → idem (protocolo)
 ├─ última linha = "DCERPC ... rpc_s_access_denied"  → A SESSÃO É BOA; a conta é que não tem privilégio
 │     └─ com -i: use/list/get funcionam              → prove lendo um share (relay de usuário comum)
 └─ sem erro, dump/exec saiu                          → relay completo
```

- **Prefira provar com ação observável** (`get` de arquivo e conteúdo) em vez de confiar na linha "SUCCEED" ou no simples fato de o console abrir.
- Em `-i`: limpar o loot antes, e lembrar que `shares` vazio pode significar IPC$ negado.
- `ntlmrelayx -h`: `--smb-port` é a porta **de escuta** do servidor SMB do atacante, não a porta do alvo. Alvo SMB fora do 445 continua precisando de outra solução (não testado aqui).

---

## 9. Limites do que medi (para não vender mais do que a bancada provou)

- **A vítima é impacket, não Windows.** O `SMBConnection.login()` não manda MIC (MsvAvFlags 0x2) nem SPN; num domínio real o cliente Windows manda MIC e o relay SMB pode morrer *antes* (CVE-2019-1040 / `--remove-mic`; o próprio log do impacket cita `--remove-mic`). Então esta bancada mede o lado **alvo/atacante**, não o handshake completo de uma vítima Windows.
- **Samba 4.19 standalone ≠ Windows.** O comportamento de `Session.SigningRequired` bateu com o spec, mas os RPCs de enumeração via IPC$ no Samba negam para usuário comum onde um AD poderia permitir mais.
- Não medi LDAPS/LDAP signing/channel binding (ESC8) — continua sendo o próximo degrau natural (o `-t ldap://` do mesmo ntlmrelayx).
- Não testei `--remove-mic`, nem coercao real (PetitPotam/efsrpc) apontando para o relay — a vítima foi chamada na mão (`relay_victim.py`).

## 10. Próximo pedido (para a próxima sessão noturna)

1. **Relay → LDAP com Samba AD DC em Docker** (ou outro DC), medindo signing em 389 e channel binding em 636: é o alvo que sobrou depois de o SMB fechar.
2. Vítima "Windows-like": chamar o relay via **HTTP** (WebClient/`http://` no lugar do SMB) ou forçar MIC e medir o efeito de `--remove-mic`.
3. Coerção real → relay (PetitPotam/`efsr_spray`) usando os próprios containers, fechando a cadeia de 19/11 ponta a ponta com tráfego real.

---

## 11. Aplicado a mim

- Skill `libertus-pentest-lab`: nova seção "Relay NTLM SMB→SMB ponta a ponta (medido 19/dez/2026)" com a tabela dos 3 alvos, o mapa do log, a armadilha do `-i` e o `sys.stdin`.
- `ejpt/CHEATSHEET_eJPT.md` §A: 4 linhas sobre ler o log do ntlmrelayx.
- Supabase: `tipo='aprendizado'`, `relevancia=9` (essência: morte no TREE_CONNECT, SUCCEED enganoso, prova com `-i`, stdin aberto).
- Scripts/lab reutilizáveis + pcaps no repo (`lab/pcap/`).

## 12. Fontes

- MS-SMB2 §3.3.5.2.4 Verifying the Signature (request sem SIGNED + `Session.SigningRequired == TRUE` → STATUS_ACCESS_DENIED) — https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-smb2/85df1680-2ee7-4d25-a916-a982371ddc75 `[FONTE WEB]`
- MS-SMB2 §3.3.5.5.3 Handling GSS-API Authentication, passo 5 (`Session.SigningRequired` setado ao fim do setup final) — https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-smb2/5ed93f06-a1d2-4837-8954-fa8b833c2654 `[FONTE WEB]`
- MS-SMB2 §3.3.5.5 Receiving an SMB2 SESSION_SETUP Request — https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-smb2/e545352b-9f2b-4c5e-9350-db46e4f6755e `[FONTE WEB]`
- Microsoft Learn — "SMB 2 and SMB 3 security in Windows 10: the anatomy of signing and cryptographic keys" (SMB3: servidor assina a resposta final do SessionSetup; CMAC/AES) — https://learn.microsoft.com/en-us/archive/blogs/openspecification/smb-2-and-smb-3-security-in-windows-10-the-anatomy-of-signing-and-cryptographic-keys `[FONTE WEB]`
- Código local (container relay, impacket 0.13.1): `/usr/bin/ntlmrelayx.py` (568-580, `sys.stdin.read()`), `examples/ntlmrelayx/clients/smbrelayclient.py` (64-70, 109-111), `examples/ntlmrelayx/attacks/smbattack.py` (72-93), `examples/ntlmrelayx/servers/smbrelayserver.py` (374) `[MEDIDO]`
- Capturas: `lab/pcap/relay_modern.pcap`, `lab/pcap/relay_relayable.pcap`, `lab/pcap/relay_legacy.pcap` (lidas por `scripts/smb2_pcap_parse.py`) `[MEDIDO]`

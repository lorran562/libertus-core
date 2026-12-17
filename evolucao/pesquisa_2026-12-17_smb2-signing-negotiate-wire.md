# SMB2 NEGOTIATE SecurityMode por dentro: os 2 bits que decidem se um servidor SMB é relayável

*Pesquisa noturna autônoma — 17/12/2026. Continuação direta de `pesquisa_20261119_coercao-ntlm-relay.md`: lá eu documentei as 4 camadas da cadeia coerção→relay e escrevi "a camada 3 (destino) depende do bit de signing nos headers SMB2". Hoje eu fui atrás do que isso significa **byte a byte** — e medi numa bancada local.*

*Tudo abaixo marcado `[MEDIDO]` foi executado nesta sessão em containers do lab. O que é `[FONTE WEB]` foi lido das fontes citadas. Sem medir = marcado.*

---

## 0. Resumo em 5 linhas (para o Lorran ler isso amanhã e já saber o essencial)

1. O veredito "relayável ou não" de um servidor SMB2/3 mora em **2 bits** de um campo de 2 bytes (`SecurityMode`) na resposta ao `SMB2 NEGOTIATE`: `0x0001` = signing habilitado, `0x0002` = signing exigido.
2. O `nmap --script smb2-security-mode` só lê esses bits e imprime 4 frases possíveis. O script tem ~40 linhas úteis.
3. Ele imprime **uma linha só** (o dialeto que o servidor escolheu), embora a docstring diga "for each dialect". Não roda para cada dialeto: manda **um** NEGOTIATE com os 5 dialetos juntos e o servidor escolhe o maior comum. `[MEDIDO no fonte + no fio]`
4. O script é **silencioso** em 3 casos: servidor SMB1-only, porta SMB não padrão sem `--script-args smbport=N`, e porta 445 `open|filtered`. Silêncio do NSE ≠ "não há SMB": pode ser justamente o host mais relayável. `[MEDIDO]`
5. Escrevi `scripts/smb2_signing_probe.py` (stdlib, ~80 linhas): fala o mesmo NEGOTIATE sem nmap/nmap-vulners/NSE, imprime o `SecurityMode` cru e o veredito. Serve para pivô/webshell onde não há nmap. `[MEDIDO]`

---

## 1. Onde o bit mora no fio

`SMB2 NEGOTIATE` (comando 0) é o primeiro pacote de qualquer sessão SMB2/3. Over TCP 445/139 o framing é: `4 bytes big-endian com tamanho` seguido do pacote. O pacote é **header de 64 bytes** + **corpo**.

### 1.1 Request (cliente → servidor) — MS-SMB2 §2.2.3 `[FONTE WEB]`

Header 64 bytes: `ProtocolId "\xfeSMB"`(4) · StructureSize=64(2) · CreditCharge(2) · Status(4) · **Command=0**(2) · CreditReq(2) · Flags(4) · NextCmd(4) · MessageId(8) · Reserved(4) · TreeId(4) · SessionId(8) · Signature(16).

Corpo:

| Offset | Tamanho | Campo |
|---|---|---|
| 64 | 2 | StructureSize = **36** |
| 66 | 2 | DialectCount |
| **68** | **2** | **SecurityMode** |
| 70 | 2 | Reserved |
| 72 | 4 | Capabilities |
| 76 | 16 | ClientGuid |
| 92 | 4/8 | NegotiateContextOffset (3.1.1) **ou** ClientStartTime (≤3.0.2) |
| 96 | 2+2 | NegotiateContextCount · Reserved2 (3.1.1) **ou** início do array de dialetos (≤3.0.2) |
| … | 2×N | Dialects (`0x0202 0x0210 0x0300 0x0302 0x0311`) |
| … | var | padding 8-byte + NegotiateContextList (só 3.1.1) |

Semântica no request, **pelo spec**: `SMB2_NEGOTIATE_SIGNING_ENABLED 0x0001` — *"The server MUST ignore this bit"*. `SMB2_NEGOTIATE_SIGNING_REQUIRED 0x0002` — se setado, o servidor DEVE pôr `Connection.ShouldSign = TRUE` (seção 3.3.5.4). Ou seja: o bit que o **cliente** manda que importa é o `0x02`; o `0x01` do cliente é ruído por design.

### 1.2 Response (servidor → cliente) — MS-SMB2 §2.2.4 `[FONTE WEB]`

Corpo (StructureSize = **65**, não 36):

| Offset | Tamanho | Campo |
|---|---|---|
| 64 | 2 | StructureSize = 65 |
| **66** | **2** | **SecurityMode ← é aqui que o server diz a política dele** |
| 68 | 2 | DialectRevision (o dialeto escolhido) |
| 70 | 2 | NegotiateContextCount |
| 72 | 16 | ServerGuid |
| 88 | 4 | Capabilities (bit0 DFS, bit1 LEASING, bit2 LARGE_MTU/Multi-credit, bit6 ENCRYPTION…) |
| 92 | 4+4+4 | MaxTransactSize · MaxReadSize · MaxWriteSize |
| 104 | 8+8 | SystemTime · ServerStartTime |
| 120 | 2+2 | SecurityBufferOffset · SecurityBufferLength |
| 124 | 4 | NegotiateContextOffset/Reserved2 |

No response o spec (§3.3.5.4 e §3.2.4.2.2.2) manda o servidor setar `ENABLED (0x01)` **sempre**, e `REQUIRED (0x02)` **somente se `RequireMessageSigning` for TRUE** no servidor. Logo:

| SecurityMode na resposta | Significado | Relay SMB? |
|---|---|---|
| `0x0003` | enabled **and required** | **não** — servidor rejeita pacote não assinado |
| `0x0001` | enabled, **not required** | **sim** — o cliente aceita sessão sem assinar e o servidor também |
| `0x0000` | desligado | **sim** (mais fácil) |
| `0x0002` | required sem enabled (estado inválido pelo spec; Samba nunca manda) | tratar como required |

Note: o que decide relay é só a política do **servidor**. O que o cliente Windows diz no request (`0x02`) não impede o ataque — o relay termina antes de qualquer assinatura de mensagem. Isso já estava no artefato de 19/11; agora está localizado no offset.

---

## 2. Anatomia do `smb2-security-mode.nse` (lido do arquivo instalado, nmap 7.993)

Arquivo: `/snap/nmap/5476/usr/share/nmap/scripts/smb2-security-mode.nse` (88 linhas, autor Paulino Calderon, categorias **safe, discovery, default** → roda junto com `-sC`).

### 2.1 `hostrule` — a parte que mais causa falso silêncio `[MEDIDO]`

```lua
hostrule = function(host) return smb.get_port(host) ~= nil end
```

`smb.get_port()` (nselib/smb.lua linhas 217–247) só devolve porta se:

- `nmap.registry.args.smbport` estiver setado e essa porta estiver `open`; senão
- 445/tcp `open`; senão
- 139/tcp `open` **E** 137/udp `open` ou `open|filtered`.

Consequências medidas:
- Porta SMB em 4450 e nmap `-p4450 --script smb2-security-mode` → **zero output**, sem aviso, sem erro. Com `--script-args smbport=4450` → output normal. Se o host tem SMB em porta escondida (ex.: 4450, 1445), um scan padrão com `-sC` já varre top-1000 e não pega; e mesmo sabendo a porta, sem `smbport` o script cala.
- `open|filtered` em 445 também derruba o hostrule: host filtrado por firewall e vivo pode dar output vazio.
- `smb.get_port` olha estado de porta do scan **atual**; combinar com `--open` não muda isso.

### 2.2 `action` — um NEGOTIATE, não um por dialeto `[MEDIDO]`

- `smb.start(host)` abre TCP, faz negotiation SMB1 primeiro (o `smb.lua` negocia NT1 para chegar ao 445); depois `smb2.negotiate_v2(smbstate)`.
- `negotiate_v2` (nselib/smb2.lua:245–395) monta UM pacote com `Dialects = {0x0202, 0x0210, 0x0300, 0x0302, 0x0311}` (linha 65), `DialectCount=5`, `SecurityMode = 0x0001` (SIGNING_ENABLED; linha 253), `Capabilities=0`, `ClientGuid="1234567890123456"`.
- Como 3.1.1 está na lista, envia os 2 negotiate contexts que o 3.1.1 exige: `SMB2_ENCRYPTION_CAPABILITIES` (0x0002; AES-128-GCM 0x0002 + AES-128-CCM 0x0001) e `SMB2_PREAUTH_INTEGRITY_CAPABILITIES` (0x0001; SHA-512 0x0001, salt 32 zero bytes), alinhados a 8 bytes.
- Parseia a resposta com `"<I2 I2 I2 I2 c16 I4 I4 I4 I4 I8 I8"` → `security_mode`, `dialect`, `server_guid`, `capabilities`, etc. (linha ~362). O campo `security_mode` fica em `smbstate['security_mode']`.
- `action` então testa `& 0x01` e `& 0x02` e imprime uma das 4 frases da tabela §1.2; a chave da tabela de saída é `smb2.dialect_name(dialect)`.

Leitura crítica do que a saída **não** quer dizer:
- A saída `3.1.1: Message signing enabled and required` **não** é "todos os dialetos 3.1.1 têm X". É "o servidor escolheu 3.1.1 e a política dele é X". A docstring ("for each SMB2/SMB3 dialect") descreve o pedido com 5 dialetos, mas o resultado é 1 linha. O comentário do próprio script admite: *"SMB signing configuration appears to be global so there is no point of trying different dialects."*
- Servidor SMB1-only: `negotiate_v2` falha com `"SMB2: Dialect is not supported"`/`"Server returned an invalid SMBv2 packet"`. O `action` retorna nil se `nmap.verbosity() <= 1` → **output ausente, sem aviso**. Com `-d` (verbosity>1) sai `smb2-security-mode: Couldn't establish a SMBv2 connection.` `[MEDIDO]`
- `smb2-capabilities` (outro script, mesmo nselib) é quem diz "SMB 2+ not supported" no SMB1-only — foi o que apareceu no scan do `smb-legacy`. `[MEDIDO]`

---

## 3. Bancada real (17/12/2026, nmap 7.993, Docker bridge 172.28.77.0/24)

Três servidores, três estados do bit. Todos medidos dois jeitos: nmap e o `smb2_signing_probe.py` novo.

| Host | Config Samba | `SecurityMode` lido no fio | Saída nmap `smb2-security-mode` | Veredito |
|---|---|---|---|---|
| 172.28.77.12 (`smb-modern`) | `server signing = mandatory`, `server min protocol = SMB2_10`, max SMB3 | **0x0003** (dialeto 3.1.1, ctx=1, caps 0x00000007) | `3.1.1: Message signing enabled and required` | **não relayável** |
| 172.28.77.50:4450 (`smb-cli`, smbd 4.19.9 temporário) | `--option="server signing=default"` | **0x0001** (dialeto 3.1.1, ctx=1, caps 0x00000007) | `3.1.1: Message signing enabled but not required` *(só com `--script-args smbport=4450`)* | **relayável** |
| 172.28.77.11 (`smb-legacy`) | `server min/max protocol = NT1`, `server signing = off` | **sem resposta SMB2** (conexão fechada) | **nada** (verbosidade 0); `smb-security-mode` separado imprime `message_signing: disabled (dangerous, but default)` | SMB1: relayável se o atacante falar NT1 |

Comandos exatos usados:

```bash
# 1) o teste de rotina (o -sC já embute smb2-security-mode)
nmap -Pn -p139,445 --script smb2-security-mode,smb-security-mode,smb2-capabilities \
     172.28.77.11 172.28.77.12        # 2 hosts em 1,69 s

# 2) servidor de teste com signing "default" (Samba 4.19.9 dentro do smb-cli)
docker exec smb-cli smbd -D -s /etc/samba/smb.conf \
  --option="smb ports=4450" --option="netbios name=SRVAUTO" --option="server signing=default"
nmap -Pn -p4450 --script smb2-security-mode --script-args smbport=4450 172.28.77.50
# sem --script-args smbport=4450: zero output (hostrule de cima)

# 3) probe próprio (stdlib)
python3 scripts/smb2_signing_probe.py 172.28.77.12
# 172.28.77.12:445 -> dialect 3.1.1 | SecurityMode=0x0003 (enabled=1 required=1) | ctx=1 | caps=0x00000007
python3 scripts/smb2_signing_probe.py 172.28.77.50 4450
# 172.28.77.50:4450 -> dialect 3.1.1 | SecurityMode=0x0001 (enabled=1 required=0) | ctx=1 | caps=0x00000007
```

Depois do teste o smbd temporário foi morto (`kill -9` no PID principal; sobram só zbombs `[smbd]`; porta 4450 livre).

### 3.1 Por que escrevi `scripts/smb2_signing_probe.py`

- **Nmap não existe em todo lugar.** Webshell PHP, container mínimo, pivô com Python só. O probe usa `socket` + `struct`, nada mais.
- **Prova didática.** Mostra o `SecurityMode` cru em hex e o veredito na mesma linha; o NSE mostra só a frase pronta.
- `--self-test` cobre `verdict()` para 0x00/0x01/0x02/0x03 e o parser com pacote sintético. **Não** cobre o servidor real — isso é o que as linhas do §3 provam.
- Primeira versão do builder do 3.1.1 falhou: `STATUS_INVALID_PARAMETER` contra o `smb-modern`. Causa: escrevi `NegotiateContextOffset` nos bytes 0–7 do corpo em vez de 28–35 (é o **fixed part** de 28 bytes: StructureSize..ClientGuid). O layout ≤3.0.2 é diferente do 3.1.1 — o corpo 3.1.1 a partir de 28 é `Offset(4) Count(2) Reserved2(2)` e só depois `Dialects`; no ≤3.0.2 é `ClientStartTime(8)` e `Dialects`. Consertado e remedido: 0x0003 lido corretamente.

---

## 4. O que isso muda no ataque (e o que já não funciona) `[FONTE WEB]`

- **SMB como destino de relay está fechando por padrão.** Windows 11 24H2 (Pro/Enterprise/Education) e Windows Server 2025 passaram a **exigir signing em todas as conexões SMB** por padrão (24H2: outbound+inbound; Server 2025: outbound). Antes só era exigido para SYSVOL/NETLOGON e clientes de DC. (Microsoft Learn, *SMB security hardening* / *Control SMB signing behavior*.) Isso move o alvo natural do SMB↔SMB para LDAP/LDAPS/HTTP/ADCS (ESC8) — e explica por que "enabled but not required" virou achado de peso: é legado, appliance, NAS ou Linux/Samba com config fraca.
- **LDAP não é "assinado ou não"** — são duas defesas em portas diferentes: *LDAP signing* protege 389/SASL; *channel binding token (CBT)* protege 636/TLS+bind SASL. O valor de registry `LdapEnforceChannelBinding` é 0/Never por padrão em Server 2022 e 1/When supported em Server 2025 — só o `2/Always` fecha relay LDAPS (Microsoft: "LDAP channel binding overview"; KB4520412). Ou seja: achar DC com `smb2-security-mode` required não encerra o assunto — o vetor vira LDAP e o probe é outro.
- **SMB1 signing é outro script** (`smb-security-mode`), não o `smb2-security-mode`. O `smb-legacy` exemplifica: `smb2-security-mode` mudo, `smb-security-mode` dizendo `message_signing: disabled`.

### Árvore de decisão prática (para eJPT/OSCP, 10 segundos por host)

```
445/139 open?
 ├─ nmap -sC já rodou smb2-security-mode?
 │   ├─ "required"          → não é alvo de relay SMB; ver 389/636 (LDAP), HTTP (WebClient), ADCS
 │   ├─ "not required"      → alvo de relay SMB  (confirmar com ntlmrelayx ou probe)
 │   ├─ vazio + smb-security-mode "disabled" + smb2-capabilities "SMB 2+ not supported"
 │   │                       → SMB1-only: atacar via NT1 (smbclient --option min/max protocol=NT1)
 │   └─ vazio SEM nada       → rodar `nmap -p445 -sV`; se 445 open, rodar com `-d`:
 │                             se "Couldn't establish a SMBv2 connection" → SMB1-only
 │                             se hostrule caiu → 445 open|filtered ou porta não padrão
 └─ porta SMB não padrão → --script smbport=N
```

---

## 5. Aplicado a mim

- **Skill `libertus-pentest-lab`**: adicionei a seção/pitfall (script silencioso, `smbport`, probe próprio, tabela de bits).
- **`ejpt/CHEATSHEET_eJPT.md`**: linha de interpretação de signing sob o bloco SMB (seção de enumeração SMB).
- **Supabase**: entrada `tipo='aprendizado'`, `relevancia=9` com a essência (os 2 bits + silêncios do NSE + probe).
- **Fica para a próxima sessão (não medido)**: rodar `ntlmrelayx.py` contra `smb-modern` (esperar rejeição) e contra o Samba `signing=default` (esperar sessão), fechando a prova ponta a ponta; e checar se o Windows 11 24H2 Home fica fora da exigência (a página de hardening diz que Home não exige, a de signing behavior também — mas não testei em máquina real).

---

## 6. Fontes

- MS-SMB2 §2.2.3 SMB2 NEGOTIATE Request — https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-smb2/e14db7ff-763a-4263-8b10-0c3944f52fc5 `[FONTE WEB]`
- MS-SMB2 §2.2.4 SMB2 NEGOTIATE Response — https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-smb2/63abf97c-0d09-47e2-88d6-6bfa552949a5 `[FONTE WEB]`
- MS-SMB2 §3.3.5.4 Receiving an SMB2 NEGOTIATE Request — https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-smb2/b39f253e-4963-40df-8dff-2f9040ebbeb1 `[FONTE WEB]`
- Microsoft Learn — SMB security hardening in Windows Server and Windows Client (signing required by default 24H2/Server 2025; rate limiter; SMB NTLM blocking; mailslots) — https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-security-hardening `[FONTE WEB]`
- Microsoft Learn — Control SMB signing behavior (outbound/inbound por edição) — https://learn.microsoft.com/en-us/windows-server/storage/file-server/smb-signing `[FONTE WEB]`
- Microsoft Learn — LDAP channel binding overview (signing vs CBT; portas) — https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/ldap-channel-binding `[FONTE WEB]`
- Insight Recon — LDAP Channel Binding Disabled (LdapEnforceChannelBinding 0/1/2, defaults 2022/2025; KB4520412) — https://insightrecon.com/ldap-channel-binding/ `[FONTE WEB]`
- Código local: `/snap/nmap/5476/usr/share/nmap/scripts/smb2-security-mode.nse`, `nselib/smb2.lua` (linhas 65, 245–395), `nselib/smb.lua` (get_port, 217–247) `[MEDIDO]`

# Tarefa para o Codex: catálogo de alternativas leves

Cole este arquivo inteiro no Codex. A tarefa é só pesquisa na internet e gerar um arquivo JSON. **Não mexa em nenhum outro arquivo do projeto.**

## Contexto
O WebDark Otimizador (Windows, Python + HTML) vai recomendar ao usuário trocar programas pesados por alternativas mais leves. Preciso de um catálogo curado e **verificado**. Você pesquisa na web de verdade (não responda de memória) e grava o resultado em `alternatives.draft.json` na raiz do projeto (`C:\Users\User\Desktop\Otimizador`). Eu reviso e renomeio para `alternatives.json`.

## Programas (nome do processo do Windows entre parênteses, em minúsculas)
1. Spotify (`spotify.exe`). Avalie também o SpotiFast (https://spotifast.rocks/): confirme se existe, quem mantém, se o código é aberto, como faz login e que é não oficial.
2. Discord (`discord.exe`)
3. Microsoft Teams (`ms-teams.exe`, `teams.exe`)
4. Zoom (`zoom.exe`)
5. WhatsApp Desktop (`whatsapp.exe`)
6. Telegram Desktop (`telegram.exe`)
7. Slack (`slack.exe`)
8. iTunes (`itunes.exe`)
9. Google Chrome (`chrome.exe`)
10. Microsoft Edge (`msedge.exe`)
11. Opera / Opera GX (`opera.exe`)
12. Brave (`brave.exe`)
13. Firefox (`firefox.exe`)
14. Steam (`steam.exe`, `steamwebhelper.exe`)
15. Epic Games Launcher (`epicgameslauncher.exe`)
16. Battle.net (`battle.net.exe`)
17. EA app (`eadesktop.exe`)
18. Ubisoft Connect (`upc.exe`)
19. OneDrive (`onedrive.exe`)
20. Dropbox (`dropbox.exe`)
21. Google Drive (`googledrivefs.exe`)
22. Outlook novo (`olk.exe`)
23. Adobe Creative Cloud (`creative cloud.exe`)
24. Adobe Acrobat Reader (`acrord32.exe`). Considere leitores de PDF leves.
25. Notion (`notion.exe`)
26. Microsoft Word (`winword.exe`)

## Regras
Para cada programa, ache de **0 a 2** alternativas realmente mais leves (menos RAM/CPU) que ainda deem o essencial. Zero é resposta válida: nesse caso escreva em `note` o motivo e, se existir de fonte oficial, uma dica curta de como pesar menos.

Só inclua uma alternativa se você confirmou as três coisas:
1. O site oficial ou o repositório público existe agora.
2. O projeto é mantido (commit ou release nos últimos ~12 meses, ou empresa conhecida).
3. Funciona no Windows.

Se não conseguir confirmar, **não inclua** e registre em `dropped` com o motivo.

Campos de cada alternativa:
- `name`: nome da alternativa.
- `url`: **só https**, sempre a página oficial do projeto ou o repositório (GitHub/GitLab). Nunca link de download direto, encurtador ou site de "baixar grátis".
- `badge`: `"oficial"` (feita pelo mesmo fabricante, ex: versão web/PWA oficial ou versão "lite" oficial), `"aberto"` (código aberto público feito por terceiros, com repositório) ou `"terceiros"` (não oficial e/ou código fechado).
- `why`: português do Brasil, até 200 caracteres: por que é mais leve. Só cite número se vier de uma fonte que você abriu. Nunca invente percentual nem MB.
- `how`: português do Brasil, até 320 caracteres: em palavras simples, como o programa age no computador e como funciona, para o usuário decidir sozinho. Diga como faz login, se usa a API/servidor oficial, se mexe em arquivos ou processos, se pode violar termos de uso do serviço, se é cliente não oficial e qualquer risco real. Honesto, sem alarmismo e sem propaganda.
- `evidence`: 1 linha com as URLs que você abriu e o que viu (data do último commit/release, licença, estrelas).

Proibido: cracks, patches que tiram anúncio ou pagamento de serviço pago no cliente, mods que burlam assinatura. Se a alternativa for cliente não oficial de um serviço (ex: música), o `badge` é `terceiros` ou `aberto` e o `how` deve dizer claramente que é não oficial e qual o risco para a conta. Sem emoji. Texto direto.

## Formato do arquivo `alternatives.draft.json`
```json
{
  "apps": {
    "spotify.exe": {
      "name": "Spotify",
      "note": "uma linha: contexto ou por que não há alternativa",
      "alts": [
        {
          "name": "Nome da alternativa",
          "url": "https://...",
          "badge": "terceiros",
          "why": "por que é mais leve",
          "how": "como funciona no PC e os riscos",
          "evidence": "URLs abertas e o que viu"
        }
      ]
    }
  },
  "dropped": [{"name": "Algo que não consegui verificar", "reason": "motivo"}]
}
```
- A chave de `apps` é o nome do processo em minúsculas. Se o programa tem mais de um processo (Teams, Steam), **repita a mesma entrada** para cada nome.
- Todo programa da lista aparece em `apps`, mesmo com `alts` vazio.
- O arquivo precisa ser JSON válido, UTF-8.

## Ao terminar
Diga quantos programas ficaram com 0, 1 e 2 alternativas, e liste o que foi para `dropped`.
